"""
Creates a login account. MotoPro has no sign-up screen, so this is the only way to add one.

Run it from a terminal (not VS Code's "Run Code" button, which can't take typing):

    python create_accounts.py

Run it once per account. The password is saved hashed, never as plain text (BR8).
"""
import sys
from getpass import getpass

from mysql.connector import Error, IntegrityError

import database


def main():
    if not sys.stdin.isatty():
        print("Warning: this window may not accept typing. If nothing happens, run it from a terminal instead.")

    print("Create a MotoPro account.")
    username = input("Username (up to 50 characters): ").strip()
    if not username or len(username) > 50:
        print("Username is required and must be up to 50 characters.")
        return

    # getpass hides the password completely, so tell people the screen staying blank is normal.
    print("Nothing will show while you type the password. That's normal. Press Enter when done.")
    password = getpass("Password (at least 8 characters): ")
    if len(password) < 8:
        print("Password must have at least 8 characters.")
        return
    if len(password.encode()) > 72:
        print("Password must be at most 72 characters.")
        return
    if getpass("Type the password again: ") != password:
        print("Passwords do not match.")
        return

    print("Connecting to MySQL...")
    try:
        with database.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO user_account (username, password_hash) VALUES (%s, %s)",
                (username, database.hash_password(password)),
            )
            conn.commit()
        print(f"Account '{username}' created.")
    except IntegrityError:
        print(f"The username '{username}' already exists.")
    except Error as error:
        print("Database error:", error)
        print("Check that MySQL is started (green) in the XAMPP Control Panel.")


if __name__ == "__main__":
    main()
