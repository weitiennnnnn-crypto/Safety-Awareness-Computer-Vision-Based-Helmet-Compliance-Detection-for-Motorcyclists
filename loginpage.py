import customtkinter as ctk
from PIL import Image

import database
from config import LOCK_LOGO_PATH
from widgets import (ACCENT, BORDER, CARD, SCROLL_STYLE, TEXT, MessageBanner, create_button, create_entry,
                     create_label, create_page_header, create_separator)

MAX_ATTEMPTS = 3
LOCK_SECONDS = 30
MAX_USERNAME_LENGTH = 50


class LoginPage(ctk.CTkScrollableFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, **SCROLL_STYLE)
        self.controller = controller
        self.failed_attempts = 0
        self.is_locked = False
        self.lock_img = ctk.CTkImage(light_image=Image.open(LOCK_LOGO_PATH), size=(20, 20))

        create_page_header(self, "SAFETY AWARENESS", "Access your Summary", "Sign in to review reports and manage detection records.")
        self.create_login_section()
        self.create_private_reporting_section()

    def create_login_section(self):
        login_frame = ctk.CTkFrame(self, corner_radius=16, fg_color=CARD, border_width=1, border_color=BORDER)
        login_frame.pack(pady=(8, 24))
        form = ctk.CTkFrame(login_frame, fg_color="transparent")
        form.pack(padx=48, pady=40)

        ctk.CTkLabel(form, image=self.lock_img, text="", width=56, height=56, corner_radius=10, fg_color="#203759").pack(anchor="w")
        create_label(form, "Sign in to MotoPro", 26, "bold", TEXT).pack(anchor="w", pady=(20, 0))
        create_label(form, "Administrator/Operator accounts only. Accounts are created in advance.", 12).pack(anchor="w")

        create_label(form, "Username *", 11).pack(anchor="w", pady=(24, 4))
        self.username_input = create_entry(form, "Enter your username", width=480)
        self.username_input.pack(fill="x")

        create_label(form, "Password *", 11).pack(anchor="w", pady=(16, 4))
        self.password_input = create_entry(form, "Enter your password", show="*")
        self.password_input.pack(fill="x")

        self.message = MessageBanner(form, after=self.password_input, fill="x", pady=(16, 0))
        create_label(form, "Required fields are marked with *.", 11).pack(anchor="w", pady=(12, 20))

        self.login_btn = create_button(form, "Login", self.login, height=44)
        self.login_btn.pack(fill="x")
        create_button(form, "Cancel", self.cancel, "secondary", height=44).pack(fill="x", pady=(12, 0))

        create_separator(form, fill="x", pady=24)
        create_label(form, "Cancelling returns you to your previous tab.\nYour selected upload and analysis will stay in place.",
                     12, justify="left").pack(anchor="w")

        for entry in (self.username_input, self.password_input):
            entry.bind("<Return>", lambda event: self.login())

    def create_private_reporting_section(self):
        create_label(self, "PRIVATE REPORTING", 10, "bold", ACCENT).pack()
        create_label(self, "Live Camera and Upload remain available without signing in.", 12).pack(pady=(4, 24))

    def login(self):
        if self.is_locked:
            return

        username = self.username_input.get().strip()
        password = self.password_input.get()
        if not username or not password or len(username) > MAX_USERNAME_LENGTH:
            self.message.show("Username is required (up to 50 characters). Password is required.")
            return

        try:
            is_valid = database.verify_login(username, password)
        except Exception:
            self.message.show("Could not reach the database. Please try again later.")
            return

        if not is_valid:
            self.failed_attempts += 1
            if self.failed_attempts >= MAX_ATTEMPTS:
                self.count_down_lock(LOCK_SECONDS)
            else:
                self.message.show("Invalid username or password.")
            return

        self.failed_attempts = 0
        self.message.hide()
        self.username_input.delete(0, "end")
        self.password_input.delete(0, "end")
        self.controller.login(username)

    def count_down_lock(self, seconds_left):
        self.is_locked = seconds_left > 0
        if not self.is_locked:
            self.failed_attempts = 0
            self.message.hide()
            self.login_btn.configure(state="normal")
            return

        self.login_btn.configure(state="disabled")
        self.message.show(f"Too many failed attempts. Try again in {seconds_left} seconds.", "amber")
        self.after(1000, self.count_down_lock, seconds_left - 1)

    def cancel(self):
        if not self.is_locked:
            self.message.hide()
        self.controller.go_back()
