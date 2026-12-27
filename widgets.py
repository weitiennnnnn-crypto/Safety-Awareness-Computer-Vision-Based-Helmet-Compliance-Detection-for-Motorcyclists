from datetime import datetime

import customtkinter as ctk

import database

from CTkDatePicker import CTkDatePicker

BG = "#eef4fc"              # page background (light blue)
NAV_BG = "#ffffff"          # top bar
CARD = "#ffffff"            # cards
BORDER = "#d3e0f2"
INPUT_BG = "#f5f8fd"        # text boxes, drop zone
TABLE_HEAD = "#e6edf7"
SELECTED_ROW = "#dbe8fd"
TEXT = "#0f1e33"            # main text (dark navy)
MUTED = "#5a6b85"           # grey text
ACCENT = "#2f74f0"          # blue highlights
PRIMARY = "#2f74f0"
PRIMARY_HOVER = "#255fc7"
SECONDARY = "#e6edf7"
SECONDARY_HOVER = "#d3e0f2"

# tone name: (text colour, background colour)
TONES = {
    "green": ("#127a55", "#dcf5ea"),
    "red": ("#c2343f", "#fde3e5"),
    "amber": ("#a8620a", "#fdf0d9"),
    "blue": ("#1f5fd1", "#dbe8fd"),
    "neutral": ("#4a5a73", "#e6edf7"),
}
RISK_TONES = {"Low": "green", "Medium": "amber", "High": "red"}

BUTTON_STYLES = {
    "primary": {"fg_color": PRIMARY, "hover_color": PRIMARY_HOVER, "text_color": "#ffffff"},
    "secondary": {"fg_color": SECONDARY, "hover_color": SECONDARY_HOVER, "text_color": TEXT},
    "danger": {"fg_color": "#fde3e5", "hover_color": "#fbd0d4", "text_color": "#c2343f"},
}

SCROLL_STYLE = {
    "fg_color": BG,
    "corner_radius": 0,
    "scrollbar_button_color": BG,
    "scrollbar_button_hover_color": BORDER,
}


def font(size, weight="normal"):
    return ("Inter", size, weight)


def create_label(parent, text, size=12, weight="normal", color=MUTED, **kwargs):
    return ctk.CTkLabel(parent, text=text, font=font(size, weight), text_color=color, **kwargs)


def create_button(parent, text, command, style="primary", **kwargs):
    options = {"font": font(12, "bold"), "height": 38, "corner_radius": 8, "cursor": "hand2"}
    options.update(BUTTON_STYLES[style])
    options.update(kwargs)
    return ctk.CTkButton(parent, text=text, command=command, **options)


def create_entry(parent, placeholder="", **kwargs):
    return ctk.CTkEntry(
        parent, placeholder_text=placeholder, height=38, corner_radius=8, font=font(12),
        fg_color=INPUT_BG, border_color=BORDER, border_width=1, text_color=TEXT, **kwargs
    )


def create_badge(parent, text, tone, width=110):
    text_color, fg_color = TONES[tone]
    return ctk.CTkLabel(
        parent, text=text, font=font(11, "bold"), text_color=text_color, fg_color=fg_color,
        corner_radius=6, width=width, height=26, anchor="w", padx=10
    )


def set_badge(badge, text, tone):
    text_color, fg_color = TONES[tone]
    badge.configure(text=text, text_color=text_color, fg_color=fg_color)


def create_risk_badge(parent, level, suffix="", width=110):
    if level is None:
        return create_badge(parent, "No risk level", "neutral", width)
    return create_badge(parent, f"{level}{suffix}", RISK_TONES[level], width)


def create_separator(parent, **pack_options):
    separator = ctk.CTkFrame(parent, height=1, fg_color=BORDER, corner_radius=0)
    separator.pack(**pack_options)
    return separator


def create_page_header(parent, eyebrow, title, description):
    """Returns the three labels so the page can change their text later."""
    header = ctk.CTkFrame(parent, fg_color="transparent")
    header.pack(fill="x", padx=30, pady=(16, 16))
    eyebrow_lbl = create_label(header, eyebrow, 10, "bold", ACCENT, height=16)
    eyebrow_lbl.pack(anchor="w")
    title_lbl = create_label(header, title, 26, "bold", TEXT)
    title_lbl.pack(anchor="w")
    desc_lbl = create_label(header, description, 12, height=18)
    desc_lbl.pack(anchor="w")
    return eyebrow_lbl, title_lbl, desc_lbl


