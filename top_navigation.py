import customtkinter as ctk
from PIL import Image

from config import APP_LOGO_PATH
from widgets import BORDER, CARD, MUTED, NAV_BG, PRIMARY, SECONDARY, TEXT, TONES, create_badge, create_label, font

TABS = [("livecam", "Live Camera", 130), ("upload", "Upload Image/Video", 160), ("summary", "Summary", 110)]
TAB_IDLE = {"fg_color": "#e6edf7", "text_color": MUTED}
TAB_ACTIVE = {"fg_color": PRIMARY, "text_color": "#ffffff"}
ROLE_TONES = {"Admin": "blue", "Operator": "neutral"}
MENU_WIDTH = 182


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
                                 fg_color="#dbe8fd", corner_radius=8, cursor="hand2")
        logo_icon.pack(side="left", padx=(0, 10))

        names = ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left")
        title_lbl = create_label(names, "MotoPro", 18, "bold", TEXT, height=22, cursor="hand2")
        title_lbl.pack(anchor="w")
        create_label(names, "HELMET COMPLIANCE", 8, height=12).pack(anchor="w")

        for widget in (logo_icon, title_lbl):
            widget.bind("<Button-1>", lambda event: self.controller.show_page("home"))

    def create_tabs(self):
        tab_bar = ctk.CTkFrame(self, fg_color="#e6edf7", corner_radius=12)
        tab_bar.place(relx=0.5, rely=0.5, anchor="center")

        for page_key, label_text, button_width in TABS:
            button = ctk.CTkButton(
                tab_bar, text=label_text, width=button_width, height=36, corner_radius=8,
                font=font(12), hover_color="#d3e0f2", cursor="hand2",
                command=lambda key=page_key: self.controller.show_page(key), **TAB_IDLE
            )
            button.pack(side="left", padx=4, pady=4)
            self.tab_buttons[page_key] = button

    def create_account_area(self):
        self.workspace_info = ctk.CTkFrame(self, fg_color="transparent")

        # "admin01  [Admin]  ▾" - click it to open the small menu with My profile and Logout.
        self.account_info = ctk.CTkFrame(self, fg_color="transparent", border_width=1, border_color=BORDER,
                                         corner_radius=10, cursor="hand2")
        self.username_lbl = create_label(self.account_info, "", 12, "bold", TEXT)
        self.username_lbl.pack(side="left", padx=(14, 8), pady=6)
        self.role_badge = create_badge(self.account_info, "", "blue", width=70)
        self.role_badge.configure(anchor="center")
        self.role_badge.pack(side="left")
        self.arrow_lbl = create_label(self.account_info, "▾", 12)
        self.arrow_lbl.pack(side="left", padx=(8, 12))
        for widget in (self.account_info, self.username_lbl, self.role_badge, self.arrow_lbl):
            widget.bind("<Button-1>", lambda event: self.toggle_menu())
            # Highlight on hover, so it's clear the box can be clicked.
            widget.bind("<Enter>", lambda event: self.account_info.configure(fg_color=SECONDARY))
            widget.bind("<Leave>", lambda event: self.account_info.configure(
                fg_color=SECONDARY if self.menu.winfo_ismapped() else "transparent"))
            widget.configure(cursor="hand2")

        self.menu = ctk.CTkFrame(self.winfo_toplevel(), fg_color=CARD, border_width=1, border_color=BORDER, corner_radius=10)
        for text, command in (("My profile", self.controller.open_profile), ("Logout", self.controller.logout)):
            ctk.CTkButton(self.menu, text=text, command=lambda c=command: self.choose(c), width=MENU_WIDTH - 12, height=34,
                          corner_radius=8, font=font(12), fg_color="transparent", hover_color=SECONDARY,
                          text_color=TEXT, anchor="w", cursor="hand2").pack(padx=6, pady=(6, 0))
        ctk.CTkFrame(self.menu, height=6, fg_color="transparent").pack()
        # A click anywhere else in the window closes the menu.
        self.winfo_toplevel().bind("<Button-1>", self.close_menu_on_outside_click, add="+")

        self.set_user(None)

    def toggle_menu(self):
        if self.menu.winfo_ismapped():
            self.hide_menu()
            return
        window = self.winfo_toplevel()
        # winfo_ gives real screen pixels, but CustomTkinter multiplies place() positions by the Windows
        # display scaling (125%, 150%...). Divide first, or the menu opens outside the window.
        scaling = ctk.ScalingTracker.get_widget_scaling(self.menu)
        right = (self.account_info.winfo_rootx() - window.winfo_rootx() + self.account_info.winfo_width()) / scaling
        below = (self.account_info.winfo_rooty() - window.winfo_rooty() + self.account_info.winfo_height()) / scaling
        self.menu.place(x=right - MENU_WIDTH, y=below + 6)
        self.menu.lift()
        self.account_info.configure(fg_color=SECONDARY)

    def hide_menu(self):
        self.menu.place_forget()
        self.account_info.configure(fg_color="transparent")

    def choose(self, command):
        self.hide_menu()
        command()

    def close_menu_on_outside_click(self, event):
        clicked = str(event.widget)
        if not (clicked.startswith(str(self.menu) + ".") or clicked.startswith(str(self.account_info) + ".")
                or clicked in (str(self.menu), str(self.account_info))):
            if self.menu.winfo_ismapped():
                self.hide_menu()

    def set_user(self, username, role=None):
        """Shows the username, role and menu when someone is signed in, otherwise the workspace label."""
        self.hide_menu()
        if username is None:
            self.account_info.pack_forget()
            self.workspace_info.pack(side="right", padx=30)
            return
        self.workspace_info.pack_forget()
        self.username_lbl.configure(text=username)
        text_color, fg_color = TONES[ROLE_TONES.get(role, "neutral")]
        self.role_badge.configure(text=role or "", text_color=text_color, fg_color=fg_color)
        self.account_info.pack(side="right", padx=30)

    def set_active_tab(self, active_key):
        for key, button in self.tab_buttons.items():
            button.configure(**(TAB_ACTIVE if key == active_key else TAB_IDLE))
