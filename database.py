"""
Everything MotoPro reads from or saves to MySQL lives in this file.
The pages never write SQL themselves; they call the functions below.

Run "python database.py" to check that the database is set up correctly.

A record (one uploaded file) is passed around as a dict like this:
    {
        "id", "file_name", "path", "media_type" ("Image" or "Video"), "extension",
        "size", "duration", "file_hash", "uploaded_at", "risk_level",
        "events":       [{"id", "no", "start", "end"}],
        "detections":   [{"id", "track_id", "event_no", "status", "confidence", "snapshot", "corrected"}],
        "manual_count": None or {"motorcyclists", "compliant"},
        "notes":        [{"id", "text", "author", "date"}],
    }
"""
import io
import os
import re
from contextlib import contextmanager

import bcrypt
import mysql.connector
from PIL import Image

from config import DB_CONFIG

DatabaseError = mysql.connector.Error

# Spelled exactly as the CHECK rule on detection.helmet_status expects.
HELMET = "Helmet"
NO_HELMET = "No Helmet"

# Loaded from the risk_rule table by load_rules() when the app starts.
RISK_RULES = []

RATE_PATTERN = re.compile(r"[0-9]{1,3}(\.[0-9]{1,2})?")
COVERAGE_ERROR = "Use 0–100 with two decimals. Ranges cannot overlap or leave gaps."

# Set when someone logs in, so their actions can be written to the activity log.
current_user_id = None


def get_connection():
    return mysql.connector.connect(**DB_CONFIG)


@contextmanager
def transaction():
    """Gives you a cursor. Everything done with it is saved together, or not at all if something fails."""
    connection = get_connection()
    try:
        yield connection.cursor(dictionary=True, buffered=True)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def write_log(cursor, action, description=""):
    if current_user_id is not None:
        cursor.execute("INSERT INTO activity_log (user_id, action, description) VALUES (%s, %s, %s)",
                       (current_user_id, action, description[:255]))


def log_activity(action, description=""):
    with transaction() as cursor:
        write_log(cursor, action, description)


# --- Accounts (FR12, BR8, BR16) ---
# There are two roles. Both can use every page; only an Admin can manage accounts and edit risk rules.
# The checks are done here as well as in the pages, so a button that was left visible by mistake still can't do it.

ADMIN = "Admin"
OPERATOR = "Operator"
ROLES = (ADMIN, OPERATOR)

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_.]{3,50}")
MIN_PASSWORD_LENGTH = 8

# Set when someone logs in.
current_role = None


class AccountError(Exception):
    """An account change that breaks a rule. The message is shown to the user as it is."""


def hash_password(plain_password):
    return bcrypt.hashpw(plain_password.encode(), bcrypt.gensalt()).decode()


def check_password_rules(password, confirm_password):
    if len(password) < MIN_PASSWORD_LENGTH or not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        return "Password must have at least 8 characters, with at least one letter and one number."
    if len(password.encode()) > 72:
        return "Password is too long (up to 72 characters)."
    if password != confirm_password:
        return "Passwords do not match."
    return None


def validate_account(username, password, confirm_password, password_required=True, except_user_id=None):
    """Checks an account before it is saved. Returns an error message, or None.
    When password_required is False, both password boxes may be left empty to keep the old password."""
    if not username:
        return "Username is required."
    if not USERNAME_PATTERN.fullmatch(username):
        return "Username must be 3–50 characters: letters, numbers, dots or underscores only."
    if password or confirm_password or password_required:
        if not password or not confirm_password:
            return "Enter the password in both boxes."
        error = check_password_rules(password, confirm_password)
        if error:
            return error
    if username_taken(username, except_user_id):
        return "This username is already taken."
    return None


def username_taken(username, except_user_id=None):
    with transaction() as cursor:
        cursor.execute("SELECT 1 FROM user_account WHERE username = %s AND user_id <> %s",
                       (username, except_user_id or 0))
        return cursor.fetchone() is not None


def has_accounts():
    """False only on a brand-new installation, before the first Admin has been set up."""
    with transaction() as cursor:
        cursor.execute("SELECT COUNT(*) AS total FROM user_account")
        return cursor.fetchone()["total"] > 0


