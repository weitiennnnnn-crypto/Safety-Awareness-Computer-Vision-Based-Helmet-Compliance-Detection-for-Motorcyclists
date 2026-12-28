from pathlib import Path

# Images used by the pages
BASE_DIR = Path(__file__).resolve().parent
APP_LOGO_PATH = BASE_DIR / "assets" / "img" / "shield-half.png"
LOCK_LOGO_PATH = BASE_DIR / "assets" / "img" / "lock.png"
ALERT_TRI_PATH = BASE_DIR / "assets" / "img" / "alert.png"
TRI_DOWN_PATH = BASE_DIR / "assets" / "img" / "chevron-down.png"

APP_TITLE = "MotoPro - Helmet Compliance"

# YOLOv8 models, in the "models" folder next to main.py.
PEOPLE_MODEL_PATH = BASE_DIR / "models" / "yolov8n.pt"            # if it's not there, it downloads itself once
RIDING_MODEL_PATH = BASE_DIR / "models" / "person-motorbike.pt"
HELMET_MODEL_PATH = BASE_DIR / "models" / "helmet.pt"

# Which class number to use in each model.
PERSON_CLASS = 0     # yolov8n.pt (standard COCO model): 0 = person
MOTORBIKE_CLASS = 3  # yolov8n.pt: 3 = motorcycle
RIDING_CLASS = 0     # person-motorbike.pt has one class: 0 = person-motorbike
HELMET_CLASS = 0    #  helmet.pt: 0 = head without a helmet
NO_HELMET_CLASS = 1  # helmet.pt: 1 = helmet (its class names came out wrong, checked with: python analyzer.py photo.jpg)
CONFIDENCE_THRESHOLD = 0.4  # detections less sure than this are ignored (FR2: adjustable). Used for the riding model and the live camera.
PEOPLE_CONFIDENCE = 0.25    # uploads: lower for people and motorbikes, so small and far riders are still found
HELMET_CONFIDENCE = 0.25    # uploads: helmet check on the close-up of each rider's head
PEOPLE_IMAGE_SIZE = 960     # uploads: size yolov8n works at. 640 = faster but misses small riders, 1280 = finds more but slower
HELMET_IMAGE_SIZE = 320     # the head close-ups are small, so a small size is enough and fast
FRAME_STEP = 3              # in videos, check every 3rd frame; lower is more accurate but slower
MIN_TRACK_FRAMES = 3        # a rider must be seen in at least 3 checked frames to be counted (BR4)
LIVE_SMOOTHING_FRAMES = 10  # live camera: each person's status is the majority of their last 10 frames

# MySQL in XAMPP. These are XAMPP's defaults; change them only if you gave root a password.
DB_CONFIG = {
    # Use 127.0.0.1, not "localhost": on Windows, "localhost" tries IPv6 first and every query waits a second or two.
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "motopro",
    "connection_timeout": 5,  # give up after 5 seconds instead of hanging if MySQL is off
}

# Colours
BG_APP = "#07131d"
DARK_BLUE_BG = "#0B101A"
BLUE_TEXT = "#81B2FC"
WHITE_TEXT = "#F1F5FC"
GREY_TEXT = "#9BAAC0"
BTN_DARK_BLUE = "#223C61"

# Fonts
SMALL_FONT = ("Inter", 8, "normal")
