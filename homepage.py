import customtkinter as ctk

from widgets import ACCENT, BORDER, CARD, MUTED, SCROLL_STYLE, TEXT, create_badge, create_label

WORKSPACES = [
    ("REAL-TIME MONITORING", "Live Camera", "Monitor riders in real time with your connected camera.",
     "Open Live Camera  →", "Live sessions are not saved to Summary.", "livecam"),
    ("IMAGE & VIDEO ANALYSIS", "Upload Image/Video", "Check helmet compliance in an image or video and save your analysis.",
     "Upload Image/Video  →", "Review detections before saving your results.", "upload"),
    ("SAVED RESULTS", "Summary", "Review saved analyses, explore records, and track helmet compliance.",
     "View Summary  →", "Your saved analyses, brought together.", "summary"),
]

STEPS = [
    ("01", "Choose a source", "Use your camera, or upload an image or video."),
    ("02", "Review detections", "See which riders are wearing a helmet."),
    ("03", "Explore your results", "Save uploaded analyses to review in Summary."),
]


class HomePage(ctk.CTkScrollableFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, **SCROLL_STYLE)
        self.controller = controller

        self.create_welcome_section()
        self.create_workspace_section()
        self.create_steps_section()

    def create_welcome_section(self):
        welcome = ctk.CTkFrame(self, fg_color="transparent")
        welcome.pack(fill="x", padx=30, pady=(40, 0))

        create_badge(welcome, "●  Ready when you are", "green", width=180).pack(side="right", anchor="n")

        text = ctk.CTkFrame(welcome, fg_color="transparent")
        text.pack(side="left", anchor="w")
        create_label(text, "HELMET COMPLIANCE WORKSPACE", 11, "bold", ACCENT).pack(anchor="w")
        create_label(text, "Welcome to MotoPro", 34, "bold", TEXT).pack(anchor="w")
        create_label(
            text, "A clearer view of rider safety. Monitor helmet compliance live, analyze your footage, "
                  "or review saved results. All in one place.",
            14, wraplength=620, justify="left"
        ).pack(anchor="w", pady=(8, 0))

    def create_workspace_section(self):
        create_label(self, "Choose how to get started", 20, "bold", TEXT).pack(anchor="w", padx=30, pady=(48, 0))
        create_label(self, "Open a workspace below, or use the tabs above.", 12).pack(anchor="w", padx=30)

        workspace_container = ctk.CTkFrame(self, fg_color="transparent")
        workspace_container.pack(fill="x", padx=30, pady=(20, 30))
        workspace_container.grid_columnconfigure((0, 1, 2), weight=1, uniform="card")

        for column, (badge, title, desc, button, reminder, page_key) in enumerate(WORKSPACES):
            card = WorkspaceCard(
                workspace_container, badge_text=badge, title_text=title, desc_text=desc,
                button_text=button, reminder_text=reminder,
                command=lambda key=page_key: self.controller.show_page(key),
            )
            card.grid(row=0, column=column, padx=(0 if column == 0 else 15, 0), sticky="ew")

    def create_steps_section(self):
        steps_card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        steps_card.pack(fill="x", padx=30, pady=(0, 30))
        create_label(steps_card, "A simple path to safer rides", 18, "bold", TEXT).pack(anchor="w", padx=30, pady=(24, 12))

        steps_row = ctk.CTkFrame(steps_card, fg_color="transparent")
        steps_row.pack(fill="x", padx=30, pady=(0, 28))
        steps_row.grid_columnconfigure((0, 1, 2), weight=1, uniform="step")

        for column, (number, title, desc) in enumerate(STEPS):
            step = ctk.CTkFrame(steps_row, fg_color="transparent")
            step.grid(row=0, column=column, sticky="w")
            create_badge(step, number, "neutral", width=40).pack(side="left", anchor="n", padx=(0, 14))
            text = ctk.CTkFrame(step, fg_color="transparent")
            text.pack(side="left")
            create_label(text, title, 14, "bold", TEXT).pack(anchor="w")
            create_label(text, desc, 12).pack(anchor="w")


class WorkspaceCard(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        badge_text: str = "",
        title_text: str = "",
        desc_text: str = "",
        button_text: str = "",
        reminder_text: str = "",
        command=None,
        width: int = 400,
        height: int = 250,
        **kwargs
    ):
        super().__init__(
            parent, width=width, height=height, fg_color=CARD, border_color=BORDER,
            border_width=1, corner_radius=12, **kwargs
        )
        self.pack_propagate(False)

        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.pack(fill="both", expand=True, padx=24, pady=20)

        create_label(self.container, badge_text, 10, color=ACCENT).pack(anchor="w")
        create_label(self.container, title_text, 20, "bold", "#ffffff").pack(anchor="w", pady=(2, 0))
        create_label(self.container, desc_text, 12, justify="left", wraplength=width - 60).pack(anchor="w", pady=(6, 0))

        # Packed from the bottom so the buttons line up even when the descriptions are different lengths.
        create_label(self.container, reminder_text, 10, color=MUTED).pack(side="bottom", anchor="w")
        self.action_btn = ctk.CTkButton(
            self.container, text=button_text, font=("Inter", 12, "bold"), text_color="#ffffff",
            fg_color="#1f3b64", hover_color="#284b7d", height=40, corner_radius=8, cursor="hand2", command=command,
        )
        self.action_btn.pack(side="bottom", fill="x", pady=(0, 10))