def create_first_admin(username, password):
    """First-run setup: the first account is always an Admin. Refused once any account exists,
    so after setup nobody can make an account without an Admin."""
    with transaction() as cursor:
        cursor.execute("SELECT COUNT(*) AS total FROM user_account FOR UPDATE")
        if cursor.fetchone()["total"] > 0:
            raise AccountError("MotoPro is already set up. Ask an Admin to create an account for you.")
        cursor.execute("INSERT INTO user_account (username, password_hash, role) VALUES (%s, %s, %s)",
                       (username, hash_password(password), ADMIN))
        cursor.execute("INSERT INTO activity_log (user_id, action, description) VALUES (%s, %s, %s)",
                       (cursor.lastrowid, "setup", f"First Admin: {username}"))


def verify_login(username, password):
    """Returns {"user_id", "username", "role"} when the password is right, otherwise None."""
    global current_user_id, current_role
    if len(password.encode()) > 72:  # bcrypt can't check anything longer, and no saved password is
        return None
    with transaction() as cursor:
        cursor.execute("SELECT user_id, username, password_hash, role FROM user_account WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user is None or not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
            return None
        current_user_id, current_role = user["user_id"], user["role"]
        write_log(cursor, "login", username)
    return {"user_id": user["user_id"], "username": user["username"], "role": user["role"]}


def logout():
    global current_user_id, current_role
    try:
        if current_user_id is not None:
            log_activity("logout")
    finally:
        current_user_id, current_role = None, None


def require_admin(cursor):
    """Reads the role from the database (not from memory), so a user who was just made an Operator
    by another Admin can't keep using Admin actions."""
    global current_role
    cursor.execute("SELECT role FROM user_account WHERE user_id = %s", (current_user_id,))
    row = cursor.fetchone()
    current_role = row["role"] if row else None
    if current_role != ADMIN:
        raise AccountError("Only an Admin can do this.")


def count_admins(cursor):
    # FOR UPDATE locks the Admin rows until the change is saved, so two Admins
    # demoting each other at the same moment can't leave the system with no Admin.
    cursor.execute("SELECT user_id FROM user_account WHERE role = %s FOR UPDATE", (ADMIN,))
    return len(cursor.fetchall())


def get_account(cursor, user_id):
    cursor.execute("SELECT user_id, username, role FROM user_account WHERE user_id = %s", (user_id,))
    account = cursor.fetchone()
    if account is None:
        raise AccountError("This account no longer exists. The list has been refreshed.")
    return account


def list_accounts():
    with transaction() as cursor:
        cursor.execute("SELECT user_id, username, role, created_at FROM user_account ORDER BY created_at, user_id")
        return cursor.fetchall()


def add_account(username, password, role):
    if role not in ROLES:
        raise AccountError("Choose Admin or Operator.")
    with transaction() as cursor:
        require_admin(cursor)
        cursor.execute("INSERT INTO user_account (username, password_hash, role) VALUES (%s, %s, %s)",
                       (username, hash_password(password), role))
        write_log(cursor, "add_account", f"{username} ({role})")


def update_account(user_id, username, new_password=""):
    """An Admin changes another account's username, or resets its password. Blank password = keep it."""
    with transaction() as cursor:
        require_admin(cursor)
        old = get_account(cursor, user_id)
        cursor.execute("UPDATE user_account SET username = %s WHERE user_id = %s", (username, user_id))
        changes = [f"renamed to {username}"] if username != old["username"] else []
        if new_password:
            cursor.execute("UPDATE user_account SET password_hash = %s WHERE user_id = %s",
                           (hash_password(new_password), user_id))
            changes.append("password reset")
        write_log(cursor, "edit_account", f"{old['username']}: {', '.join(changes) or 'no change'}")


def change_role(user_id, role):
    """Make admin / Make operator. At least one Admin must always remain (M39)."""
    global current_role
    if role not in ROLES:
        raise AccountError("Choose Admin or Operator.")
    with transaction() as cursor:
        require_admin(cursor)
        account = get_account(cursor, user_id)
        if account["role"] == ADMIN and role == OPERATOR and count_admins(cursor) <= 1:
            raise AccountError("At least one Admin must remain. Make another account an Admin first.")
        cursor.execute("UPDATE user_account SET role = %s WHERE user_id = %s", (role, user_id))
        write_log(cursor, "change_role", f"{account['username']}: {account['role']} to {role}")
    if user_id == current_user_id:
        current_role = role


def delete_account(user_id):
    """Their notes, count checks and log entries are kept, with an empty user (ON DELETE SET NULL)."""
    if user_id == current_user_id:
        raise AccountError("You can't delete your own account.")
    with transaction() as cursor:
        require_admin(cursor)
        account = get_account(cursor, user_id)
        if account["role"] == ADMIN and count_admins(cursor) <= 1:
            raise AccountError("At least one Admin must remain. Make another account an Admin first.")
        cursor.execute("DELETE FROM user_account WHERE user_id = %s", (user_id,))
        write_log(cursor, "delete_account", f"{account['username']} ({account['role']})")


def update_profile(current_password, username, new_password=""):
    """My profile: anyone can change their own username or password, after typing their current password."""
    with transaction() as cursor:
        cursor.execute("SELECT username, password_hash FROM user_account WHERE user_id = %s", (current_user_id,))
        me = cursor.fetchone()
        if me is None:
            raise AccountError("Your account no longer exists. Please log out.")
        if len(current_password.encode()) > 72 or not bcrypt.checkpw(current_password.encode(), me["password_hash"].encode()):
            raise AccountError("Current password is incorrect.")
        cursor.execute("UPDATE user_account SET username = %s WHERE user_id = %s", (username, current_user_id))
        changes = [f"renamed to {username}"] if username != me["username"] else []
        if new_password:
            cursor.execute("UPDATE user_account SET password_hash = %s WHERE user_id = %s",
                           (hash_password(new_password), current_user_id))
            changes.append("password changed")
        write_log(cursor, "update_profile", f"{me['username']}: {', '.join(changes) or 'no change'}")

# --- Counting and rates (these only look at the dict, not the database) ---

def compliance_rate(compliant, total):
    return round(compliant / total * 100, 2) if total else None


def get_risk_level(rate):
    if rate is None:
        return None
    for rule in RISK_RULES:
        if rule["min"] <= rate <= rule["max"]:
            return rule["level"]
    return None


def risk_meaning(level):
    return next((rule["meaning"] for rule in RISK_RULES if rule["level"] == level), "")


def record_counts(record):
    total = len(record["detections"])
    compliant = sum(detection["status"] == HELMET for detection in record["detections"])
    return {"total": total, "compliant": compliant, "non_compliant": total - compliant,
            "rate": compliance_rate(compliant, total)}


def event_rows(record):
    rows = []
    for event in record["events"]:
        found = [d for d in record["detections"] if d["event_no"] == event["no"]]
        helmet = sum(d["status"] == HELMET for d in found)
        rate = compliance_rate(helmet, len(found))
        rows.append({**event, "total": len(found), "helmet": helmet, "no_helmet": len(found) - helmet,
                     "rate": rate, "risk": get_risk_level(rate)})
    return rows


def recalculate(record):
    record["risk_level"] = get_risk_level(record_counts(record)["rate"])


def manual_count_result(record):
    manual = record["manual_count"]
    if manual is None:
        return None
    counts = record_counts(record)
    actual_rate = compliance_rate(manual["compliant"], manual["motorcyclists"])
    if manual["motorcyclists"] == 0:
        accuracy = 100.0 if counts["total"] == 0 else 0.0
    else:
        error = abs(counts["total"] - manual["motorcyclists"]) / manual["motorcyclists"] * 100
        accuracy = max(0.0, 100 - error)
    difference = None
    if counts["rate"] is not None and actual_rate is not None:
        difference = round(counts["rate"] - actual_rate, 2)
    return {"actual_rate": actual_rate, "accuracy": round(accuracy, 2), "rate_difference": difference}


def summarize(records):
    counts = [record_counts(record) for record in records]
    total = sum(c["total"] for c in counts)
    compliant = sum(c["compliant"] for c in counts)
    checked = [result for result in map(manual_count_result, records) if result]
    return {
        "uploads": len(records),
        "videos": sum(record["media_type"] == "Video" for record in records),
        "images": sum(record["media_type"] == "Image" for record in records),
        "motorcyclists": total,
        "compliant": compliant,
        "non_compliant": total - compliant,
        "rate": compliance_rate(compliant, total),
        "high_risk": sum(record["risk_level"] == "High" for record in records),
        "checked": len(checked),
        "accuracy": round(sum(c["accuracy"] for c in checked) / len(checked), 2) if checked else None,
    }


# --- Risk rules ---

def load_rules():
    with transaction() as cursor:
        cursor.execute("SELECT risk_level, min_rate, max_rate, meaning FROM risk_rule ORDER BY min_rate DESC")
        rows = cursor.fetchall()
    RISK_RULES[:] = [{"level": row["risk_level"], "min": float(row["min_rate"]), "max": float(row["max_rate"]),
                      "meaning": row["meaning"]} for row in rows]


def validate_rules(texts):
    """texts looks like {"Low": ("90.00", "100.00"), ...}. Returns (ranges, error)."""
    ranges = {}
    for level, (min_text, max_text) in texts.items():
        if not (RATE_PATTERN.fullmatch(min_text) and RATE_PATTERN.fullmatch(max_text)):
            return None, COVERAGE_ERROR
        minimum, maximum = float(min_text), float(max_text)
        if maximum > 100 or minimum > maximum:
            return None, f"{level}: the minimum must not be above the maximum, and both must be 0–100."
        ranges[level] = (minimum, maximum)

    # Lower rate = higher risk, so going up from 0 the order is High, Medium, Low,
    # and each range must start exactly 0.01 after the one before it ends.
    ordered = [ranges["High"], ranges["Medium"], ranges["Low"]]
    if ordered[0][0] != 0 or ordered[-1][1] != 100:
        return None, COVERAGE_ERROR
    for (_, previous_max), (next_min, _) in zip(ordered, ordered[1:]):
        if round(next_min - previous_max, 2) != 0.01:
            return None, COVERAGE_ERROR
    return ranges, None


def save_rules(ranges):
    """Records saved earlier keep their old risk level (FR8). Admins only."""
    with transaction() as cursor:
        require_admin(cursor)
        for level, (minimum, maximum) in ranges.items():
            cursor.execute("UPDATE risk_rule SET min_rate = %s, max_rate = %s WHERE risk_level = %s",
                           (minimum, maximum, level))
        write_log(cursor, "edit_rule", ", ".join(f"{level} {low:.2f}-{high:.2f}" for level, (low, high) in ranges.items()))
    for rule in RISK_RULES:
        rule["min"], rule["max"] = ranges[rule["level"]]


# --- Reading records ---

def find_records(keyword="", date_from=None, date_to=None, media="All media", risk="All levels"):
    """Newest first. A filter that starts with "All" isn't applied."""
    conditions, params = [], []
    if keyword:
        escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append("m.file_name LIKE %s")
        params.append(f"%{escaped}%")
    if date_from:
        conditions.append("DATE(m.uploaded_at) >= %s")
        params.append(date_from)
    if date_to:
        conditions.append("DATE(m.uploaded_at) <= %s")
        params.append(date_to)
    if not media.startswith("All"):
        conditions.append("m.media_type = %s")
        params.append(media.lower())
    if not risk.startswith("All"):
        conditions.append("m.risk_level = %s")
        params.append(risk)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    # file_data is skipped because it can be 50 MB a file and the Summary tab never shows it.
    with transaction() as cursor:
        cursor.execute(f"""
            SELECT m.media_id, m.file_name, m.media_type, m.file_size, m.duration_sec, m.file_hash,
                   m.uploaded_at, m.risk_level, c.actual_total, c.actual_compliant
            FROM media m LEFT JOIN manual_check c ON c.media_id = m.media_id
            {where} ORDER BY m.uploaded_at DESC""", params)
        records = [to_record(row) for row in cursor.fetchall()]
        if records:
            load_children(cursor, {record["id"]: record for record in records})
    return records


def to_record(row):
    manual = None
    if row["actual_total"] is not None:
        manual = {"motorcyclists": row["actual_total"], "compliant": row["actual_compliant"]}
    return {
        "id": row["media_id"],
        "file_name": row["file_name"],
        "path": None,
        "media_type": row["media_type"].capitalize(),
        "extension": os.path.splitext(row["file_name"])[1][1:].upper(),
        "size": row["file_size"],
        "duration": None if row["duration_sec"] is None else float(row["duration_sec"]),
        "file_hash": row["file_hash"],
        "uploaded_at": row["uploaded_at"],
        "risk_level": row["risk_level"],
        "manual_count": manual,
        "events": [],
        "detections": [],
        "notes": [],
    }


def load_children(cursor, records_by_id):
    ids = list(records_by_id)
    placeholders = ", ".join(["%s"] * len(ids))

    cursor.execute(f"""SELECT event_id, media_id, event_no, start_sec, end_sec FROM media_event
                       WHERE media_id IN ({placeholders}) ORDER BY event_no""", ids)
    for row in cursor.fetchall():
        records_by_id[row["media_id"]]["events"].append(
            {"id": row["event_id"], "no": row["event_no"], "start": float(row["start_sec"]), "end": float(row["end_sec"])})

    cursor.execute(f"""SELECT d.detection_id, d.tracking_id, d.helmet_status, d.confidence, d.snapshot_image,
                              d.is_corrected, e.media_id, e.event_no
                       FROM detection d JOIN media_event e ON e.event_id = d.event_id
                       WHERE e.media_id IN ({placeholders}) ORDER BY d.detection_id""", ids)
    for row in cursor.fetchall():
        records_by_id[row["media_id"]]["detections"].append({
            "id": row["detection_id"], "track_id": row["tracking_id"], "event_no": row["event_no"],
            "status": row["helmet_status"], "confidence": row["confidence"],
            "snapshot": read_snapshot(row["snapshot_image"]), "corrected": bool(row["is_corrected"]),
        })

    cursor.execute(f"""SELECT n.note_id, n.media_id, n.reason, n.note_text, n.created_at, u.username
                       FROM review_note n LEFT JOIN user_account u ON u.user_id = n.user_id
                       WHERE n.media_id IN ({placeholders}) ORDER BY n.created_at""", ids)
    for row in cursor.fetchall():
        records_by_id[row["media_id"]]["notes"].append(
            {"id": row["note_id"], "reason": row["reason"], "text": row["note_text"] or "", "author": row["username"] or "(deleted user)",
             "date": row["created_at"]})


def read_snapshot(data):
    """Returns None for a missing or broken image, which the page shows as "Snapshot unavailable" (FR7)."""
    if not data:
        return None
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        return image
    except OSError:
        return None


def snapshot_bytes(image):
    if image is None:
        return None
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


def file_name_taken(file_name, except_media_id=None):
    """True if another saved record already has this file name. MySQL compares it without caring
    about capital letters, so "Junction.mp4" and "junction.mp4" count as the same name."""
    with transaction() as cursor:
        cursor.execute("SELECT 1 FROM media WHERE file_name = %s AND media_id <> %s",
                       (file_name, except_media_id or 0))
        return cursor.fetchone() is not None


def unique_file_name(cursor, file_name):
    """A new upload whose name is already used gets a number added: video.mp4 -> video (2).mp4."""
    base, extension = os.path.splitext(file_name)
    candidate, number = file_name, 2
    while True:
        cursor.execute("SELECT 1 FROM media WHERE file_name = %s", (candidate,))
        if cursor.fetchone() is None:
            return candidate
        candidate = f"{base} ({number}){extension}"
        number += 1


def file_already_saved(file_hash):
    with transaction() as cursor:
        cursor.execute("SELECT 1 FROM media WHERE file_hash = %s", (file_hash,))
        return cursor.fetchone() is not None


# --- Saving and changing records ---
# These save to MySQL first and only then change the dict, so the screen
# never shows something that didn't actually get saved.

def add_record(record):
    """Saves the file with all its events and detections in one go, so nothing is half-saved (FR5)."""
    with open(record["path"], "rb") as file:
        file_data = file.read()
    counts = record_counts(record)
    event_ids = {}
    detection_ids = []

    with transaction() as cursor:
        record["file_name"] = unique_file_name(cursor, record["file_name"])
        cursor.execute("""
            INSERT INTO media (file_name, media_type, file_data, file_size, duration_sec, file_hash,
                               uploaded_at, total_motorcyclists, compliant_count, risk_level)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (record["file_name"], record["media_type"].lower(), file_data, record["size"], record["duration"],
             record["file_hash"], record["uploaded_at"], counts["total"], counts["compliant"], record["risk_level"]))
        media_id = cursor.lastrowid

        for event in event_rows(record):
            cursor.execute("""
                INSERT INTO media_event (media_id, event_no, start_sec, end_sec, total_motorcyclists,
                                         compliant_count, risk_level)
                VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (media_id, event["no"], event["start"], event["end"], event["total"], event["helmet"], event["risk"]))
            event_ids[event["no"]] = cursor.lastrowid

        for detection in record["detections"]:
            cursor.execute("""
                INSERT INTO detection (event_id, tracking_id, helmet_status, confidence, snapshot_image)
                VALUES (%s, %s, %s, %s, %s)""",
                (event_ids[detection["event_no"]], detection["track_id"], detection["status"],
                 detection["confidence"], snapshot_bytes(detection["snapshot"])))
            detection_ids.append(cursor.lastrowid)
        write_log(cursor, "save_upload", f"{record['file_name']}: {counts['compliant']} of {counts['total']} compliant")

    record["id"] = media_id
    for event in record["events"]:
        event["id"] = event_ids[event["no"]]
    for detection, detection_id in zip(record["detections"], detection_ids):
        detection["id"] = detection_id


def update_record(record, file_name):
    with transaction() as cursor:
        cursor.execute("UPDATE media SET file_name = %s WHERE media_id = %s", (file_name, record["id"]))
        write_log(cursor, "edit_record", f"{record['file_name']} -> {file_name}")
    record["file_name"] = file_name


def delete_record(record):
    """Its events, detections, snapshots, notes and manual count are deleted with it (ON DELETE CASCADE, BR10)."""
    with transaction() as cursor:
        cursor.execute("DELETE FROM media WHERE media_id = %s", (record["id"],))
        write_log(cursor, "delete_record", record["file_name"])


def save_totals(cursor, record):
    """Updates the saved counts after a detection is corrected or removed."""
    counts = record_counts(record)
    cursor.execute("""UPDATE media SET total_motorcyclists = %s, compliant_count = %s, risk_level = %s
                      WHERE media_id = %s""",
                   (counts["total"], counts["compliant"], record["risk_level"], record["id"]))
    for event in event_rows(record):
        cursor.execute("""UPDATE media_event SET total_motorcyclists = %s, compliant_count = %s, risk_level = %s
                          WHERE event_id = %s""",
                       (event["total"], event["helmet"], event["risk"], event["id"]))


def toggle_detection_status(record, detection):
    old_status, old_corrected, old_risk = detection["status"], detection["corrected"], record["risk_level"]
    # The new totals depend on this change, so it's applied to the dict first and undone if saving fails.
    detection["status"] = NO_HELMET if old_status == HELMET else HELMET
    detection["corrected"] = True
    recalculate(record)
    try:
        with transaction() as cursor:
            cursor.execute("UPDATE detection SET helmet_status = %s, is_corrected = 1 WHERE detection_id = %s",
                           (detection["status"], detection["id"]))
            save_totals(cursor, record)
            write_log(cursor, "edit_record", f"{record['file_name']}: detection {detection['id']} set to {detection['status']}")
    except DatabaseError:
        detection["status"], detection["corrected"], record["risk_level"] = old_status, old_corrected, old_risk
        raise


def remove_detection(record, detection):
    old_detections, old_risk = record["detections"], record["risk_level"]
    record["detections"] = [d for d in old_detections if d is not detection]
    recalculate(record)
    try:
        with transaction() as cursor:
            cursor.execute("DELETE FROM detection WHERE detection_id = %s", (detection["id"],))
            save_totals(cursor, record)
            write_log(cursor, "edit_record", f"{record['file_name']}: detection {detection['id']} removed")
    except DatabaseError:
        record["detections"], record["risk_level"] = old_detections, old_risk
        raise


def save_manual_count(record, motorcyclists, compliant):
    action = "edit_count_check" if record["manual_count"] else "add_count_check"
    with transaction() as cursor:
        cursor.execute("""
            INSERT INTO manual_check (media_id, user_id, actual_total, actual_compliant) VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE user_id = VALUES(user_id), actual_total = VALUES(actual_total),
                                    actual_compliant = VALUES(actual_compliant)""",
            (record["id"], current_user_id, motorcyclists, compliant))
        write_log(cursor, action, f"{record['file_name']}: {compliant} of {motorcyclists} compliant")
    record["manual_count"] = {"motorcyclists": motorcyclists, "compliant": compliant}


def delete_manual_count(record):
    with transaction() as cursor:
        cursor.execute("DELETE FROM manual_check WHERE media_id = %s", (record["id"],))
        write_log(cursor, "delete_count_check", record["file_name"])
    record["manual_count"] = None


# Why a note was written (review_note.reason). Text is required only for "Other".
NOTE_REASONS = ("Riders hidden or overlapping", "Riders too far, small or blurry", "Helmet hard to see", "Other")
NOTE_LIMIT = 200


def add_note(record, reason, text, author):
    with transaction() as cursor:
        cursor.execute("INSERT INTO review_note (media_id, user_id, reason, note_text) VALUES (%s, %s, %s, %s)",
                       (record["id"], current_user_id, reason, text or None))
        note_id = cursor.lastrowid
        cursor.execute("SELECT created_at FROM review_note WHERE note_id = %s", (note_id,))
        created_at = cursor.fetchone()["created_at"]
        write_log(cursor, "add_note", f"{record['file_name']}: {reason}")
    record["notes"].append({"id": note_id, "reason": reason, "text": text, "author": author, "date": created_at})


def update_note(record, note, reason, text):
    with transaction() as cursor:
        cursor.execute("UPDATE review_note SET reason = %s, note_text = %s WHERE note_id = %s",
                       (reason, text or None, note["id"]))
        write_log(cursor, "edit_note", f"{record['file_name']}: note {note['id']}")
    note["reason"], note["text"] = reason, text


def delete_note(record, note):
    with transaction() as cursor:
        cursor.execute("DELETE FROM review_note WHERE note_id = %s", (note["id"],))
        write_log(cursor, "delete_note", f"{record['file_name']}: note {note['id']} ({note['reason']})")
    record["notes"] = [saved for saved in record["notes"] if saved is not note]


# --- Setup check: python database.py ---

def check_database():
    expected = ["activity_log", "detection", "manual_check", "media",
                "media_event", "review_note", "risk_rule", "user_account"]
    try:
        with transaction() as cursor:
            cursor.execute("SHOW TABLES")
            tables = {list(row.values())[0] for row in cursor.fetchall()}
            print(f"Connected to MySQL. Tables found: {len(tables)}")
            for name in expected:
                if name not in tables:
                    print(f"  MISSING  {name}  -> import motopro.sql again")
                    continue
                cursor.execute(f"SELECT COUNT(*) AS total FROM `{name}`")
                print(f"  OK  {name:<13} {cursor.fetchone()['total']} rows")

            cursor.execute("SHOW COLUMNS FROM risk_rule LIKE 'meaning'")
            if cursor.fetchone() is None:
                print("  risk_rule has no 'meaning' column -> run update_motopro.sql")
            cursor.execute("SHOW COLUMNS FROM user_account LIKE 'role'")
            if cursor.fetchone() is None:
                print("  user_account has no 'role' column -> run migrate_dec2026.sql")
            else:
                cursor.execute("SELECT role, COUNT(*) AS total FROM user_account GROUP BY role")
                roles = {row["role"]: row["total"] for row in cursor.fetchall()}
                print(f"  Accounts: {roles.get('Admin', 0)} Admin, {roles.get('Operator', 0)} Operator"
                      + ("  (none yet: the first person to open MotoPro sets up the Admin account)" if not roles else ""))

            cursor.execute("SHOW VARIABLES LIKE 'max_allowed_packet'")
            packet_mb = int(cursor.fetchone()["Value"]) / (1024 * 1024)
            note = "OK" if packet_mb >= 64 else "TOO SMALL - set max_allowed_packet=64M in my.ini"
            print(f"max_allowed_packet = {packet_mb:.0f} MB ({note})")
    except DatabaseError as error:
        print("Could not connect:", error)
        print("Check that MySQL is started (green) in the XAMPP Control Panel.")

if __name__ == "__main__":
    check_database()

