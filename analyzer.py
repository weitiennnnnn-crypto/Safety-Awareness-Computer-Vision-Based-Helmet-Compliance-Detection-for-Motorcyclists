"""
Checks uploaded files and finds motorcyclists and helmets with three YOLOv8 models:
    yolov8n.pt           finds each person and each motorbike (the standard model, downloads itself once)
    person-motorbike.pt  finds areas where someone is sitting on a motorbike (the riding check)
    helmet.pt            finds helmets

A person counts as a motorcyclist when their box overlaps a motorbike (BR1) and they are
inside a riding area. The riding check stops people standing next to parked bikes from counting.

To test the models on one picture:   python analyzer.py path/to/photo.jpg
or on one moment of a video:         python analyzer.py path/to/video.mp4 12
"""
import hashlib
import math
import os
import sys
import tempfile
from collections import deque
from datetime import datetime

import cv2
import numpy as np
from PIL import Image

import database
from config import (CONFIDENCE_THRESHOLD, FRAME_STEP, HELMET_CLASS, HELMET_CONFIDENCE, HELMET_IMAGE_SIZE,
                    HELMET_MODEL_PATH, LIVE_SMOOTHING_FRAMES, MIN_TRACK_FRAMES, MOTORBIKE_CLASS, NO_HELMET_CLASS,
                    PEOPLE_CONFIDENCE, PEOPLE_IMAGE_SIZE, PEOPLE_MODEL_PATH, PERSON_CLASS, RIDING_CLASS,
                    RIDING_MODEL_PATH)

# File limits from BR7. These are rules of the system, not saved data, so they stay in code.
IMAGE_TYPES = {".jpg", ".jpeg", ".png"}
VIDEO_TYPES = {".mp4"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024
MAX_VIDEO_SECONDS = 120
EVENT_SECONDS = 10

# BR1: a person is on a motorbike when at least this share of their box overlaps it.
MIN_BIKE_OVERLAP = 0.1
# Riding check: at least this share of the person's box must be inside a riding area.
MIN_INSIDE_RIDING_AREA = 0.5
# Riding check, second way: a seated rider's box ends above the bottom of the bike (their feet are
# on the footrest, the bike's wheels touch the road), and the middle of the rider is over the bike.
# Someone standing beside a parked bike has their feet on the road, level with the wheels.
SEATED_MARGIN = 0.05
# BR2: the head region is the top part of a person's box. A helmet often sticks out
# a little above the box, so the region starts slightly above it.
HEAD_REGION_TOP = -0.1
HEAD_REGION_BOTTOM = 0.35
# Uploads: the close-up cut around each rider's head for the helmet check (BR2).
HEAD_CROP_SIDE = 0.15    # extra width on each side, as a share of the rider's box width
HEAD_CROP_ABOVE = 0.15   # extra height above the box, because helmets stick out above it
HEAD_CROP_BOTTOM = 0.45  # the close-up ends this far down the rider's box (head and shoulders)

# Box colours (OpenCV uses blue, green, red order). They match the app's green, red and blue.
GREEN = (162, 213, 74)
RED = (150, 143, 255)
BLUE = (252, 178, 129)

MODEL_PATHS = {"people": PEOPLE_MODEL_PATH, "riding": RIDING_MODEL_PATH, "helmet": HELMET_MODEL_PATH}
STANDARD_MODEL = "yolov8n.pt"

_models = {}
_live_history = {}  # live camera: each tracked person's recent head checks


class ModelError(Exception):
    pass


# --- Loading the models ---

def load_model(path):
    """Opens one model file. Raises ModelError with a readable reason if it can't."""
    try:
        from ultralytics import YOLO  # imported here because it takes a few seconds to load
    except ImportError as error:
        raise ModelError("Ultralytics isn't installed. Run: pip install ultralytics") from error

    if not os.path.exists(path):
        if os.path.basename(path) != STANDARD_MODEL:
            raise ModelError(f"Model file not found: {path}")
        path = STANDARD_MODEL  # Ultralytics downloads the standard model by name (needs internet the first time)
    try:
        return YOLO(str(path))
    except Exception as error:
        raise ModelError(f"{os.path.basename(str(path))} could not be loaded: {error}") from error


def load_models(*names):
    """Loads the named models ("people", "riding", "helmet") once, then reuses them."""
    for name in names:
        if name not in _models:
            _models[name] = load_model(MODEL_PATHS[name])
    return _models


def run_model(model, frame, track=False, classes=None, conf=CONFIDENCE_THRESHOLD, imgsz=640):
    """classes limits the result to those class numbers, e.g. only people and motorbikes from yolov8n.
    imgsz is the size the model works at: bigger finds smaller objects but is slower."""
    options = {"conf": conf, "imgsz": imgsz, "verbose": False, "classes": classes}
    if track:
        # persist=True tells the tracker this frame follows the previous one, so IDs carry over.
        return model.track(frame, persist=True, **options)[0]
    return model.predict(frame, **options)[0]


def read_boxes(result, class_number):
    """Turns one YOLO result into a list of {"box", "confidence", "track_id"} for one class."""
    boxes = result.boxes
    track_ids = boxes.id.tolist() if boxes.id is not None else [None] * len(boxes)
    found = []
    for box, confidence, found_class, track_id in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist(), track_ids):
        if int(found_class) == class_number:
            found.append({"box": box, "confidence": confidence, "track_id": None if track_id is None else int(track_id)})
    return found


