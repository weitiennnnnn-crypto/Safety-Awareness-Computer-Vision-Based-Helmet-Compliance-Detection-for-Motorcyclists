import customtkinter as ctk


class Footer(ctk.CTkFrame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)

        self.footer_lbl = ctk.CTkLabel(self, text="MotoPro / Computer vision-based helmet compliance detection", font=("Inter", 9, "normal"), text_color="#5a6b85")
        self.footer_lbl.pack(side="left", pady=10, padx=30)

        self.note_lbl = ctk.CTkLabel(self, text="", font=("Inter", 9, "normal"), text_color="#5a6b85")
        self.note_lbl.pack(side="right", pady=10, padx=30)

    def set_note(self, text):
        self.note_lbl.configure(text=text)