def clear_date_picker(date_picker):
    # The picker has no "clear" of its own and its box is read-only, so unlock it just long enough to empty it.
    date_picker.date_entry.configure(state="normal")
    date_picker.date_entry.delete(0, "end")
    date_picker.date_entry.configure(state="disabled")
    date_picker.selected_date = None


def clear(frame):
    for child in frame.winfo_children():
        child.destroy()


def fit_image(image, max_width, max_height):
    """Resizes the image to fit the box without stretching it."""
    scale = min(max_width / image.width, max_height / image.height)
    size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
    return ctk.CTkImage(light_image=image, size=size)


def format_duration(seconds):
    if seconds is None:
        return "—"
    minutes, secs = divmod(int(round(seconds)), 60)
    return f"{minutes:02d}:{secs:02d}"


def format_size(size_bytes):
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def format_rate(rate):
    return "—" if rate is None else f"{rate:.2f}%"


def parse_date(text):
    """Turns "01/12/2026" (day/month/year, as the date picker writes it) into a date. Empty text gives None."""
    text = text.strip()
    return datetime.strptime(text, "%d/%m/%Y").date() if text else None


class MessageBanner(ctk.CTkLabel):
    """A coloured message bar for errors, warnings and success messages. Hidden until show() is called."""

    def __init__(self, parent, **pack_options):
        super().__init__(parent, text="", font=font(12), anchor="w", justify="left", corner_radius=8, height=40, padx=16)
        self.pack_options = pack_options

    def show(self, text, tone="red"):
        text_color, fg_color = TONES[tone]
        self.configure(text=text, text_color=text_color, fg_color=fg_color)
        self.pack(**self.pack_options)

    def hide(self):
        self.pack_forget()


class Table(ctk.CTkFrame):
    """A simple table. Each cell is text, or (text, tone) for coloured text.
    Cells in badge_column are shown as badges."""

    def __init__(self, parent, headers, weights=None, on_select=None, on_sort=None, badge_column=None, row_height=34):
        super().__init__(parent, fg_color="transparent")
        self.headers = headers
        self.on_select = on_select
        self.badge_column = badge_column
        self.row_height = row_height
        self.rows = []
        self.header_labels = []

        for column, weight in enumerate(weights or [1] * len(headers)):
            self.grid_columnconfigure(column, weight=weight, uniform="column")
        for column, header in enumerate(headers):
            label = ctk.CTkLabel(self, text=header, font=font(11), text_color=MUTED, fg_color=TABLE_HEAD, anchor="w", height=36, padx=12)
            label.grid(row=0, column=column, sticky="ew")
            if on_sort:
                label.configure(cursor="hand2")
                label.bind("<Button-1>", lambda event, c=column: on_sort(c))
            self.header_labels.append(label)

    def set_rows(self, rows, selected_index=None):
        for widgets in self.rows:
            for widget in widgets:
                widget.destroy()
        self.rows = [
            [self.create_cell(row_index, column, cell) for column, cell in enumerate(row)]
            for row_index, row in enumerate(rows)
        ]
        self.select(selected_index)

    def create_cell(self, row_index, column, cell):
        text, tone = cell if isinstance(cell, tuple) else (str(cell), None)
        if column == self.badge_column and tone:
            widget = ctk.CTkFrame(self, width=10, height=self.row_height, corner_radius=0)
            create_badge(widget, text, tone).place(x=12, rely=0.5, anchor="w")
        else:
            color = TONES[tone][0] if tone else TEXT
            widget = ctk.CTkLabel(self, text=text, font=font(12), text_color=color, anchor="w", height=self.row_height, padx=12, corner_radius=0)
        widget.grid(row=row_index + 1, column=column, sticky="nsew")

        if self.on_select:
            for target in (widget, *widget.winfo_children()):
                target.bind("<Button-1>", lambda event, i=row_index: self.on_select(i))
        return widget

    def select(self, index):
        for row_index, widgets in enumerate(self.rows):
            color = SELECTED_ROW if row_index == index else "transparent"
            for widget in widgets:
                widget.configure(fg_color=color)