# --- Rules for riders and helmets ---

def overlap_ratio(box, other):
    """How much of `box` is covered by `other`, from 0 (not at all) to 1 (completely)."""
    width = min(box[2], other[2]) - max(box[0], other[0])
    height = min(box[3], other[3]) - max(box[1], other[1])
    area = (box[2] - box[0]) * (box[3] - box[1])
    if width <= 0 or height <= 0 or area <= 0:
        return 0.0
    return width * height / area


def best_in_head_region(person_box, boxes):
    """The highest confidence among boxes whose centre is in the person's head region, or None if there are none."""
    x1, y1, x2, y2 = person_box
    height = y2 - y1
    head_top, head_bottom = y1 + height * HEAD_REGION_TOP, y1 + height * HEAD_REGION_BOTTOM
    found = [box["confidence"] for box in boxes
             if x1 <= (box["box"][0] + box["box"][2]) / 2 <= x2 and head_top <= (box["box"][1] + box["box"][3]) / 2 <= head_bottom]
    return max(found, default=None)


def decide_head(helmet, bare_head):
    """helmet.pt finds both helmets and bare heads, so when it sees both on the same head,
    the more confident one wins. Returns HELMET, NO_HELMET, or None when it saw neither."""
    if helmet is None and bare_head is None:
        return None
    if bare_head is None or (helmet is not None and helmet >= bare_head):
        return database.HELMET
    return database.NO_HELMET


def head_check(person_box, helmets, bare_heads):
    """BR2 for one person in one frame, using helmet boxes found in the whole frame (live camera)."""
    return decide_head(best_in_head_region(person_box, helmets), best_in_head_region(person_box, bare_heads))


def head_crop_area(frame, person_box):
    """The close-up area around a rider's head and shoulders, kept inside the frame.
    Returns (x1, y1, x2, y2) in whole pixels, or None if it is too small to check."""
    x1, y1, x2, y2 = person_box
    width, height = x2 - x1, y2 - y1
    frame_height, frame_width = frame.shape[:2]
    left = max(0, int(x1 - width * HEAD_CROP_SIDE))
    right = min(frame_width, int(x2 + width * HEAD_CROP_SIDE))
    top = max(0, int(y1 - height * HEAD_CROP_ABOVE))
    bottom = min(frame_height, int(y1 + height * HEAD_CROP_BOTTOM))
    if right - left < 8 or bottom - top < 8:
        return None
    return left, top, right, bottom


def best_in_close_up(result, class_number, person_box, area):
    """Highest confidence of one class in a close-up, counting only boxes whose middle is above the
    rider (so the head of a passenger or a rider beside them doesn't count)."""
    left, top = area[0], area[1]
    found = [box["confidence"] for box in read_boxes(result, class_number)
             if person_box[0] <= left + (box["box"][0] + box["box"][2]) / 2 <= person_box[2]]
    return max(found, default=None)


