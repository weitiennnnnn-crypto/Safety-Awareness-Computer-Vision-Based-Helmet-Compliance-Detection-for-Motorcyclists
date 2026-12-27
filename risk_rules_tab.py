import customtkinter as ctk

import database
from widgets import (ACCENT, CARD, MUTED, TABLE_HEAD, TEXT, MessageBanner, clear, create_badge, create_button,
                     create_entry, create_label, create_risk_badge, font)

COVERAGE_TIPS = [
    "01   Values must be between 0 and 100, with up to two decimal places.",
    "02   Ranges must cover 0.00–100.00 without overlaps or gaps.",
    "03   Check your thresholds before saving changes.",
]


class RiskRulesTab(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.is_editing = False
        self.rate_inputs = {}

        info_banner = ctk.CTkFrame(self, fg_color="#dbe8fd", corner_radius=12)
        info_banner.pack(fill="x")
        create_label(info_banner, "A lower compliance rate means a higher safety risk.", 18, "bold", ACCENT).pack(anchor="w", padx=30, pady=(22, 0))
        create_label(info_banner, "Each saved upload is classified using its compliance rate: compliant motorcyclists "
                                  "÷ total motorcyclists × 100.", 12, color=TEXT).pack(anchor="w", padx=30, pady=(4, 22))

        self.rules_card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        self.rules_card.pack(fill="x", pady=16)

        bottom_row = ctk.CTkFrame(self, fg_color="transparent")
        bottom_row.pack(fill="x")
        bottom_row.grid_columnconfigure(0, weight=3)
        bottom_row.grid_columnconfigure(1, weight=2)

        tips_card = ctk.CTkFrame(bottom_row, fg_color=CARD, corner_radius=12)
        tips_card.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        create_label(tips_card, "Keep every rate covered", 18, "bold", TEXT).pack(anchor="w", padx=30, pady=(24, 8))
        for tip in COVERAGE_TIPS:
            create_label(tips_card, tip, 12).pack(anchor="w", padx=30, pady=4)
        ctk.CTkFrame(tips_card, height=20, fg_color="transparent").pack()

        self.example_card = ctk.CTkFrame(bottom_row, fg_color=CARD, corner_radius=12)
        self.example_card.grid(row=0, column=1, sticky="nsew")

    def refresh(self):
        self.render_rules()
        self.render_example()

    def render_rules(self):
        card = self.rules_card
        clear(card)

        can_edit = self.controller.current_role == database.ADMIN  # BR16: Operators can only view the rules
        if not can_edit:
            self.is_editing = False

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=30, pady=(24, 16))
        create_label(top, "Compliance thresholds", 20, "bold", TEXT).pack(side="left")
        if self.is_editing:
            create_badge(top, "Editing thresholds", "amber", width=170).pack(side="left", padx=30)
        elif not can_edit:
            create_badge(top, "View only", "neutral", width=110).pack(side="left", padx=30)
            create_label(top, "Only an Admin can edit risk rules.", 12).pack(side="right")
        else:
            create_badge(top, "Current thresholds", "blue", width=170).pack(side="left", padx=30)
            create_button(top, "Edit rules", self.start_editing, width=160, height=42).pack(side="right")

        table = ctk.CTkFrame(card, fg_color="transparent")
        table.pack(fill="x", padx=24)
        table.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="rule")
        for column, header in enumerate(["Risk level", "Minimum rate (%)", "Maximum rate (%)", "Meaning"]):
            ctk.CTkLabel(table, text=header, font=font(12), text_color=MUTED, fg_color=TABLE_HEAD, anchor="w",
                         height=44, padx=20, corner_radius=0).grid(row=0, column=column, sticky="ew")

        self.rate_inputs = {}
        for row, rule in enumerate(database.RISK_RULES, start=1):
            create_risk_badge(table, rule["level"], width=150).grid(row=row, column=0, sticky="w", padx=20, pady=14)
            if self.is_editing:
                min_input = self.create_rate_input(table, rule["min"], row, 1)
                max_input = self.create_rate_input(table, rule["max"], row, 2)
                self.rate_inputs[rule["level"]] = (min_input, max_input)
            else:
                create_label(table, f"{rule['min']:.2f}", 15, color=TEXT).grid(row=row, column=1, sticky="w", padx=20)
                create_label(table, f"{rule['max']:.2f}", 15, color=TEXT).grid(row=row, column=2, sticky="w", padx=20)
            create_label(table, rule["meaning"], 13).grid(row=row, column=3, sticky="w", padx=20)

        if self.is_editing:
            self.message = MessageBanner(card, fill="x", padx=30, pady=(16, 0), after=table)
            buttons = ctk.CTkFrame(card, fg_color="transparent")
            buttons.pack(fill="x", padx=30, pady=(16, 0))
            create_button(buttons, "Save rules", self.save_rules, width=140).pack(side="right")
            create_button(buttons, "Cancel", self.cancel_editing, "secondary", width=120).pack(side="right", padx=12)
        ctk.CTkFrame(card, height=20, fg_color="transparent").pack()

    def create_rate_input(self, parent, value, row, column):
        rate_input = create_entry(parent, width=160)
        rate_input.insert(0, f"{value:.2f}")
        rate_input.grid(row=row, column=column, sticky="w", padx=20)
        return rate_input

    def render_example(self):
        card = self.example_card
        clear(card)
        example = next((record for record in database.find_records() if record["detections"]), None)
        if example is None:
            create_label(card, "Example", 18, "bold", TEXT).pack(anchor="w", padx=30, pady=(24, 8))
            create_label(card, "Save an analysis to see how its rate is classified.", 12).pack(anchor="w", padx=30, pady=(0, 24))
            return

        counts = database.record_counts(example)
        create_label(card, f"Example: {example['file_name']}", 18, "bold", TEXT).pack(anchor="w", padx=30, pady=(24, 8))
        create_label(card, f"{counts['compliant']} compliant / {counts['total']} motorcyclists × 100", 12).pack(anchor="w", padx=30)
        result_row = ctk.CTkFrame(card, fg_color="transparent")
        result_row.pack(fill="x", padx=30, pady=(4, 24))
        create_label(result_row, f"{counts['rate']:.2f}%", 34, "bold", TEXT).pack(side="left")
        # Uses the current rules, so you can see how a rule change would classify this file.
        create_risk_badge(result_row, database.get_risk_level(counts["rate"]), " risk", width=170).pack(side="right")

    def start_editing(self):
        self.is_editing = True
        self.render_rules()

    def cancel_editing(self):
        self.is_editing = False
        self.render_rules()

    def save_rules(self):
        texts = {level: (min_input.get().strip(), max_input.get().strip())
                 for level, (min_input, max_input) in self.rate_inputs.items()}
        ranges, error = database.validate_rules(texts)
        if error:
            self.message.show(error, "amber")
            return
        try:
            database.save_rules(ranges)
        except database.AccountError:
            # Another Admin made this user an Operator while they were editing.
            self.controller.set_user(self.controller.current_user, database.current_role)
            return
        self.is_editing = False
        self.refresh()
