import os

import cv2
import customtkinter as ctk
from PIL import Image

import database
from widgets import (CARD, INPUT_BG, MUTED, PRIMARY, PRIMARY_HOVER, RISK_TONES, SCROLL_STYLE, SECONDARY, TEXT, TONES,
                     create_badge, create_button, create_label, create_page_header, create_separator, fit_image,
                     font, format_duration, format_rate, format_size, set_badge)

PREVIEW_SIZE = (780, 440)


class ResultsPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, **SCROLL_STYLE)
        self.controller = controller

        # --- Video player state ---
        self.cap = None
        self.fps = 30
        self.frame_count = 1
        self.play_job = None
        self.preview_file = None  # temporary copy with the boxes drawn, deleted when no longer shown

        create_page_header(self, "SAFETY AWARENESS", "Analysis results", "Review detections, compliance and risk in one place.")
        self.create_file_bar()

        main_row = ctk.CTkFrame(self, fg_color="transparent")
        main_row.pack(fill="x", padx=30)
        main_row.grid_columnconfigure(0, weight=3)
        main_row.grid_columnconfigure(1, weight=2)
        left = ctk.CTkFrame(main_row, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 24))
        right = ctk.CTkFrame(main_row, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")

        self.create_preview_section(left)
        self.create_legend_section(left)
        self.create_save_banner(left)
        create_label(left, "Summary requires an Administrator or Operator login.", 12).pack(anchor="w", pady=16)
        self.create_summary_section(right)
        self.create_risk_section(right)

    def create_file_bar(self):
        file_bar = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        file_bar.pack(fill="x", padx=30, pady=(0, 24))

        text = ctk.CTkFrame(file_bar, fg_color="transparent")
        text.pack(side="left", padx=24, pady=14)
        self.file_name_lbl = create_label(text, "", 16, "bold", TEXT, height=22)
        self.file_name_lbl.pack(anchor="w")
        self.file_info_lbl = create_label(text, "", 12, height=18)
        self.file_info_lbl.pack(anchor="w")

        create_button(file_bar, "Choose another", lambda: self.controller.show_page("upload"), "secondary",
                      width=180, height=42).pack(side="right", padx=(12, 24))
        create_badge(file_bar, "Analysis complete", "green", width=170).pack(side="right")

    def create_preview_section(self, parent):
        preview_frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        preview_frame.pack(fill="x")

        self.preview_lbl = ctk.CTkLabel(preview_frame, text="", font=font(14), text_color=MUTED, fg_color=INPUT_BG,
                                        corner_radius=12, width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1])
        self.preview_lbl.pack(fill="x")

        self.player_controls = ctk.CTkFrame(preview_frame, fg_color="transparent")
        self.play_btn = ctk.CTkButton(self.player_controls, text="▶", width=40, height=32, font=font(14),
                                      fg_color="transparent", hover_color=SECONDARY, command=self.toggle_play)
        self.play_btn.pack(side="left")
        self.time_lbl = create_label(self.player_controls, "", 12, color=TEXT)
        self.time_lbl.pack(side="left", padx=(8, 20))
        self.seek_slider = ctk.CTkSlider(self.player_controls, from_=0, to=1, command=self.seek, progress_color=PRIMARY,
                                         button_color=PRIMARY, button_hover_color=PRIMARY_HOVER, fg_color=SECONDARY)
        self.seek_slider.pack(side="left", fill="x", expand=True)

    def create_legend_section(self, parent):
        legend_frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        legend_frame.pack(fill="x", pady=16)
        create_badge(legend_frame, "With helmet", "green", width=130).pack(side="left", padx=(20, 12), pady=14)
        create_badge(legend_frame, "No helmet", "red", width=130).pack(side="left", padx=(0, 12))
        create_badge(legend_frame, "Motorcycle", "blue", width=130).pack(side="left")
        create_label(legend_frame, "Annotated preview", 12).pack(side="right", padx=24)

    def create_save_banner(self, parent):
        self.save_banner = ctk.CTkFrame(parent, corner_radius=12)
        self.save_banner.pack(fill="x")
        text = ctk.CTkFrame(self.save_banner, fg_color="transparent")
        text.pack(side="left", padx=24, pady=18)
        self.save_title_lbl = create_label(text, "", 16, "bold")
        self.save_title_lbl.pack(anchor="w")
        self.save_detail_lbl = create_label(text, "", 12)
        self.save_detail_lbl.pack(anchor="w")
        self.view_summary_btn = create_button(self.save_banner, "View in Summary", lambda: self.controller.show_page("summary"),
                                              "secondary", width=200, height=42)

    def create_summary_section(self, parent):
        summary_frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        summary_frame.pack(fill="x")

        create_label(summary_frame, "Result summary", 20, "bold", TEXT).pack(anchor="w", padx=30, pady=(28, 0))
        self.scope_lbl = create_label(summary_frame, "", 12)
        self.scope_lbl.pack(anchor="w", padx=30, pady=(0, 12))

        self.total_lbl = self.create_summary_row(summary_frame, "Total motorcyclists", TEXT, 30)
        create_separator(summary_frame, fill="x", padx=30, pady=10)
        self.compliant_lbl = self.create_summary_row(summary_frame, "Compliant", TONES["green"][0], 24)
        self.non_compliant_lbl = self.create_summary_row(summary_frame, "Non-compliant", TONES["red"][0], 24)
        create_separator(summary_frame, fill="x", padx=30, pady=10)

        create_label(summary_frame, "Compliance rate", 13).pack(anchor="w", padx=30, pady=(8, 0))
        rate_row = ctk.CTkFrame(summary_frame, fg_color="transparent")
        rate_row.pack(fill="x", padx=30)
        self.rate_lbl = create_label(rate_row, "", 44, "bold", TEXT)
        self.rate_lbl.pack(side="left")
        self.risk_badge = create_badge(rate_row, "", "neutral", width=170)
        self.risk_badge.pack(side="right")
        create_label(summary_frame, "Risk is based on your configured rules.", 12).pack(anchor="w", padx=30, pady=(12, 28))

    def create_summary_row(self, parent, caption, color, size):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=30, pady=4)
        create_label(row, caption, 14).pack(side="left")
        value_lbl = create_label(row, "", size, "bold", color)
        value_lbl.pack(side="right")
        return value_lbl

    def create_risk_section(self, parent):
        self.risk_frame = ctk.CTkFrame(parent, corner_radius=12)
        self.risk_frame.pack(fill="x", pady=16)
        self.risk_title_lbl = create_label(self.risk_frame, "", 18, "bold")
        self.risk_title_lbl.pack(anchor="w", padx=30, pady=(24, 4))
        self.risk_detail_lbl = create_label(self.risk_frame, "", 12, color=TEXT, wraplength=440, justify="left")
        self.risk_detail_lbl.pack(anchor="w", padx=30, pady=(0, 24))

    def show_result(self, record, saved):
        counts = database.record_counts(record)
        level = record["risk_level"]
        media = record["media_type"].lower()

        details = [f"{record['extension']} {media}", format_size(record["size"])]
        if record["duration"]:
            details.append(format_duration(record["duration"]))
        self.file_name_lbl.configure(text=record["file_name"])
        self.file_info_lbl.configure(text="  ·  ".join(details))

        self.scope_lbl.configure(text=f"Counts across the full {media}")
        self.total_lbl.configure(text=str(counts["total"]))
        self.compliant_lbl.configure(text=str(counts["compliant"]))
        self.non_compliant_lbl.configure(text=str(counts["non_compliant"]))
        self.rate_lbl.configure(text=format_rate(counts["rate"]))
        set_badge(self.risk_badge, f"{level} risk" if level else "No risk level", RISK_TONES.get(level, "neutral"))

        self.show_risk_message(level, counts)
        self.show_save_status(saved, counts)
        self.load_preview(record)

    def show_risk_message(self, level, counts):
        if counts["total"] == 0 or level is None:
            tone, title = "amber", "No motorcyclist detected."
            detail = "The record has no risk level. Try footage where riders are clearly visible."
        else:
            tone, title = RISK_TONES[level], f"{level} risk"
            detail = (f"{counts['non_compliant']} of {counts['total']} motorcyclists were non-compliant. "
                      f"{database.risk_meaning(level)}.")
        text_color, fg_color = TONES[tone]
        self.risk_frame.configure(fg_color=fg_color)
        self.risk_title_lbl.configure(text=title, text_color=text_color)
        self.risk_detail_lbl.configure(text=detail)

    def show_save_status(self, saved, counts):
        if saved:
            tone, title = "green", "Analysis saved successfully."
            detail = f"{counts['total']} motorcyclists  ·  {counts['compliant']} compliant  ·  {counts['non_compliant']} non-compliant"
            self.view_summary_btn.pack(side="right", padx=24)
        else:
            tone, title = "red", "Result could not be saved. Please check the database connection."
            detail = "The result is shown here but was not stored."
            self.view_summary_btn.pack_forget()
        text_color, fg_color = TONES[tone]
        self.save_banner.configure(fg_color=fg_color)
        self.save_title_lbl.configure(text=title, text_color=text_color)
        self.save_detail_lbl.configure(text=detail)

    def load_preview(self, record):
        self.stop_video()
        self.player_controls.pack_forget()
        self.preview_file = record.get("preview_path")
        path = self.preview_file or record.get("path")
        if not path:
            self.preview_lbl.configure(image="", text="Preview unavailable")
            return

        if record["media_type"] == "Image":
            with Image.open(path) as image:
                self.show_image(image.convert("RGB"))
            return

        self.cap = cv2.VideoCapture(path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
        self.frame_count = max(1, int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        self.player_controls.pack(fill="x", padx=16, pady=10)
        self.seek(0)

    def show_image(self, image):
        self.preview_lbl.configure(image=fit_image(image, *PREVIEW_SIZE), text="")

    def show_next_frame(self):
        ok, frame = self.cap.read()
        if not ok:
            return False
        self.show_image(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        position = self.cap.get(cv2.CAP_PROP_POS_FRAMES)
        self.time_lbl.configure(text=f"{format_duration(position / self.fps)} / {format_duration(self.frame_count / self.fps)}")
        self.seek_slider.set(position / self.frame_count)
        return True

    def seek(self, fraction):
        if self.cap is None:
            return
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, int(fraction * (self.frame_count - 1)))
        self.show_next_frame()

    def toggle_play(self):
        if self.play_job:
            self.pause_video()
            return
        self.play_btn.configure(text="❚❚")
        self.play_next_frame()

    def play_next_frame(self):
        if not self.show_next_frame():
            # End of the video: go back to the start, ready for the next Play.
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.play_job = None
            self.pause_video()
            return
        self.play_job = self.after(int(1000 / self.fps), self.play_next_frame)

    def pause_video(self):
        if self.play_job:
            self.after_cancel(self.play_job)
            self.play_job = None
        self.play_btn.configure(text="▶")

    def stop_video(self):
        self.pause_video()
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self.preview_file:
            try:
                os.remove(self.preview_file)
            except OSError:
                pass  # already gone, or still in use; it's in the temp folder either way
            self.preview_file = None