def check_heads(frame, riders):
    """BR2 for uploads: the helmet model looks at a close-up of each rider's head instead of the whole
    frame. In a 1920-pixel video a head is only about 10-15 pixels tall once the whole frame is shrunk
    for the model, which is too small to see a helmet. In a close-up the same head fills the picture.
    All the close-ups go to the model in one batch. Returns one HELMET, NO_HELMET or None per rider."""
    checks = [None] * len(riders)
    areas = [head_crop_area(frame, rider["box"]) for rider in riders]
    to_check = [index for index, area in enumerate(areas) if area is not None]
    if not to_check:
        return checks
    close_ups = [frame[areas[i][1]:areas[i][3], areas[i][0]:areas[i][2]] for i in to_check]
    results = load_models("helmet")["helmet"].predict(close_ups, conf=HELMET_CONFIDENCE,
                                                       imgsz=HELMET_IMAGE_SIZE, verbose=False)
    for index, result in zip(to_check, results):
        box, area = riders[index]["box"], areas[index]
        checks[index] = decide_head(best_in_close_up(result, HELMET_CLASS, box, area),
                                    best_in_close_up(result, NO_HELMET_CLASS, box, area))
    return checks


def majority_status(checks):
    """BR4: the status seen most often. Frames where the head wasn't seen (None) don't vote.
    A tie, or no votes at all, counts as No Helmet, the safer choice."""
    votes = [check for check in checks if check is not None]
    helmet_votes = votes.count(database.HELMET)
    return database.HELMET if helmet_votes > len(votes) / 2 else database.NO_HELMET


def find_helmets(frame):
    """Runs helmet.pt once and splits its boxes into helmets and bare heads."""
    result = run_model(load_models("helmet")["helmet"], frame)
    return read_boxes(result, HELMET_CLASS), read_boxes(result, NO_HELMET_CLASS)


def on_a_motorbike(people, motorbikes):
    """BR1: people whose box overlaps a motorbike. A passenger is a separate person, so they count too."""
    return [person for person in people
            if any(overlap_ratio(person["box"], bike["box"]) >= MIN_BIKE_OVERLAP for bike in motorbikes)]


def seated_on(person_box, bike_box):
    """True when the person looks seated on this bike: the middle of the person is over the bike,
    and the person's box ends above the bottom of the bike (feet on the footrest, not on the road)."""
    middle = (person_box[0] + person_box[2]) / 2
    bike_height = bike_box[3] - bike_box[1]
    return bike_box[0] <= middle <= bike_box[2] and person_box[3] <= bike_box[3] - bike_height * SEATED_MARGIN


def in_riding_area(people, riding_areas, motorbikes=()):
    """The riding check: drops people who are only standing next to a parked bike.
    A person passes if person-motorbike.pt put them inside a riding area, OR if they look seated on a
    bike. The second way catches riders the riding model misses (it often misses large, close riders),
    so a rider doesn't keep passing in one frame and failing in the next."""
    return [person for person in people
            if any(overlap_ratio(person["box"], area["box"]) >= MIN_INSIDE_RIDING_AREA for area in riding_areas)
            or any(seated_on(person["box"], bike["box"]) for bike in motorbikes)]


def detect_helmets(frame):
    """Live camera (FR3): checks everyone in view, no motorbike needed.
    Each person's status is the majority of their last few frames, so a small movement
    that hides the helmet for one frame doesn't flip the result.
    Returns (frame with boxes drawn, number with a helmet, number without)."""
    if "live" not in _models:
        _models["live"] = load_model(PEOPLE_MODEL_PATH)  # its own copy, because tracking keeps state
    people = read_boxes(run_model(_models["live"], frame, track=True, classes=[PERSON_CLASS]), PERSON_CLASS)
    # Same helmet check as uploads: the helmet model looks at a close-up of each person's head,
    # which is much more reliable than looking for a small helmet in the whole picture.
    head_checks = check_heads(frame, people)

    annotated = frame.copy()
    with_helmet = 0
    recent_checks = {}
    for person, head in zip(people, head_checks):
        checks = _live_history.get(person["track_id"], deque(maxlen=LIVE_SMOOTHING_FRAMES))
        checks.append(head)
        recent_checks[person["track_id"]] = checks
        wearing = majority_status(checks) == database.HELMET
        with_helmet += wearing
        draw_box(annotated, person["box"], "Helmet" if wearing else "No Helmet", GREEN if wearing else RED)

    # Only keep the history of people still in view.
    _live_history.clear()
    _live_history.update(recent_checks)
    return annotated, with_helmet, len(people) - with_helmet