class FilterBar(ctk.CTkFrame):
    """The filter row used by the Dashboard and Records tabs. Each tab adds its own buttons to button_area."""

    MEDIA_OPTIONS = ["All media", "Image", "Video"]

    def __init__(self, parent, with_keyword=False):
        super().__init__(parent, fg_color=CARD, corner_radius=12)
        self.risk_options = ["All levels"] + [rule["level"] for rule in database.RISK_RULES]
        self.keyword = self.add_entry("Keyword", "Search file name", 240) if with_keyword else None
        self.date_from_picker = self.add_date_picker("Date from")
        self.date_to_picker = self.add_date_picker("Date to")
        self.media = self.add_option("Media type", self.MEDIA_OPTIONS)
        self.risk = self.add_option("Risk level", self.risk_options)
        self.button_area = ctk.CTkFrame(self, fg_color="transparent")
        self.button_area.pack(side="left", anchor="s", padx=(24, 0), pady=(0, 18))

    def add_date_picker(self, caption):
        date_picker = CTkDatePicker(self.add_field(caption), placeholder_text="dd/mm/yyyy")
        # Dates can only be picked from the calendar, so nobody can type an invalid one.
        date_picker.set_allow_manual_input(False)
        date_picker.pack()
        return date_picker

    def add_field(self, caption):
        field = ctk.CTkFrame(self, fg_color="transparent")
        field.pack(side="left", padx=(20, 0), pady=(14, 18))
        create_label(field, caption, 11).pack(anchor="w")
        return field

    def add_entry(self, caption, placeholder, width):
        entry = create_entry(self.add_field(caption), placeholder, width=width)
        entry.pack()
        return entry

    def add_option(self, caption, values):
        option = ctk.CTkOptionMenu(
            self.add_field(caption), values=values, width=150, height=38, corner_radius=8, font=font(12),
            fg_color=INPUT_BG, button_color=INPUT_BG, button_hover_color=SECONDARY,
            dropdown_fg_color=CARD, dropdown_hover_color=SECONDARY, text_color=TEXT,
        )
        option.pack()
        return option

    def get_filters(self):
        """Returns (filters, None), or (None, error message) when an input is wrong."""
        keyword = self.keyword.get().strip() if self.keyword else ""
        if len(keyword) > 100:
            return None, "Record keywords are limited to 100 characters."
        try:
            date_from = parse_date(self.date_from_picker.get_date())
            date_to = parse_date(self.date_to_picker.get_date())
        except ValueError:
            return None, "Pick valid dates, for example 01/12/2026."
        if date_from and date_to and date_from > date_to:
            return None, "The start date cannot be after the end date."
        filters = {"keyword": keyword, "date_from": date_from, "date_to": date_to,
                   "media": self.media.get(), "risk": self.risk.get()}
        return filters, None

    def reset(self):
        if self.keyword:
            self.keyword.delete(0, "end")
        for date_picker in (self.date_from_picker, self.date_to_picker):
            clear_date_picker(date_picker)
        self.media.set(self.MEDIA_OPTIONS[0])
        self.risk.set(self.risk_options[0])


