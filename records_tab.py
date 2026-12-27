import math
import os
import re
from tkinter import filedialog

import customtkinter as ctk

import database
from report import export_excel
from widgets import (ACCENT, CARD, INPUT_BG, MUTED, RISK_TONES, TEXT, TONES, FilterBar, MessageBanner, Table,
                     ask_confirm, ask_dialog, clear, create_badge, create_button, create_label, create_risk_badge,
                     create_separator, fit_image, font, format_duration, format_rate)

PAGE_SIZE = 8
SNAPSHOTS_SHOWN = 6
COLUMNS = ["File name", "Date", "Media", "Rate", "Risk"]
RISK_ORDER = {"Low": 0, "Medium": 1, "High": 2}


def rate_or_minus_one(record):
    rate = database.record_counts(record)["rate"]
    return -1 if rate is None else rate


SORT_KEYS = [
    lambda record: record["file_name"].lower(),
    lambda record: record["uploaded_at"],
    lambda record: record["media_type"],
    rate_or_minus_one,
    lambda record: RISK_ORDER.get(record["risk_level"], -1),
]


def validate_manual_count(values):
    if not all(re.fullmatch(r"[0-9]{1,3}", value) for value in values):
        return "Actual counts must be whole numbers from 0 to 999."
    motorcyclists, compliant = map(int, values)
    if compliant > motorcyclists:
        return "Actual compliant cannot be more than actual motorcyclists."
    return None


def validate_note(values):
    reason, text = values
    if reason == "Other" and not text:
        return "Describe the reason in the note when you choose Other."  # M37
    if len(text) > database.NOTE_LIMIT:
        return f"Notes are limited to {database.NOTE_LIMIT} characters."  # M38
    return None


def note_caption(reason):
    return "Note *" if reason == "Other" else "Note (optional)"


def ask_note(parent, title, reason, text):
    """Add/Edit note: a reason, plus text (required only for Other) with a live character counter."""
    return ask_dialog(parent, title=title,
                      message="Choose why you are writing this note. Add details if needed.",
                      fields=[("Reason *", reason), (note_caption(reason), text)],
                      option_fields={0: database.NOTE_REASONS}, multiline=True, char_limit=database.NOTE_LIMIT,
                      on_option_change=lambda dialog, choice: dialog.captions[1].configure(text=note_caption(choice)),
                      validate=validate_note)


def validate_file_name(values, old_name, media_id=None):
    file_name = values[0]
    old_extension = os.path.splitext(old_name)[1].lower()
    if not file_name:
        return "File name is required."
    if len(file_name) > 255:
        return "File names are limited to 255 characters."
    if os.path.splitext(file_name)[1].lower() != old_extension:
        return f"Keep the {old_extension} extension."
    if database.file_name_taken(file_name, media_id):
        return "Another record already has this file name. Choose a different name."
    return None


