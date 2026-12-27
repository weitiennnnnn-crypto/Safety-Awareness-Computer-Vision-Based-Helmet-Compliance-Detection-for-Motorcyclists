import customtkinter as ctk

import database
from accounts_tab import AccountsTab
from dashboard_tab import DashboardTab
from records_tab import RecordsTab
from risk_rules_tab import RiskRulesTab
from widgets import ACCENT, CARD, MUTED, PRIMARY, SCROLL_STYLE, create_page_header, font

# key: (tab name, small label above the title, page title, page description)
SECTIONS = {
    "dashboard": ("Dashboard", "SUMMARY / DASHBOARD", "Safety at a glance", "Review saved analyses and turn detection data into insight."),
    "records": ("Records", "SUMMARY / RECORDS", "Detection records", "Find, review and manage saved image and video analyses."),
    "rules": ("Risk Rules", "SUMMARY / RISK RULES", "Risk rules", "Define how compliance rates translate into upload risk."),
    "accounts": ("Accounts", "SUMMARY / ACCOUNTS", "Accounts",
                 "Add Admins or Operators, change roles and remove accounts. At least one Admin must always remain."),
}
ADMIN_ONLY = {"accounts"}  # sections an Operator does not see


class SummaryPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, **SCROLL_STYLE)
        self.controller = controller
        self.current_section = "dashboard"

        self.header_labels = create_page_header(self, *SECTIONS["dashboard"][1:])
        self.create_section_tabs()
        self.sections = {
            "dashboard": DashboardTab(self, controller),
            "records": RecordsTab(self, controller),
            "rules": RiskRulesTab(self, controller),
            "accounts": AccountsTab(self, controller),
        }

    def create_section_tabs(self):
        tab_bar = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        tab_bar.pack(fill="x", padx=30, pady=(0, 16))

        self.tab_buttons = {}
        self.tab_frames = {}
        for key, (title, *_) in SECTIONS.items():
            tab = ctk.CTkFrame(tab_bar, fg_color="transparent")
            button = ctk.CTkButton(tab, text=title, width=120, height=44, font=font(13), fg_color="transparent",
                                   hover_color=CARD, cursor="hand2", command=lambda k=key: self.show_section(k))
            button.pack()
            underline = ctk.CTkFrame(tab, height=3, corner_radius=2)
            underline.pack(fill="x")
            self.tab_buttons[key] = (button, underline)
            self.tab_frames[key] = tab

    def show_allowed_tabs(self):
        """Operators don't see the Accounts tab (BR16)."""
        is_admin = self.controller.current_role == database.ADMIN
        for key, tab in self.tab_frames.items():
            tab.pack_forget()
            if is_admin or key not in ADMIN_ONLY:
                tab.pack(side="left", padx=(24, 24))
        if not is_admin and self.current_section in ADMIN_ONLY:
            self.current_section = "dashboard"

    def show_section(self, key):
        self.current_section = key
        for section_key, (button, underline) in self.tab_buttons.items():
            is_active = section_key == key
            button.configure(text_color=ACCENT if is_active else MUTED)
            underline.configure(fg_color=PRIMARY if is_active else CARD)
            self.sections[section_key].pack_forget()

        for label, text in zip(self.header_labels, SECTIONS[key][1:]):
            label.configure(text=text)
        self.sections[key].pack(fill="x", padx=30, pady=(0, 24))
        self.sections[key].refresh()

    def refresh(self):
        self.show_allowed_tabs()
        self.show_section(self.current_section)