class Dialog(ctk.CTkToplevel):
    """A small pop-up form. validate(values) returns an error message, or None if everything is fine."""

    def __init__(self, parent, title, message="", fields=(), validate=None,
                 confirm_text="Save", confirm_style="primary", multiline=False, secret_fields=(), option_fields=None,
                 placeholders=None, footnote="", char_limit=None, on_option_change=None):
        # secret_fields: the numbers (0, 1, 2...) of the fields whose typing is hidden, e.g. passwords.
        # option_fields: {field number: [choices]} for fields picked from a drop-down, e.g. {1: ["Admin", "Operator"]}.
        # placeholders: {field number: grey hint shown while the box is empty}.
        # footnote: a small line under the last field.
        # char_limit: for the multi-line box, a live "0 / 200" counter; Save is disabled while the text is too long.
        # on_option_change(dialog, choice): called when a drop-down changes, e.g. to change a caption.
        option_fields = option_fields or {}
        placeholders = placeholders or {}
        self.char_limit = char_limit
        self.captions = []
        super().__init__(parent, fg_color=CARD)
        self.title(title)
        self.resizable(False, False)
        self.result = None
        self.validate = validate
        self.inputs = []
        self.secret_fields = secret_fields

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=28, pady=24)
        create_label(body, title, 18, "bold", TEXT).pack(anchor="w")
        if message:
            create_label(body, message, 12, wraplength=380, justify="left").pack(anchor="w", pady=(6, 0))

        self.counter_lbl = None
        for number, (caption, value) in enumerate(fields):
            caption_lbl = create_label(body, caption, 11)
            caption_lbl.pack(anchor="w", pady=(14, 4))
            self.captions.append(caption_lbl)
            if number in option_fields:
                command = (lambda choice: on_option_change(self, choice)) if on_option_change else None
                box = ctk.CTkOptionMenu(
                    body, values=list(option_fields[number]), width=380, height=38, corner_radius=8, font=font(12),
                    fg_color=INPUT_BG, button_color=INPUT_BG, button_hover_color=SECONDARY,
                    dropdown_fg_color=CARD, dropdown_hover_color=SECONDARY, text_color=TEXT,
                    dropdown_text_color=TEXT, dropdown_font=font(12), command=command)
                box.set(value)
            elif multiline and number not in secret_fields:
                box = ctk.CTkTextbox(body, width=380, height=130, fg_color=INPUT_BG, border_color=BORDER,
                                     border_width=1, text_color=TEXT, font=font(12), wrap="word")
                box.insert("1.0", value)
            else:
                box = create_entry(body, placeholders.get(number, ""), width=380,
                                   **({"show": "*"} if number in secret_fields else {}))
                if value:  # inserting, even "", would hide the grey hint
                    box.insert(0, value)
            box.pack(fill="x")
            self.inputs.append(box)
            if isinstance(box, ctk.CTkTextbox) and char_limit:
                self.counter_lbl = create_label(body, "", 11)
                self.counter_lbl.pack(anchor="e", pady=(4, 0))
                # Count after every key, and after paste or cut, which change the text without a key of their own.
                for event in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
                    box.bind(event, lambda e: self.after_idle(self.update_counter), add="+")

        if footnote:
            create_label(body, footnote, 11, wraplength=380, justify="left").pack(anchor="w", pady=(12, 0))

        self.error_lbl = create_label(body, "", 11, color=TONES["red"][0], wraplength=380, justify="left")
        self.error_lbl.pack(anchor="w", pady=(10, 0))

        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(fill="x", pady=(10, 0))
        self.confirm_btn = create_button(buttons, confirm_text, self.confirm, confirm_style, width=130)
        self.confirm_btn.pack(side="right")
        create_button(buttons, "Cancel", self.destroy, "secondary", width=110).pack(side="right", padx=10)

        self.bind("<Escape>", lambda event: self.destroy())
        self.update_counter()
        self.transient(parent.winfo_toplevel())
        # Wait a moment before locking focus to the pop-up. Doing it too early fails on some systems.
        self.after(100, self.grab_set)

    def update_counter(self):
        if self.counter_lbl is None:
            return
        box = next(box for box in self.inputs if isinstance(box, ctk.CTkTextbox))
        length = len(box.get("1.0", "end").strip())
        too_long = length > self.char_limit
        self.counter_lbl.configure(text=f"{length} / {self.char_limit}" + ("  –  too long" if too_long else ""),
                                   text_color=TONES["red"][0] if too_long else MUTED)
        self.confirm_btn.configure(state="disabled" if too_long else "normal")

    def get_values(self):
        # Passwords are kept exactly as typed; other fields have spaces trimmed from the ends.
        return [box.get("1.0", "end").strip() if isinstance(box, ctk.CTkTextbox)
                else box.get() if number in self.secret_fields or isinstance(box, ctk.CTkOptionMenu)
                else box.get().strip()
                for number, box in enumerate(self.inputs)]

    def confirm(self):
        values = self.get_values()
        error = self.validate(values) if self.validate else None
        if error:
            self.error_lbl.configure(text=error)
            return
        self.result = values
        self.destroy()


def ask_dialog(parent, **options):
    """Shows the pop-up and waits. Returns what was typed, or None if it was cancelled."""
    dialog = Dialog(parent, **options)
    dialog.wait_window()
    return dialog.result


def ask_confirm(parent, title, message, confirm_text="Delete"):
    return ask_dialog(parent, title=title, message=message, confirm_text=confirm_text, confirm_style="danger") is not None
