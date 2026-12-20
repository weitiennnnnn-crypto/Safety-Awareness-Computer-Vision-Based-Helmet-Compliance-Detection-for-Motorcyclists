import customtkinter as ctk
from PIL import Image

from config import APP_LOGO_PATH
from widgets import MUTED, NAV_BG, TEXT, create_button, create_label, font

TABS = [("livecam", "Live Camera", 130), ("upload", "Upload Image/Video", 160), ("summary", "Summary", 110)]
TAB_IDLE = {"fg_color": "#0b111d", "text_color": MUTED}
TAB_ACTIVE = {"fg_color": "#223c61", "text_color": "#ffffff"}


class TopNavigationBar(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, height=64, fg_color=NAV_BG, corner_radius=0)
        self.pack_propagate(False)
        self.controller = controller
        self.tab_buttons = {}

        self.create_brand()
        self.create_account_area()
        self.create_tabs()

    def create_brand(self):
        brand = ctk.CTkFrame(self, fg_color="transparent")
        brand.pack(side="left", padx=30)

        logo_image = ctk.CTkImage(light_image=Image.open(APP_LOGO_PATH), size=(16, 16))
        logo_icon = ctk.CTkLabel(brand, image=logo_image, text="", width=36, height=36,
                                 fg_color="#1c3a66", corner_radius=8, cursor="hand2")
        logo_icon.pack(side="left", padx=(0, 10))

        names = ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left")
        title_lbl = create_label(names, "MotoPro", 18, "bold", TEXT, height=22, cursor="hand2")
        title_lbl.pack(anchor="w")
        create_label(names, "SAFETY AWARENESS COMPUTER VISION-BASED HELMET COMPLIANCE DETECTION FOR MOTORCYCLISTS", 8, height=12).pack(anchor="w")

        for widget in (logo_icon, title_lbl):
            widget.bind("<Button-1>", lambda event: self.controller.show_page("home"))

    def create_tabs(self):
        tab_bar = ctk.CTkFrame(self, fg_color="#0b111d", corner_radius=12)
        tab_bar.place(relx=0.5, rely=0.5, anchor="center")

        for page_key, label_text, button_width in TABS:
            button = ctk.CTkButton(
                tab_bar, text=label_text, width=button_width, height=36, corner_radius=8,
                font=font(12), hover_color="#1d2d50", cursor="hand2",
                command=lambda key=page_key: self.controller.show_page(key), **TAB_IDLE
            )
            button.pack(side="left", padx=4, pady=4)
            self.tab_buttons[page_key] = button

    def create_account_area(self):
        self.workspace_info = ctk.CTkFrame(self, fg_color="transparent")
        

        self.account_info = ctk.CTkFrame(self, fg_color="transparent")
        self.username_lbl = create_label(self.account_info, "", 12, "bold", TEXT)
        self.username_lbl.pack(side="left", padx=(0, 24))
        create_button(self.account_info, "Logout", self.controller.logout, "secondary", width=100).pack(side="left")

        self.set_user(None)

    def set_user(self, username):
        """Shows the username and Logout when someone is signed in, otherwise the workspace label."""
        if username is None:
            self.account_info.pack_forget()
            self.workspace_info.pack(side="right", padx=30)
            return
        self.workspace_info.pack_forget()
        self.username_lbl.configure(text=username)
        self.account_info.pack(side="right", padx=30)

    def set_active_tab(self, active_key):
        for key, button in self.tab_buttons.items():
            button.configure(**(TAB_ACTIVE if key == active_key else TAB_IDLE))
