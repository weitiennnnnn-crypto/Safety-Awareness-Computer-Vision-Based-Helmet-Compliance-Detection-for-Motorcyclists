import threading
from tkinter import filedialog

import customtkinter as ctk

import database
from analyzer import analyze_file, validate_file
from widgets import (ACCENT, CARD, INPUT_BG, PRIMARY, SCROLL_STYLE, TEXT, TONES, MessageBanner, create_badge,
                     create_button, create_label, create_page_header, create_separator, format_duration, format_size)

FILE_TYPES = [("Images and videos", "*.jpg *.jpeg *.png *.mp4"), ("All files", "*.*")]
TIPS = [
    ("01", "Check the file size", "Images up to 10 MB.\nVideos up to 50 MB."),
    ("02", "Keep videos short", "Maximum video length: 120 seconds."),
    ("03", "Use a clear view", "Riders and helmets should be visible.\nAvoid very dark or blurry footage."),
]


class UploadPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, **SCROLL_STYLE)
        self.controller = controller
        self.selected_file = None

        # The analysis runs in the background and fills these in. check_analysis() reads them.
        self.is_analyzing = False
        self.progress = (0, 0)
        self.analysis_result = None
        self.analysis_error = None

        create_page_header(self, "SAFETY AWARENESS", "Upload image / video", "Analyze a saved image or video for helmet compliance.")

        main_row = ctk.CTkFrame(self, fg_color="transparent")
        main_row.pack(fill="x", padx=30)
        main_row.grid_columnconfigure(0, weight=2)
        main_row.grid_columnconfigure(1, weight=1)
        self.create_upload_section(main_row)
        self.create_tips_section(main_row)

        create_label(self, "Analysed files are saved in the local database.", 12).pack(anchor="w", padx=30, pady=20)
        self.reset()

    def create_upload_section(self, parent):
        select_media_frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        select_media_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 24))

        create_label(select_media_frame, "01  /  SELECT MEDIA", 11, "bold", ACCENT).pack(anchor="w", padx=30, pady=(28, 0))
        create_label(select_media_frame, "Start with an image or video", 22, "bold", TEXT).pack(anchor="w", padx=30)
        create_label(select_media_frame, "Choose a clear view of motorcyclists and their helmets.", 12).pack(anchor="w", padx=30)

        # Frames can't have a dashed border, so the drop zone is a canvas that redraws its dashed outline when resized.
        self.drop_zone = ctk.CTkCanvas(select_media_frame, height=300, bg=INPUT_BG, highlightthickness=0)
        self.drop_zone.pack(fill="x", padx=30, pady=24)
        self.drop_zone.bind("<Configure>", self.draw_drop_zone_border)

        zone_content = ctk.CTkFrame(self.drop_zone, fg_color=INPUT_BG)
        zone_content.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(zone_content, text="↑", font=("Inter", 26, "bold"), text_color=ACCENT, fg_color="#1c3050",
                     width=64, height=64, corner_radius=14).pack()
        self.zone_title_lbl = create_label(zone_content, "", 18, "bold", TEXT)
        self.zone_title_lbl.pack(pady=(16, 0))
        self.zone_detail_lbl = create_label(zone_content, "", 12)
        self.zone_detail_lbl.pack()
        self.choose_btn = create_button(zone_content, "", self.choose_file, width=200, height=42)
        self.choose_btn.pack(pady=(16, 0))

        self.message = MessageBanner(select_media_frame, after=self.drop_zone, fill="x", padx=30, pady=(0, 20))

        create_label(select_media_frame, "SUPPORTED FORMATS", 10, "bold").pack(anchor="w", padx=30)
        formats = ctk.CTkFrame(select_media_frame, fg_color="transparent")
        formats.pack(anchor="w", padx=30, pady=(8, 0))
        create_badge(formats, "JPG  /  JPEG  /  PNG", "neutral", width=200).pack(side="left", padx=(0, 12))
        create_badge(formats, "MP4", "neutral", width=80).pack(side="left")

        create_separator(select_media_frame, fill="x", padx=30, pady=24)

        bottom = ctk.CTkFrame(select_media_frame, fg_color="transparent")
        bottom.pack(fill="x", padx=30, pady=(0, 24))
        self.status_lbl = create_label(bottom, "", 12)
        self.status_lbl.pack(side="left")
        self.analyze_btn = create_button(bottom, "Analyze", self.start_analysis, width=200, height=42, text_color_disabled="#5b6b82")
        self.analyze_btn.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(select_media_frame, height=6, progress_color=PRIMARY, fg_color=INPUT_BG)

    def create_tips_section(self, parent):
        tips_frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        tips_frame.grid(row=0, column=1, sticky="nsew")

        create_label(tips_frame, "Before you upload", 20, "bold", TEXT).pack(anchor="w", padx=30, pady=(28, 12))
        for number, title, detail in TIPS:
            tip = ctk.CTkFrame(tips_frame, fg_color="transparent")
            tip.pack(fill="x", padx=30, pady=14)
            create_badge(tip, number, "neutral", width=40).pack(side="left", anchor="n", padx=(0, 16))
            text = ctk.CTkFrame(tip, fg_color="transparent")
            text.pack(side="left")
            create_label(text, title, 14, "bold", TEXT).pack(anchor="w")
            create_label(text, detail, 12, justify="left").pack(anchor="w")

        create_separator(tips_frame, fill="x", padx=30, pady=20)
        create_label(tips_frame, "✓  Saved automatically", 14, "bold", TONES["green"][0]).pack(anchor="w", padx=30)
        create_label(tips_frame, "Completed analyses are saved to the database. Sign in to Summary to review "
                                 "records or export your results.", 12, wraplength=340, justify="left").pack(anchor="w", padx=30, pady=(6, 28))

    def draw_drop_zone_border(self, event):
        self.drop_zone.delete("border")
        self.drop_zone.create_rectangle(1, 1, event.width - 2, event.height - 2, outline="#3b567b", dash=(8, 4), tags="border")

    def reset(self):
        self.selected_file = None
        self.zone_title_lbl.configure(text="Choose a file to analyze")
        self.zone_detail_lbl.configure(text="Browse your device for an image or short video.")
        self.choose_btn.configure(text="Choose File", state="normal")
        self.analyze_btn.configure(state="disabled")
        self.status_lbl.configure(text="Select a file to enable analysis.")
        self.progress_bar.pack_forget()
        self.message.hide()

    def choose_file(self):
        path = filedialog.askopenfilename(title="Choose an image or video", filetypes=FILE_TYPES)
        if not path:
            return

        file_info, error = validate_file(path)
        if error is None and database.file_already_saved(file_info["file_hash"]):
            error = "This file has already been uploaded. To analyze it again, delete the old record in the Summary tab first."
        if error:
            self.reset()
            self.message.show(error)
            return

        self.selected_file = file_info
        details = [f"{file_info['extension']} {file_info['media_type'].lower()}", format_size(file_info["size"])]
        if file_info["duration"]:
            details.append(format_duration(file_info["duration"]))

        self.message.hide()
        self.zone_title_lbl.configure(text=file_info["file_name"])
        self.zone_detail_lbl.configure(text="  ·  ".join(details))
        self.choose_btn.configure(text="Choose another file")
        self.analyze_btn.configure(state="normal")
        self.status_lbl.configure(text="Ready to analyze.")

    def start_analysis(self):
        if self.selected_file is None or self.is_analyzing:
            return

        self.is_analyzing = True
        self.progress = (0, 0)
        self.analysis_result = None
        self.analysis_error = None
        self.choose_btn.configure(state="disabled")
        self.analyze_btn.configure(state="disabled")
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=30, pady=(0, 24))

        threading.Thread(target=self.run_analysis, args=(self.selected_file,), daemon=True).start()
        self.check_analysis()

    def run_analysis(self, file_info):
        # Runs in the background. Only the main thread may touch widgets, so this just stores the result.
        try:
            self.analysis_result = analyze_file(file_info, self.set_progress)
        except Exception as error:
            self.analysis_error = str(error) or "Unknown error."
        finally:
            self.is_analyzing = False

    def set_progress(self, done, total):
        self.progress = (done, total)

    def check_analysis(self):
        if self.is_analyzing:
            done, total = self.progress
            fraction = min(done / total, 1) if total else 0
            self.progress_bar.set(fraction)
            self.status_lbl.configure(text=f"Analyzing...  {fraction:.0%}   Please keep this window open.")
            self.after(100, self.check_analysis)
            return

        self.progress_bar.pack_forget()
        if self.analysis_error:
            self.choose_btn.configure(state="normal")
            self.analyze_btn.configure(state="normal")
            self.status_lbl.configure(text="Ready to analyze.")
            self.message.show(f"Analysis failed: {self.analysis_error}")
            return

        record = self.analysis_result
        try:
            database.add_record(record)
            saved = True
        except Exception:
            saved = False
        self.reset()
        self.controller.show_results(record, saved)