def reset_live():
    """Called when the camera starts, so tracking and history begin fresh."""
    _models.pop("live", None)
    _live_history.clear()


def detect_motorcyclists(frame, tracker=None):
    """Uploads: finds the motorcyclists in one frame and checks each one's head.
    Pass a tracker model for videos, so each person keeps the same ID from frame to frame.
    Returns (riders, motorbikes). Each rider is {"box", "confidence", "track_id", "check", "status"}:
    "check" is this frame's head check (can be None), "status" is the final answer for a single image."""
    models = load_models("people", "riding", "helmet")
    result = run_model(tracker or models["people"], frame, track=tracker is not None,
                       classes=[PERSON_CLASS, MOTORBIKE_CLASS], conf=PEOPLE_CONFIDENCE, imgsz=PEOPLE_IMAGE_SIZE)
    people = read_boxes(result, PERSON_CLASS)
    motorbikes = read_boxes(result, MOTORBIKE_CLASS)

    # The riding and helmet models only run when they're needed, to save time.
    riders = on_a_motorbike(people, motorbikes)
    if riders:
        riders = in_riding_area(riders, read_boxes(run_model(models["riding"], frame), RIDING_CLASS), motorbikes)
    for rider, check in zip(riders, check_heads(frame, riders)):
        rider["check"] = check
        rider["status"] = check or database.NO_HELMET
    return riders, motorbikes


# --- Drawing ---

