import cv2
import customtkinter as ctk
from PIL import Image

from analyzer import ModelError, detect_helmets, load_models, reset_live
from config import ALERT_TRI_PATH
from widgets import (BUTTON_STYLES, CARD, MUTED, SCROLL_STYLE, TEXT, TONES, create_badge, create_button,
                     create_label, create_page_header, fit_image, font)

FEED_SIZE = (900, 500)
FRAME_DELAY_MS = 30
IDLE_FEED_TEXT = "Your camera preview will appear here\nStart the camera to check helmet compliance."


class LiveCamPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, controller=None):
        super().__init__(parent, **SCROLL_STYLE)
        self.controller = controller

        # --- Camera state ---
        self.cap = None
        self.is_running = False
        self.frame_job = None
        self.alert_state = None

        self.alert_image = ctk.CTkImage(light_image=Image.open(ALERT_TRI_PATH), size=(24, 24))

        create_page_header(self, "SAFETY AWARENESS", "Live camera", "Demonstration only. Nothing here is captured, uploaded or saved. Use Upload Image/Video for analysis.")
        self.create_feed_bar()
        self.create_main_section()
        self.create_alert_banner()
        self.create_status_row()
        self.show_idle_state()

    def create_feed_bar(self):
        feed_bar = ctk.CTkFrame(self, fg_color="transparent")
        feed_bar.pack(fill="x", padx=30, pady=(0, 12))
        create_label(feed_bar, "CAMERA FEED", 11, "bold").pack(side="left")
        self.live_badge = create_badge(feed_bar, "●  LIVE", "green", width=70)
        self.source_lbl = create_label(feed_bar, "", 12)
        self.source_lbl.place(relx=0.5, rely=0.5, anchor="center")

    def create_main_section(self):
        main_row = ctk.CTkFrame(self, fg_color="transparent")
        main_row.pack(fill="x", padx=30)
        main_row.grid_columnconfigure(1, weight=1)

        self.cam_feed = ctk.CTkLabel(main_row, text=IDLE_FEED_TEXT, font=font(14), text_color=MUTED, fg_color=CARD,
                                     corner_radius=12, width=FEED_SIZE[0], height=FEED_SIZE[1])
        self.cam_feed.grid(row=0, column=0, padx=(0, 24), sticky="n")

        overview = ctk.CTkFrame(main_row, fg_color=CARD, corner_radius=12)
        overview.grid(row=0, column=1, sticky="nsew")

        create_label(overview, "Detection overview", 18, "bold", TEXT).pack(anchor="w", padx=24, pady=(24, 0))
        create_label(overview, "Current frame • Updates in real time", 11).pack(anchor="w", padx=24)

        create_label(overview, "People in view", 12).pack(anchor="w", padx=24, pady=(24, 0))
        self.people_count_lbl = create_label(overview, "00", 52, "bold", TEXT)
        self.people_count_lbl.pack(anchor="w", padx=24)

        counts = ctk.CTkFrame(overview, fg_color="transparent")
        counts.pack(fill="x", padx=24)
        counts.grid_columnconfigure((0, 1), weight=1)
        self.with_helmet_lbl = self.create_count(counts, 0, "With helmet", TONES["green"][0])
        self.without_helmet_lbl = self.create_count(counts, 1, "Without helmet", TONES["red"][0])

        create_label(overview, "DETECTION LEGEND", 10, "bold").pack(anchor="w", padx=24, pady=(24, 8))
        legend = ctk.CTkFrame(overview, fg_color="transparent")
        legend.pack(fill="x", padx=24)
        create_badge(legend, "Helmet detected", "green", width=140).pack(side="left", padx=(0, 12))
        create_badge(legend, "No helmet", "red", width=110).pack(side="left")

        create_label(overview, "Keep riders' heads visible and ensure good lighting for clearer detections.",
                     11, wraplength=300, justify="left").pack(anchor="w", padx=24, pady=(20, 0))

        self.start_stop_cam_button = create_button(overview, "Start Camera", self.toggle_camera, height=44)
        self.start_stop_cam_button.pack(side="bottom", fill="x", padx=24, pady=24)

    def create_count(self, parent, column, caption, color):
        cell = ctk.CTkFrame(parent, fg_color="transparent")
        cell.grid(row=0, column=column, sticky="w")
        count_lbl = create_label(cell, "00", 32, "bold", color)
        count_lbl.pack(anchor="w")
        create_label(cell, caption, 12).pack(anchor="w")
        return count_lbl

    def create_alert_banner(self):
        self.alert_banner = ctk.CTkFrame(self, corner_radius=12)
        self.alert_banner.pack(fill="x", padx=30, pady=(24, 0))

        self.alert_icon = ctk.CTkLabel(self.alert_banner, image=self.alert_image, text="", width=24)
        self.alert_text = ctk.CTkFrame(self.alert_banner, fg_color="transparent")
        self.alert_text.pack(side="left", padx=24, pady=16)
        self.alert_title_lbl = create_label(self.alert_text, "", 16, "bold")
        self.alert_title_lbl.pack(anchor="w")
        self.alert_detail_lbl = create_label(self.alert_text, "", 12)
        self.alert_detail_lbl.pack(anchor="w")

    def create_status_row(self):
        status_row = ctk.CTkFrame(self, fg_color="transparent")
        status_row.pack(fill="x", padx=30, pady=(16, 24))
        self.cam_connection_lbl = create_label(status_row, "", 12)
        self.cam_connection_lbl.pack(side="left")
        create_label(status_row, "Live monitoring only. Use Upload Image/Video to save an analysis.", 12).pack(side="right")

    def set_alert(self, tone, title, detail):
        # This runs on every frame, so only redraw when the message actually changes.
        if self.alert_state == (tone, title, detail):
            return
        self.alert_state = (tone, title, detail)

        text_color, fg_color = TONES[tone]
        self.alert_banner.configure(fg_color=fg_color)
        self.alert_title_lbl.configure(text=title, text_color=text_color)
        self.alert_detail_lbl.configure(text=detail)
        if tone == "red":
            self.alert_icon.pack(side="left", padx=(24, 0), before=self.alert_text)
        else:
            self.alert_icon.pack_forget()

    def set_connected(self, connected):
        if connected:
            self.cam_connection_lbl.configure(text="●  Camera connected", text_color=TONES["green"][0])
        else:
            self.cam_connection_lbl.configure(text="●  Camera is not connected", text_color=MUTED)

    def show_counts(self, with_helmet, without_helmet):
        self.people_count_lbl.configure(text=f"{with_helmet + without_helmet:02d}")
        self.with_helmet_lbl.configure(text=f"{with_helmet:02d}")
        self.without_helmet_lbl.configure(text=f"{without_helmet:02d}")

    def show_feedback(self, with_helmet, without_helmet):
        total = with_helmet + without_helmet
        if total == 0:
            self.set_alert("blue", "No person detected", "Keep riders' heads visible and well lit.")
        elif without_helmet == 0:
            self.set_alert("green", "Helmet detected. You are ready to ride safely.", "Everyone in view is wearing a helmet.")
        elif with_helmet == 0:
            self.set_alert("red", "Helmet not detected. Please wear a helmet.", "Nobody in view is wearing a helmet.")
        else:
            people = "person is" if without_helmet == 1 else "people are"
            self.set_alert("red", f"Not everyone is wearing a helmet ({without_helmet} of {total}). Please wear a helmet.",
                           f"{without_helmet} {people} currently without a helmet.")

    def show_idle_state(self):
        self.live_badge.pack_forget()
        self.source_lbl.configure(text="Webcam source")
        self.start_stop_cam_button.configure(text="Start Camera", **BUTTON_STYLES["primary"])
        self.cam_feed.configure(image="", text=IDLE_FEED_TEXT)
        self.show_counts(0, 0)
        self.set_connected(False)
        self.set_alert("blue", "Start the camera to begin monitoring helmet compliance.",
                       "Camera access is only used during live monitoring.")

    def toggle_camera(self):
        if self.is_running:
            self.stop_camera()
        else:
            self.start_camera()

    def start_camera(self):
        self.set_alert("blue", "Loading the helmet model...", "This takes a few seconds the first time.")
        self.update_idletasks()
        try:
            load_models("people", "helmet")
            reset_live()
        except ModelError as error:
            self.set_alert("red", "The helmet model could not be loaded.", str(error))
            return

        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            self.cap.release()
            self.cap = None
            self.set_alert("red", "Camera could not be opened. Please check your camera.",
                           "Make sure it is connected and not being used by another app.")
            return

        self.is_running = True
        width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.source_lbl.configure(text=f"Built-in webcam  ·  {width} × {height}")
        self.live_badge.pack(side="left", padx=20)
        self.start_stop_cam_button.configure(text="Stop Camera", **BUTTON_STYLES["secondary"])
        self.set_connected(True)
        self.update_frame()

    def update_frame(self):
        if not self.is_running:
            return

        ok, frame = self.cap.read()
        if not ok:
            self.stop_camera()
            self.set_alert("red", "Camera feed lost.", "Check the camera connection, then start it again.")
            return

        annotated, with_helmet, without_helmet = detect_helmets(frame)
        image = Image.fromarray(cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB))
        self.cam_feed.configure(image=fit_image(image, *FEED_SIZE), text="")
        self.show_counts(with_helmet, without_helmet)
        self.show_feedback(with_helmet, without_helmet)
        self.frame_job = self.after(FRAME_DELAY_MS, self.update_frame)

    def stop_camera(self):
        if not self.is_running:
            return
        self.is_running = False
        if self.frame_job:
            self.after_cancel(self.frame_job)
            self.frame_job = None
        self.cap.release()
        self.cap = None
        self.show_idle_state()

    def destroy(self):
        self.stop_camera()
        super().destroy()