class RecordsTab(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.records = []
        self.page_records = []
        self.selected = None
        self.page = 0
        self.sort_column = 1
        self.sort_descending = True
        self.show_all_snapshots = False

        self.filters = FilterBar(self, with_keyword=True)
        self.filters.pack(fill="x")
        create_button(self.filters.button_area, "Search", self.search, width=130).pack(side="left", padx=(0, 12))
        create_button(self.filters.button_area, "Reset", self.reset_filters, "secondary", width=110).pack(side="left")
        self.message = MessageBanner(self, after=self.filters, fill="x", pady=(12, 0))

        columns = ctk.CTkFrame(self, fg_color="transparent")
        columns.pack(fill="x", pady=16)
        columns.grid_columnconfigure(0, weight=3)
        columns.grid_columnconfigure(1, weight=2)
        left = ctk.CTkFrame(columns, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        right = ctk.CTkFrame(columns, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")

        self.create_records_section(left)
        create_label(left, "Select a row to inspect its events and snapshots.", 12).pack(anchor="w", pady=12)
        self.manual_card = ctk.CTkFrame(left, fg_color=CARD, corner_radius=12)
        self.notes_card = ctk.CTkFrame(left, fg_color=CARD, corner_radius=12)
        self.details_card = ctk.CTkFrame(right, fg_color=CARD, corner_radius=12)
        self.details_card.pack(fill="x")
        self.create_actions_section(right)

    def create_records_section(self, parent):
        records_card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        records_card.pack(fill="x")
        create_label(records_card, "Saved analyses", 20, "bold", TEXT).pack(anchor="w", padx=24, pady=(24, 0))
        self.count_lbl = create_label(records_card, "", 12)
        self.count_lbl.pack(anchor="w", padx=24)

        self.table = Table(records_card, COLUMNS, weights=[3, 2, 1, 1, 2], on_select=self.select_row,
                           on_sort=self.sort_by, badge_column=4, row_height=52)
        self.table.pack(fill="x", padx=16, pady=16)

        self.empty_state = ctk.CTkFrame(records_card, fg_color="transparent")
        create_label(self.empty_state, "No record found.", 15, "bold", TEXT).pack(anchor="w")
        create_label(self.empty_state, "Try another keyword or adjust your filters.", 12).pack(anchor="w")
        create_button(self.empty_state, "Reset filters", self.reset_filters, "secondary", width=140).pack(anchor="w", pady=(10, 0))

        pager = ctk.CTkFrame(records_card, fg_color="transparent")
        pager.pack(fill="x", padx=24, pady=(0, 24))
        self.showing_lbl = create_label(pager, "", 12)
        self.showing_lbl.pack(side="left")
        self.next_btn = create_button(pager, "›", lambda: self.change_page(1), "secondary", width=40)
        self.next_btn.pack(side="right")
        self.page_lbl = create_label(pager, "", 12, color=TEXT)
        self.page_lbl.pack(side="right", padx=12)
        self.prev_btn = create_button(pager, "‹", lambda: self.change_page(-1), "secondary", width=40)
        self.prev_btn.pack(side="right")

    def create_actions_section(self, parent):
        self.actions_card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        self.actions_card.grid_columnconfigure((0, 1, 2), weight=1, uniform="action")
        create_button(self.actions_card, "Edit", self.edit_record, "secondary", height=44).grid(row=0, column=0, sticky="ew", padx=(20, 8), pady=20)
        create_button(self.actions_card, "Delete", self.delete_record, "danger", height=44).grid(row=0, column=1, sticky="ew", padx=8, pady=20)
        create_button(self.actions_card, "Export", self.export_record, "secondary", height=44).grid(row=0, column=2, sticky="ew", padx=(8, 20), pady=20)

    # --- Searching, sorting and paging ---

    def refresh(self):
        self.search()

    def search(self):
        filters, error = self.filters.get_filters()
        if error:
            self.message.show(error)
            return
        self.message.hide()
        self.records = database.find_records(**filters)
        self.page = 0
        self.show_records()

    def reset_filters(self):
        self.filters.reset()
        self.search()

    def sort_by(self, column):
        if column == self.sort_column:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column, self.sort_descending = column, False
        self.show_records()

    def change_page(self, step):
        self.page += step
        self.show_records()

    def show_records(self):
        self.records.sort(key=SORT_KEYS[self.sort_column], reverse=self.sort_descending)
        if not any(record is self.selected for record in self.records):
            self.select_record(self.records[0] if self.records else None)

        page_count = max(1, math.ceil(len(self.records) / PAGE_SIZE))
        self.page = max(0, min(self.page, page_count - 1))
        start = self.page * PAGE_SIZE
        self.page_records = self.records[start:start + PAGE_SIZE]

        rows = [[record["file_name"], record["uploaded_at"].strftime("%d %b %Y"), record["media_type"],
                 format_rate(database.record_counts(record)["rate"]),
                 (record["risk_level"] or "—", RISK_TONES.get(record["risk_level"]))]
                for record in self.page_records]
        selected_index = next((i for i, record in enumerate(self.page_records) if record is self.selected), None)
        self.table.set_rows(rows, selected_index)

        for column, label in enumerate(self.table.header_labels):
            arrow = ("↓" if self.sort_descending else "↑") if column == self.sort_column else "↕"
            label.configure(text=f"{COLUMNS[column]} {arrow}")

        total = len(self.records)
        self.count_lbl.configure(text=f"{total} record{'' if total == 1 else 's'} found")
        self.showing_lbl.configure(text=f"Showing {start + 1}–{start + len(self.page_records)} of {total}" if total else "Showing 0 of 0")
        self.page_lbl.configure(text=f"{self.page + 1} / {page_count}")
        self.prev_btn.configure(state="normal" if self.page > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.page < page_count - 1 else "disabled")
        if total:
            self.empty_state.pack_forget()
        else:
            self.empty_state.pack(fill="x", padx=24, pady=(0, 16), after=self.table)
        self.show_selected()

    def select_row(self, index):
        self.select_record(self.page_records[index])
        self.table.select(index)
        self.show_selected()

    def select_record(self, record):
        self.selected = record
        self.show_all_snapshots = False

    # --- Selected record panels ---

    def show_selected(self):
        for card in (self.details_card, self.manual_card, self.notes_card):
            clear(card)
        if self.selected is None:
            for card in (self.manual_card, self.notes_card, self.actions_card):
                card.pack_forget()
            create_label(self.details_card, "No data to display.\nUpload and analyze a file to create your first record.", 13).pack(padx=24, pady=40)
            return

        self.manual_card.pack(fill="x")
        self.notes_card.pack(fill="x", pady=(16, 0))
        self.actions_card.pack(fill="x", pady=16)
        self.render_details()
        self.render_manual_count()
        self.render_notes()

    def render_details(self):
        record = self.selected
        counts = database.record_counts(record)
        card = self.details_card

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(24, 0))
        create_label(top, "Record details", 20, "bold", TEXT).pack(side="left")
        create_risk_badge(top, record["risk_level"], " risk", width=150).pack(side="right")

        create_label(card, record["file_name"], 22, "bold", TEXT).pack(anchor="w", padx=24, pady=(12, 0))
        meta = [record["uploaded_at"].strftime("%d %b %Y, %H:%M"), record["media_type"]]
        if record["duration"]:
            meta.append(format_duration(record["duration"]))
        create_label(card, "  ·  ".join(meta), 12).pack(anchor="w", padx=24)
        create_separator(card, fill="x", padx=24, pady=20)

        stats = ctk.CTkFrame(card, fg_color="transparent")
        stats.pack(fill="x", padx=24)
        stats.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="stat")
        stat_values = [
            (str(counts["total"]), "Motorcyclists", TEXT),
            (str(counts["compliant"]), "Compliant", TONES["green"][0]),
            (str(counts["non_compliant"]), "Non-compliant", TONES["red"][0]),
            (format_rate(counts["rate"]), "Rate", TEXT),
        ]
        for column, (value, caption, color) in enumerate(stat_values):
            cell = ctk.CTkFrame(stats, fg_color="transparent")
            cell.grid(row=0, column=column, sticky="w")
            create_label(cell, value, 24, "bold", color).pack(anchor="w")
            create_label(cell, caption, 11).pack(anchor="w")

        create_label(card, "Detection events", 15, "bold", TEXT).pack(anchor="w", padx=24, pady=(24, 6))
        events_table = Table(card, ["Event", "Time", "Motorcyclists", "Helmet", "No helmet", "Rate", "Risk"],
                             weights=[1, 2, 1, 1, 1, 1, 1], row_height=30)
        events_table.pack(fill="x", padx=16)
        events_table.set_rows([self.event_row(event) for event in database.event_rows(record)])

        create_label(card, "Detected motorcyclists", 15, "bold", TEXT).pack(anchor="w", padx=24, pady=(24, 0))
        create_label(card, "Check each detection. Change its status or remove it if the system got it wrong.", 12
                     ).pack(anchor="w", padx=24, pady=(2, 8))
        self.render_snapshots(card, record)

    def event_row(self, event):
        time_range = f"{format_duration(event['start'])}–{format_duration(event['end'])}" if self.selected["duration"] else "—"
        name = f"E{event['no']:02d}"
        if event["total"] == 0:
            return [name, time_range, 0, ("None", None), "", "", ""]
        return [name, time_range, event["total"], event["helmet"], event["no_helmet"], f"{event['rate']:.0f}%",
                (event["risk"], RISK_TONES[event["risk"]])]

    def render_snapshots(self, card, record):
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=18, pady=(0, 20))
        grid.grid_columnconfigure((0, 1), weight=1, uniform="snapshot")
        if not record["detections"]:
            create_label(grid, "No motorcyclists detected in this record.", 12).grid(row=0, column=0, sticky="w", padx=6)
            return

        # Riders without a helmet first, since those are the ones worth checking.
        detections = sorted(record["detections"], key=lambda d: d["status"] == database.HELMET)
        shown = detections if self.show_all_snapshots else detections[:SNAPSHOTS_SHOWN]
        events = {event["no"]: event for event in record["events"]}
        for index, detection in enumerate(shown):
            self.create_snapshot_tile(grid, index, detection, events[detection["event_no"]])

        if len(detections) > SNAPSHOTS_SHOWN:
            text = "Show fewer" if self.show_all_snapshots else f"Show all {len(detections)} snapshots"
            create_button(card, text, self.toggle_snapshots, "secondary", height=32).pack(padx=24, pady=(0, 20), anchor="w")

    def create_snapshot_tile(self, parent, index, detection, event):
        tile = ctk.CTkFrame(parent, fg_color=INPUT_BG, corner_radius=10)
        tile.grid(row=index // 2, column=index % 2, sticky="nsew", padx=6, pady=6)

        if detection["snapshot"] is None:
            ctk.CTkLabel(tile, text="Snapshot unavailable", height=110, font=font(11), text_color=MUTED).pack(fill="x", padx=10, pady=(10, 0))
        else:
            ctk.CTkLabel(tile, text="", image=fit_image(detection["snapshot"], 220, 110), height=110).pack(fill="x", padx=10, pady=(10, 0))

        status = "With helmet" if detection["status"] == database.HELMET else "No helmet"
        time_range = f"{format_duration(event['start'])}–{format_duration(event['end'])}  ·  " if self.selected["duration"] else ""
        caption = ctk.CTkFrame(tile, fg_color="transparent")
        caption.pack(fill="x", padx=10, pady=(8, 0))
        create_label(caption, f"{time_range}{status}", 11).pack(side="left")
        if detection["corrected"]:
            create_badge(caption, "Corrected", "green", width=80).pack(side="right")

        buttons = ctk.CTkFrame(tile, fg_color="transparent")
        buttons.pack(fill="x", padx=10, pady=10)
        buttons.grid_columnconfigure((0, 1), weight=1)
        create_button(buttons, "Change status", lambda: self.change_status(detection), "secondary", height=32).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        create_button(buttons, "Remove", lambda: self.remove_detection(detection), "danger", height=32).grid(row=0, column=1, sticky="ew", padx=(4, 0))

    def render_manual_count(self):
        card = self.manual_card
        result = database.manual_count_result(self.selected)

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(20, 8))
        create_label(top, "Manual count", 18, "bold", TEXT).pack(side="left")
        if result is None:
            create_button(top, "Check count", self.edit_manual_count, width=150).pack(side="right")
            create_label(card, "No manual count check yet.", 12).pack(anchor="w", padx=24, pady=(0, 24))
            return

        counts = database.record_counts(self.selected)
        manual = self.selected["manual_count"]
        if (manual["motorcyclists"], manual["compliant"]) != (counts["total"], counts["compliant"]):
                       # The system and the actual count disagree: remind the user to review, and to explain it in Notes.
            banner = ctk.CTkFrame(card, fg_color=TONES["amber"][1], corner_radius=8)
            banner.pack(fill="x", padx=24, pady=(0, 12))
            create_label(banner, "AI detection is not always accurate. Please review the detected motorcyclists and correct them manually if needed. You can explain the difference in a note below.",
                         12, color=TONES["amber"][0], wraplength=550, justify="left", anchor="w"
                         ).pack(side="left", fill="x", expand=True, padx=16, pady=10)
        table = Table(card, ["Source", "Motorcyclists", "Compliant", "Compliance rate"])
        table.pack(fill="x", padx=16)
        table.set_rows([
            ["System", counts["total"], counts["compliant"], format_rate(counts["rate"])],
            ["Actual", manual["motorcyclists"], manual["compliant"], format_rate(result["actual_rate"])],
        ])

        bottom = ctk.CTkFrame(card, fg_color="transparent")
        bottom.pack(fill="x", padx=24, pady=(16, 24))
        text = ctk.CTkFrame(bottom, fg_color="transparent")
        text.pack(side="left")
        create_label(text, f"Count accuracy   {result['accuracy']:.2f}%", 15, color=ACCENT).pack(anchor="w")
        difference = result["rate_difference"]
        difference_text = "—" if difference is None else f"{difference:+.2f} points"
        create_label(text, f"Rate difference   {difference_text}", 12).pack(anchor="w")
        create_button(bottom, "Delete", self.delete_manual_count, "danger", width=110).pack(side="right")
        create_button(bottom, "Edit", self.edit_manual_count, "secondary", width=110).pack(side="right", padx=12)

    def render_notes(self):
        card = self.notes_card
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(20, 12))
        create_label(top, "Notes", 18, "bold", TEXT).pack(side="left")
        create_button(top, "Add note", self.add_note, width=130).pack(side="right")

        if not self.selected["notes"]:
            create_label(card, "No notes yet.", 12).pack(anchor="w", padx=24, pady=(0, 24))
            return

        for note in self.selected["notes"]:
            note_box = ctk.CTkFrame(card, fg_color=INPUT_BG, corner_radius=10)
            note_box.pack(fill="x", padx=24, pady=(0, 16))
            tone = "neutral" if note["reason"] == "Other" else "amber"
            badge = create_badge(note_box, note["reason"], tone, width=0)
            badge.configure(padx=10)
            badge.pack(anchor="w", padx=20, pady=(16, 0))
            if note["text"]:
                create_label(note_box, note["text"], 13, color=TEXT, wraplength=560, justify="left").pack(anchor="w", padx=20, pady=(8, 0))
            ctk.CTkFrame(note_box, height=4, fg_color="transparent").pack()
            create_label(note_box, f"{note['author']}  ·  {note['date']:%d %b %Y}", 11).pack(anchor="w", padx=20)
            buttons = ctk.CTkFrame(note_box, fg_color="transparent")
            buttons.pack(fill="x", padx=20, pady=(8, 16))
            create_button(buttons, "Delete", lambda n=note: self.delete_note(n), "danger", width=100).pack(side="right")
            create_button(buttons, "Edit", lambda n=note: self.edit_note(n), "secondary", width=100).pack(side="right", padx=12)

    # --- Actions ---

    def toggle_snapshots(self):
        self.show_all_snapshots = not self.show_all_snapshots
        self.show_selected()

    def change_status(self, detection):
        database.toggle_detection_status(self.selected, detection)
        self.message.show("Detection updated. Counts and risk level recalculated.", "green")
        self.show_records()

    def remove_detection(self, detection):
        if not ask_confirm(self, "Remove detection", "Remove this detection? Counts and risk level will be recalculated.", "Remove"):
            return
        database.remove_detection(self.selected, detection)
        self.message.show("Detection removed. Counts and risk level recalculated.", "green")
        self.show_records()

    def edit_manual_count(self):
        manual = self.selected["manual_count"] or {"motorcyclists": "", "compliant": ""}
        values = ask_dialog(self, title="Check count", message="Enter whole numbers from 0 to 999.",
                            fields=[("Actual motorcyclists *", str(manual["motorcyclists"])),
                                    ("Actual compliant *", str(manual["compliant"]))],
                            validate=validate_manual_count)
        if values is None:
            return
        database.save_manual_count(self.selected, int(values[0]), int(values[1]))
        self.show_selected()

    def delete_manual_count(self):
        if not ask_confirm(self, "Delete manual count", "Delete this manual count check?"):
            return
        database.delete_manual_count(self.selected)
        self.show_selected()

    def add_note(self):
        values = ask_note(self, "Add note", database.NOTE_REASONS[0], "")
        if values is None:
            return
        database.add_note(self.selected, values[0], values[1], self.controller.current_user)
        self.show_selected()

    def edit_note(self, note):
        values = ask_note(self, "Edit note", note["reason"], note["text"])
        if values is None:
            return
        database.update_note(self.selected, note, values[0], values[1])
        self.show_selected()

    def delete_note(self, note):
        if not ask_confirm(self, "Delete note", "Delete this note?"):
            return
        database.delete_note(self.selected, note)
        self.show_selected()

    def edit_record(self):
        record = self.selected
        values = ask_dialog(self, title="Rename file", message="Required · Up to 255 characters · Keep the file extension",
                            fields=[("File name *", record["file_name"])],
                            validate=lambda values: validate_file_name(values, record["file_name"], record["id"]))
        if values is None:
            return
        database.update_record(record, values[0])
        self.message.show("Record updated.", "green")
        self.show_records()

    def delete_record(self):
        record = self.selected
        if not ask_confirm(self, "Delete record", f"Delete this record and its file? This cannot be undone.\n\n{record['file_name']}", "Delete record"):
            return
        database.delete_record(record)
        self.records = [saved for saved in self.records if saved is not record]
        self.message.show("Record deleted.", "green")
        self.show_records()

    def export_record(self):
        record = self.selected
        default_name = f"{os.path.splitext(record['file_name'])[0]}_report.xlsx"
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=default_name,
                                            filetypes=[("Excel workbook", "*.xlsx")])
        if not path:
            return
        try:
            export_excel([record], path)
        except OSError:
            self.message.show("Report could not be exported. Close the file if it is open in Excel, then try again.")
            return
        self.message.show("Report exported successfully.", "green")
