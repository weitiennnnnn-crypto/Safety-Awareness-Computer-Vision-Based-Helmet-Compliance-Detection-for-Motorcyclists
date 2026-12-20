from tkinter import messagebox

import customtkinter as ctk

import database
from config import APP_TITLE
from homepage import HomePage
from livecampage import LiveCamPage
from loginpage import LoginPage
from resultspage import ResultsPage
from summarypage import SummaryPage
from top_navigation import TopNavigationBar
from uploadpage import UploadPage
from widgets import BG

# The top-bar tab to highlight for each page. Home has none.
TAB_FOR_PAGE = {"livecam": "livecam", "upload": "upload", "results": "upload", "login": "summary", "summary": "summary"}


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self.title(APP_TITLE)
        self.geometry("1440x900")
        self.minsize(1280, 760)

        self.current_user = None
        self.current_page = None
        self.previous_page = "home"

        self.nav = TopNavigationBar(self, controller=self)
        self.nav.pack(fill="x")

        container = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        container.pack(fill="both", expand=True)
        self.pages = {
            "home": HomePage(container, self),
            "livecam": LiveCamPage(container, self),
            "upload": UploadPage(container, self),
            "results": ResultsPage(container, self),
            "login": LoginPage(container, self),
            "summary": SummaryPage(container, self),
        }
        self.show_page("home")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def show_page(self, page_key):
        if page_key == "summary" and self.current_user is None:
            page_key = "login"
        if page_key == self.current_page:
            return

        if self.current_page == "livecam":
            self.pages["livecam"].stop_camera()
        if self.current_page == "results":
            self.pages["results"].pause_video()
        if self.current_page is not None:
            self.pages[self.current_page].pack_forget()
            # Cancel on the login page comes back here, so the login page itself is never remembered.
            if self.current_page != "login":
                self.previous_page = self.current_page

        self.current_page = page_key
        self.pages[page_key].pack(fill="both", expand=True)
        self.nav.set_active_tab(TAB_FOR_PAGE.get(page_key))
        if page_key == "summary":
            self.pages["summary"].refresh()

    def go_back(self):
        self.show_page(self.previous_page)

    def login(self, username):
        self.current_user = username
        self.nav.set_user(username)
        self.show_page("summary")

    def logout(self):
        self.current_user = None
        self.nav.set_user(None)
        self.show_page("livecam")
        database.logout()

    def show_results(self, record, saved):
        self.pages["results"].show_result(record, saved)
        self.show_page("results")

    def report_callback_exception(self, error_type, error, traceback):
        # Tkinter sends every error from a button click here, so one message covers MySQL going down anywhere.
        if isinstance(error, database.DatabaseError):
            messagebox.showerror(APP_TITLE, "Couldn't reach the database, so nothing was changed.\n"
                                            "Check that MySQL is running in XAMPP, then try again.")
            return
        super().report_callback_exception(error_type, error, traceback)

    def close(self):
        self.pages["livecam"].stop_camera()
        self.pages["results"].stop_video()
        self.destroy()


def main():
    try:
        database.load_rules()
    except database.DatabaseError as error:
        messagebox.showerror(APP_TITLE, "Couldn't load MotoPro's data from MySQL.\n"
                                        "Start MySQL in XAMPP, then run: python database.py\n\n"
                                        f"Details: {error}")
        return
    if not database.RISK_RULES:
        messagebox.showerror(APP_TITLE, "The risk_rule table is empty. Import motopro.sql again.")
        return
    ctk.set_appearance_mode("dark")
    App().mainloop()


if __name__ == "__main__":
    main()