def draw_box(frame, box, label, color):
    x1, y1, x2, y2 = (int(value) for value in box)
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
    cv2.putText(frame, label, (x1, max(y1 - 6, 14)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)


def draw_detections(frame, riders, motorbikes):
    """FR2: green box = helmet, red box = no helmet, blue box = motorcycle. People not on a motorbike get no box."""
    annotated = frame.copy()
    for bike in motorbikes:
        draw_box(annotated, bike["box"], "Motorcycle", BLUE)
    for rider in riders:
        wearing = rider["status"] == database.HELMET
        draw_box(annotated, rider["box"], "Helmet" if wearing else "No Helmet", GREEN if wearing else RED)
    return annotated


def crop(frame, box):
    x1, y1, x2, y2 = (max(0, int(value)) for value in box)
    piece = frame[y1:y2, x1:x2]
    return piece.copy() if piece.size else None


# --- Files ---

def read_image(path):
    # cv2.imread can't open Windows paths with non-English letters, so read the bytes first.
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def write_image(path, image):
    # Same reason as read_image: cv2.imwrite can fail on non-English paths.
    cv2.imencode(os.path.splitext(path)[1], image)[1].tofile(path)


def temp_file(suffix):
    handle, path = tempfile.mkstemp(prefix="motopro_", suffix=suffix)
    os.close(handle)
    return path


def calc_file_hash(path):
    sha256 = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def read_video_duration(path):
    capture = cv2.VideoCapture(path)
    fps = capture.get(cv2.CAP_PROP_FPS)
    frame_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    capture.release()
    if fps <= 0 or frame_count <= 0:
        return None
    return frame_count / fps


def validate_file(path):
    """Returns (file_info, None) for a good file, or (None, error message)."""
    extension = os.path.splitext(path)[1].lower()
    if extension not in IMAGE_TYPES | VIDEO_TYPES:
        return None, "File type not supported. Use jpg, jpeg, png or mp4."

    is_video = extension in VIDEO_TYPES
    size = os.path.getsize(path)
    if size > (MAX_VIDEO_BYTES if is_video else MAX_IMAGE_BYTES):
        return None, "File is too large. Images up to 10 MB, videos up to 50 MB."

    duration = None
    if is_video:
        duration = read_video_duration(path)
        if duration is None:
            return None, "This video could not be read. Try another file."
        if duration > MAX_VIDEO_SECONDS:
            return None, "Video is too long. Maximum 120 seconds."
    elif read_image(path) is None:
        return None, "This image could not be read. Try another file."

    return {
        "path": path,
        "file_name": os.path.basename(path),
        "media_type": "Video" if is_video else "Image",
        "extension": extension[1:].upper(),
        "size": size,
        "duration": duration,
        "file_hash": calc_file_hash(path),
    }, None


# --- Analysing a whole file ---

def analyze_file(file_info, on_progress=lambda done, total: None):
    """Finds every motorcyclist in the file and returns a record ready to save.
    record["preview_path"] is a temporary copy with the boxes drawn, shown on the Results page."""
    if file_info["media_type"] == "Image":
        events, detections, preview_path = analyze_image(file_info)
        on_progress(1, 1)
    else:
        events, detections, preview_path = analyze_video(file_info, on_progress)

    record = {**file_info, "preview_path": preview_path, "uploaded_at": datetime.now(), "events": events,
              "detections": detections, "manual_count": None, "notes": []}
    database.recalculate(record)
    return record


def analyze_image(file_info):
    frame = read_image(file_info["path"])
    riders, motorbikes = detect_motorcyclists(frame)
    detections = [new_detection(index + 1, 1, None, rider["status"], rider["confidence"], crop(frame, rider["box"]))
                  for index, rider in enumerate(riders)]

    preview_path = temp_file(os.path.splitext(file_info["path"])[1].lower())
    write_image(preview_path, draw_detections(frame, riders, motorbikes))
    return [{"no": 1, "start": 0, "end": 0}], detections, preview_path


def analyze_video(file_info, on_progress):
    load_models("people", "riding", "helmet")
    # A fresh copy of the people model for each video, so tracking IDs start from scratch.
    tracker = load_model(PEOPLE_MODEL_PATH)

    duration = file_info["duration"]
    events = [{"no": n + 1, "start": n * EVENT_SECONDS, "end": min((n + 1) * EVENT_SECONDS, duration)}
              for n in range(max(1, math.ceil(duration / EVENT_SECONDS)))]

    capture = cv2.VideoCapture(file_info["path"])
    fps = capture.get(cv2.CAP_PROP_FPS) or 30
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    size = (int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    preview_path = temp_file(".mp4")
    writer = cv2.VideoWriter(preview_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, size)

    tracks = {}
    riders, motorbikes = [], []
    frame_index = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        # Running the models on every frame is slow, so only every FRAME_STEP-th frame is checked.
        # The frames in between reuse the last boxes, so the preview still looks smooth.
        if frame_index % FRAME_STEP == 0:
            riders, motorbikes = detect_motorcyclists(frame, tracker)
            event_no = min(int(frame_index / fps // EVENT_SECONDS) + 1, len(events))
            for rider in riders:
                remember_rider(tracks, rider, frame, event_no)
        if writer.isOpened():
            writer.write(draw_detections(frame, riders, motorbikes))
        frame_index += 1
        on_progress(frame_index, total_frames)

    capture.release()
    preview_ok = writer.isOpened()
    writer.release()
    if not preview_ok:  # the annotated copy couldn't be written, so the Results page shows the original
        os.remove(preview_path)
        preview_path = None
    return events, tracks_to_detections(tracks), preview_path


def remember_rider(tracks, rider, frame, event_no):
    """Collects every sighting of a tracked rider, so they're counted once at the end (BR4).
    The event is the one they first appear in (BR5)."""
    if rider["track_id"] is None:  # the tracker hasn't given this rider an ID yet
        return
    track = tracks.setdefault(rider["track_id"], {"event_no": event_no, "checks": [], "confidence": 0.0, "crop": None})
    track["checks"].append(rider["check"])
    if rider["confidence"] > track["confidence"]:  # keep the clearest sighting as the snapshot (BR13)
        track["confidence"] = rider["confidence"]
        track["crop"] = crop(frame, rider["box"])


def tracks_to_detections(tracks):
    """BR4: one detection per rider, using the status they had most often."""
    detections = []
    for track_id, track in tracks.items():
        if len(track["checks"]) < MIN_TRACK_FRAMES:  # seen too briefly, probably a false detection
            continue
        status = majority_status(track["checks"])
        detections.append(new_detection(len(detections) + 1, track["event_no"], track_id, status, track["confidence"], track["crop"]))
    return detections


def new_detection(detection_id, event_no, track_id, status, confidence, crop_image):
    return {"id": detection_id, "track_id": track_id, "event_no": event_no, "status": status,
            "confidence": round(confidence, 4), "snapshot": to_snapshot(crop_image), "corrected": False}


def to_snapshot(crop_image):
    if crop_image is None:
        return None
    return Image.fromarray(cv2.cvtColor(crop_image, cv2.COLOR_BGR2RGB))


# --- Quick test: python analyzer.py photo.jpg   or   python analyzer.py video.mp4 12 ---

def read_video_frame(path, second):
    capture = cv2.VideoCapture(path)
    capture.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
    ok, frame = capture.read()
    capture.release()
    return frame if ok else None


def test_frame(path, second=None):
    """Shows what each model found and where riders get dropped, so you can see which step needs tuning."""
    frame = read_video_frame(path, second) if second is not None else read_image(path)
    if frame is None:
        print("Could not read", path)
        return
    models = load_models("people", "riding", "helmet")

    result = run_model(models["people"], frame, classes=[PERSON_CLASS, MOTORBIKE_CLASS],
                       conf=PEOPLE_CONFIDENCE, imgsz=PEOPLE_IMAGE_SIZE)
    people, motorbikes = read_boxes(result, PERSON_CLASS), read_boxes(result, MOTORBIKE_CLASS)
    riding_areas = read_boxes(run_model(models["riding"], frame), RIDING_CLASS)
    on_bike = on_a_motorbike(people, motorbikes)
    by_area = in_riding_area(on_bike, riding_areas)
    riders = in_riding_area(on_bike, riding_areas, motorbikes)
    checks = check_heads(frame, riders)

    print(f"1. yolov8n.pt found          {len(people)} person(s) and {len(motorbikes)} motorbike(s)"
          f"   (confidence {PEOPLE_CONFIDENCE}, size {PEOPLE_IMAGE_SIZE})")
    print(f"2. On a motorbike (BR1):     {len(on_bike)}")
    print(f"3. person-motorbike.pt found {len(riding_areas)} riding area(s); {len(by_area)} rider(s) inside one")
    print(f"4. Riding (area or seated):  {len(riders)}   <- motorcyclists counted")
    print(f"5. Helmet check on each rider's head close-up (confidence {HELMET_CONFIDENCE}):")
    for number, (rider, check) in enumerate(zip(riders, checks), start=1):
        area = head_crop_area(frame, rider["box"])
        if area is not None:
            write_image(f"analyzer_head_{number}.png", frame[area[1]:area[3], area[0]:area[2]])
        print(f"   Rider {number}: {check or 'head not seen -> No Helmet'}   (close-up saved as analyzer_head_{number}.png)")

    # Riders get green/red, motorbikes blue. Extra colours: orange = riding area, grey = person not counted.
    annotated = frame.copy()
    for person in people:
        if not any(person is rider for rider in riders):
            draw_box(annotated, person["box"], "not counted", (160, 160, 160))
    annotated = draw_detections(annotated, [{**r, "status": c or database.NO_HELMET} for r, c in zip(riders, checks)],
                                motorbikes)
    for area in riding_areas:
        draw_box(annotated, area["box"], "riding area", (0, 140, 255))
    write_image("analyzer_test.png", annotated)
    print("Saved the picture with boxes as analyzer_test.png")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        test_frame(sys.argv[1])
    elif len(sys.argv) == 3:
        test_frame(sys.argv[1], float(sys.argv[2]))
    else:
        print("Usage: python analyzer.py photo.jpg")
        print("   or: python analyzer.py video.mp4 12      (tests the frame at 12 seconds)")
