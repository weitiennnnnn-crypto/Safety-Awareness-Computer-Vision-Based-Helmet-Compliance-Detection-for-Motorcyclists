import os
from tkinter import filedialog

import customtkinter as ctk

import database
from report import export_excel
from widgets import (ACCENT, BORDER, CARD, MUTED, RISK_TONES, TEXT, TONES, FilterBar, MessageBanner, Table,
                     create_badge, create_button, create_label, font, format_rate)

MAX_BARS = 12
STAT_CARDS = [
    ("uploads", "Total uploads", TEXT),
    ("motorcyclists", "Total motorcyclists", TEXT),
    ("rate", "Overall compliance", TONES["green"][0]),
    ("high_risk", "High-risk uploads", TONES["red"][0]),
    ("accuracy", "Count accuracy", ACCENT),
]


class DashboardTab(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.records = []

        self.filters = FilterBar(self)
        self.filters.pack(fill="x")
        create_button(self.filters.button_area, "Generate", self.refresh, width=150).pack(side="left")
        create_button(self.filters, "Export Excel", self.export, "secondary", width=150).pack(side="right", anchor="s", padx=20, pady=(0, 18))
        self.message = MessageBanner(self, after=self.filters, fill="x", pady=(12, 0))

        self.create_stat_cards()
        self.create_charts()
        self.create_report_table()

    def create_stat_cards(self):
        stats_row = ctk.CTkFrame(self, fg_color="transparent")
        stats_row.pack(fill="x", pady=16)
        stats_row.grid_columnconfigure(tuple(range(len(STAT_CARDS))), weight=1, uniform="stat")

        self.stat_labels = {}
        for column, (key, caption, color) in enumerate(STAT_CARDS):
            card = ctk.CTkFrame(stats_row, fg_color=CARD, corner_radius=12)
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 16, 0))
            create_label(card, caption, 13).pack(anchor="w", padx=24, pady=(20, 0))
            value_lbl = create_label(card, "", 34, "bold", color)
            value_lbl.pack(anchor="w", padx=24)
            detail_lbl = create_label(card, "", 12)
            detail_lbl.pack(anchor="w", padx=24, pady=(0, 20))
            self.stat_labels[key] = (value_lbl, detail_lbl)

    def create_charts(self):
        charts_row = ctk.CTkFrame(self, fg_color="transparent")
        charts_row.pack(fill="x")
        charts_row.grid_columnconfigure(0, weight=2)
        charts_row.grid_columnconfigure(1, weight=3)

        donut_card = ctk.CTkFrame(charts_row, fg_color=CARD, corner_radius=12)
        donut_card.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        create_label(donut_card, "Helmet compliance", 18, "bold", TEXT).pack(anchor="w", padx=30, pady=(24, 0))
        create_label(donut_card, "Motorcyclists, not uploads", 12).pack(anchor="w", padx=30)

        donut_body = ctk.CTkFrame(donut_card, fg_color="transparent")
        donut_body.pack(fill="x", padx=30, pady=24)
        self.donut = ctk.CTkCanvas(donut_body, width=200, height=200, bg=CARD, highlightthickness=0)
        self.donut.pack(side="left")
        legend = ctk.CTkFrame(donut_body, fg_color="transparent")
        legend.pack(side="left", padx=(30, 0))
        self.compliant_count_lbl = self.create_donut_legend_row(legend, "Compliant", "green")
        self.non_compliant_count_lbl = self.create_donut_legend_row(legend, "Non-compliant", "red")
        self.detected_lbl = create_label(legend, "", 12)
        self.detected_lbl.pack(anchor="w", pady=(16, 0))

        bar_card = ctk.CTkFrame(charts_row, fg_color=CARD, corner_radius=12)
        bar_card.grid(row=0, column=1, sticky="nsew")
        create_label(bar_card, "Compliance per upload", 18, "bold", TEXT).pack(anchor="w", padx=30, pady=(24, 0))
        create_label(bar_card, f"Compliance rate (%)  ·  latest {MAX_BARS} uploads", 12).pack(anchor="w", padx=30)
        self.bar_chart = ctk.CTkCanvas(bar_card, height=260, bg=CARD, highlightthickness=0)
        self.bar_chart.pack(fill="x", padx=20, pady=(12, 0))
        self.bar_chart.bind("<Configure>", lambda event: self.draw_bar_chart())

        bar_legend = ctk.CTkFrame(bar_card, fg_color="transparent")
        bar_legend.pack(pady=(4, 20))
        for rule in database.RISK_RULES:
            create_label(bar_legend, f"●  {rule['level']}", 12, color=TONES[RISK_TONES[rule["level"]]][0]).pack(side="left", padx=20)

    def create_donut_legend_row(self, parent, caption, tone):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=6)
        create_badge(row, caption, tone, width=140).pack(side="left")
        count_lbl = create_label(row, "", 20, "bold", TEXT)
        count_lbl.pack(side="left", padx=(30, 0))
        return count_lbl

    def create_report_table(self):
        table_card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        table_card.pack(fill="x", pady=(16, 0))
        top = ctk.CTkFrame(table_card, fg_color="transparent")
        top.pack(fill="x", padx=30, pady=(24, 8))
        create_label(top, "Report table", 18, "bold", TEXT).pack(side="left")
        self.table_info_lbl = create_label(top, "", 12)
        self.table_info_lbl.pack(side="right")

        self.report_table = Table(table_card, ["File name", "Date", "Media", "Motorcyclists", "Compliant",
                                               "Non-compliant", "Rate", "Risk"], weights=[3, 2, 1, 2, 2, 2, 2, 1])
        self.report_table.pack(fill="x", padx=24, pady=(0, 24))
        self.empty_lbl = create_label(table_card, "No data to display.\nUpload and analyze a file to create your first record.", 13)

    def refresh(self):
        filters, error = self.filters.get_filters()
        if error:
            self.message.show(error)
            return
        self.message.hide()
        self.records = database.find_records(**filters)
        summary = database.summarize(self.records)

        self.update_stats(summary)
        self.draw_donut(summary["rate"])
        self.compliant_count_lbl.configure(text=str(summary["compliant"]))
        self.non_compliant_count_lbl.configure(text=str(summary["non_compliant"]))
        self.detected_lbl.configure(text=f"{summary['motorcyclists']} motorcyclists detected")
        self.draw_bar_chart()
        self.update_table()

    def update_stats(self, summary):
        uploads = summary["uploads"]
        checked = summary["checked"]
        values = {
            "uploads": (str(uploads), f"{summary['videos']} videos · {summary['images']} images"),
            "motorcyclists": (str(summary["motorcyclists"]), "Across saved analyses"),
            "rate": (format_rate(summary["rate"]), f"{summary['compliant']} compliant · {summary['non_compliant']} non-compliant"),
            "high_risk": (str(summary["high_risk"]), f"{summary['high_risk'] / uploads:.0%} of uploads" if uploads else "No uploads"),
            "accuracy": (format_rate(summary["accuracy"]), f"{checked} checked upload{'' if checked == 1 else 's'}"),
        }
        for key, (value, detail) in values.items():
            value_lbl, detail_lbl = self.stat_labels[key]
            value_lbl.configure(text=value)
            detail_lbl.configure(text=detail)

    def draw_donut(self, rate):
        canvas = self.donut
        canvas.delete("all")
        ring = (20, 20, 180, 180)
        if rate is None:
            canvas.create_oval(*ring, outline=BORDER, width=22)
            canvas.create_text(100, 100, text="No data", fill=MUTED, font=font(14, "bold"))
            return

        canvas.create_oval(*ring, outline=TONES["red"][0], width=22)
        # Tkinter draws nothing for a full 360° arc, so 100% is drawn as a circle instead.
        if rate >= 100:
            canvas.create_oval(*ring, outline=TONES["green"][0], width=22)
        elif rate > 0:
            canvas.create_arc(*ring, start=90, extent=-rate * 3.6, style="arc", outline=TONES["green"][0], width=22)
        canvas.create_text(100, 100, text=f"{rate:.0f}%", fill=TEXT, font=font(26, "bold"))

    def draw_bar_chart(self):
        canvas = self.bar_chart
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        items = list(reversed(self.records[:MAX_BARS]))
        if not items:
            canvas.create_text(width / 2, height / 2, text="No data to display.", fill=MUTED, font=font(13))
            return

        left, right, top, bottom = 40, width - 10, 24, height - 50
        def y_for(rate):
            return bottom - rate / 100 * (bottom - top)

        for value in (0, 50, 100):
            canvas.create_line(left, y_for(value), right, y_for(value), fill=BORDER)
            canvas.create_text(left - 8, y_for(value), text=str(value), fill=MUTED, font=font(9), anchor="e")

        for rule in database.RISK_RULES:
            if rule["min"] == 0:
                continue
            color = TONES[RISK_TONES[rule["level"]]][0]
            y = y_for(rule["min"])
            canvas.create_line(left, y, right, y, fill=color, dash=(6, 4))
            canvas.create_text(right, y - 8, text=f"{rule['min']:.0f}%", fill=color, font=font(9), anchor="e")

        slot = (right - left) / len(items)
        bar_width = min(80, slot * 0.6)
        for index, record in enumerate(items):
            center = left + slot * (index + 0.5)
            name = os.path.splitext(record["file_name"])[0][:14]
            canvas.create_text(center, bottom + 14, text=name, fill=MUTED, font=font(9))
            rate = database.record_counts(record)["rate"]
            if rate is None:
                canvas.create_text(center, bottom - 10, text="—", fill=MUTED, font=font(10))
                continue
            color = TONES[RISK_TONES[record["risk_level"]]][0]
            canvas.create_rectangle(center - bar_width / 2, y_for(rate), center + bar_width / 2, bottom, fill=color, outline="")
            canvas.create_text(center, y_for(rate) - 10, text=f"{rate:.0f}%", fill=TEXT, font=font(10))

        canvas.create_text((left + right) / 2, height - 10, text="Uploaded file", fill=MUTED, font=font(10))

    def update_table(self):
        rows = []
        for record in self.records:
            counts = database.record_counts(record)
            level = record["risk_level"]
            rows.append([record["file_name"], record["uploaded_at"].strftime("%d %b %Y"), record["media_type"],
                         counts["total"], counts["compliant"], counts["non_compliant"], format_rate(counts["rate"]),
                         (level or "—", RISK_TONES.get(level))])
        self.report_table.set_rows(rows)

        if not self.records:
            self.table_info_lbl.configure(text="0 uploads")
            self.empty_lbl.pack(pady=(0, 30))
            return
        self.empty_lbl.pack_forget()
        newest, oldest = self.records[0]["uploaded_at"], self.records[-1]["uploaded_at"]
        self.table_info_lbl.configure(text=f"{len(self.records)} uploads  •  {oldest:%d %b %Y} – {newest:%d %b %Y}")

    def export(self):
        if not self.records:
            self.message.show("No records to export.", "amber")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="motopro_report.xlsx",
                                            filetypes=[("Excel workbook", "*.xlsx")])
        if not path:
            return
        try:
            export_excel(self.records, path)
        except OSError:
            self.message.show("Report could not be exported. Close the file if it is open in Excel, then try again.")
            return
        self.message.show("Report exported successfully.", "green")
