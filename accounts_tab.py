"""Summary > Accounts (Admins only) and the My profile pop-up (everyone). FR12, BR8, BR16."""
import customtkinter as ctk

import database
from database import ADMIN, OPERATOR, ROLES
from widgets import (CARD, INPUT_BG, TEXT, MessageBanner, Table, ask_confirm, ask_dialog, create_button,
                     create_label)

ROLE_TONES = {ADMIN: "blue", OPERATOR: "neutral"}
DATABASE_DOWN = "Could not reach the database. Please try again later."


def run_account_change(change):
    """Runs a database change from a pop-up. Returns an error message to show in the pop-up, or None if it worked."""
    try:
        change()
    except database.AccountError as error:
        return str(error)
    except database.DatabaseError:
        return DATABASE_DOWN
    return None


def open_profile(parent, controller):
    """My profile: change your own username or password. Your current password is always required."""
    def save(values):
        username, current_password, new_password, confirm_password = values
        if not current_password:
            return "Enter your current password to save changes."
        try:
            error = database.validate_account(username, new_password, confirm_password, password_required=False,
                                              except_user_id=database.current_user_id)
        except database.DatabaseError:
            return DATABASE_DOWN
        return error or run_account_change(lambda: database.update_profile(current_password, username, new_password))

    values = ask_dialog(parent, title="My profile",
                        message="Update your username or change your password.",
                        fields=[("Username *", controller.current_user), ("Current password *", ""),
                                ("New password", ""), ("Confirm new password", "")],
                        placeholders={1: "Enter your current password", 2: "Enter a new password",
                                      3: "Re-enter the new password"},
                        footnote="Leave both new password fields blank to keep your current password.",
                        secret_fields=(1, 2, 3), validate=save, confirm_text="Save changes")
    if values is not None:
        controller.set_user(values[0], controller.current_role)


class AccountsTab(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.accounts = []
        self.selected = None

        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        card.pack(fill="x")
        create_label(card, "Administrator/Operator accounts", 18, "bold", TEXT).pack(anchor="w", padx=30, pady=(24, 12))

        toolbar = ctk.CTkFrame(card, fg_color="transparent")
        toolbar.pack(fill="x", padx=30)
        self.selected_lbl = create_label(toolbar, "", 12)
        self.selected_lbl.pack(side="left")
        self.delete_btn = create_button(toolbar, "Delete", self.delete_account, "danger", width=100)
        self.delete_btn.pack(side="right")
        self.role_btn = create_button(toolbar, "Make admin", self.change_role, "secondary", width=140)
        self.role_btn.pack(side="right", padx=10)
        self.edit_btn = create_button(toolbar, "Edit", self.edit_account, "secondary", width=90)
        self.edit_btn.pack(side="right")
        create_button(toolbar, "Add account", self.add_account, width=140).pack(side="right", padx=10)

        self.table = Table(card, ["Username", "Role", "Created"], weights=[3, 2, 2],
                           on_select=self.select, badge_column=1, row_height=44)
        self.table.pack(fill="x", padx=30, pady=(16, 0))

        self.message = MessageBanner(card, fill="x", padx=30, pady=(16, 0), after=self.table)
        for tip in ("ⓘ   You can't delete your own account.",
                    "ⓘ   Make operator is disabled when only one Admin is left."):
            create_label(card, tip, 12, fg_color=INPUT_BG, corner_radius=8, anchor="w", height=36, padx=14
                         ).pack(fill="x", padx=30, pady=(12, 0))
        ctk.CTkFrame(card, height=24, fg_color="transparent").pack()

    # --- Showing the list ---

    def refresh(self, keep_message=False):
        if not keep_message:
            self.message.hide()
        self.accounts = database.list_accounts()
        selected_id = self.selected["user_id"] if self.selected else database.current_user_id
        index = next((i for i, a in enumerate(self.accounts) if a["user_id"] == selected_id), 0)
        rows = [(account["username"] + ("  (you)" if self.is_me(account) else ""),
                 (account["role"], ROLE_TONES[account["role"]]),
                 f"{account['created_at']:%d %b %Y}") for account in self.accounts]
        self.table.set_rows(rows, index)
        self.select(index)

    def select(self, index):
        self.selected = self.accounts[index] if self.accounts else None
        self.table.select(index)
        self.update_buttons()

    def is_me(self, account):
        return account["user_id"] == database.current_user_id

    def update_buttons(self):
        account = self.selected
        if account is None:
            self.selected_lbl.configure(text="")
            return
        admins = sum(a["role"] == ADMIN for a in self.accounts)
        is_admin = account["role"] == ADMIN
        self.selected_lbl.configure(text=f"Selected: {account['username']}" + (" (you)" if self.is_me(account) else ""))
        self.role_btn.configure(text="Make operator" if is_admin else "Make admin",
                                state="disabled" if is_admin and admins <= 1 else "normal")
        self.delete_btn.configure(state="disabled" if self.is_me(account) else "normal")

    def done(self, text, tone="green"):
        """After a change: reload the list and show a message. If this user lost Admin rights, leave the tab."""
        if database.current_role != ADMIN:
            self.controller.set_user(self.controller.current_user, database.current_role)
            return
        self.refresh(keep_message=True)
        self.message.show(text, tone)

    def show_error(self, error):
        if database.current_role != ADMIN:  # another Admin made you an Operator while you were logged in
            self.controller.set_user(self.controller.current_user, database.current_role)
            return
        self.message.show(error)

    # --- Buttons ---

    def add_account(self):
        def save(values):
            username, role, password, confirm_password = values
            try:
                error = database.validate_account(username, password, confirm_password)
            except database.DatabaseError:
                return DATABASE_DOWN
            return error or run_account_change(lambda: database.add_account(username, password, role))

        values = ask_dialog(self, title="Add account",
                            message="Give the new user their username and temporary password. "
                                    "They can change the password in My profile after logging in.",
                            fields=[("Username *", ""), ("Role *", OPERATOR), ("Temporary password *", ""),
                                    ("Confirm password *", "")],
                            option_fields={1: ROLES}, secret_fields=(2, 3), validate=save, confirm_text="Create account")
        if values is not None:
            self.done(f"Account '{values[0]}' created as {values[1]}.")

    def edit_account(self):
        account = self.selected
        if account is None:
            return
        if self.is_me(account):  # your own account always goes through My profile, which asks for your password
            open_profile(self, self.controller)
            self.refresh()
            return

        def save(values):
            username, new_password, confirm_password = values
            try:
                error = database.validate_account(username, new_password, confirm_password, password_required=False,
                                                  except_user_id=account["user_id"])
            except database.DatabaseError:
                return DATABASE_DOWN
            return error or run_account_change(lambda: database.update_account(account["user_id"], username, new_password))

        values = ask_dialog(self, title="Edit account",
                            message="To change the role, use Make admin or Make operator. "
                                    "Leave both password fields blank to keep the current password.",
                            fields=[("Username *", account["username"]), ("New password", ""), ("Confirm new password", "")],
                            secret_fields=(1, 2), validate=save, confirm_text="Save changes")
        if values is not None:
            self.done("Account updated.")

    def change_role(self):
        account = self.selected
        if account is None:
            return
        if account["role"] == ADMIN:
            new_role, title = OPERATOR, "Make operator"
            text = f"Make '{account['username']}' an Operator? They will no longer manage accounts or edit risk rules."
        else:
            new_role, title = ADMIN, "Make admin"
            text = f"Make '{account['username']}' an Admin? Admins can manage accounts and edit risk rules."
        if ask_dialog(self, title=title, message=text, confirm_text="Confirm") is None:
            return
        error = run_account_change(lambda: database.change_role(account["user_id"], new_role))
        if error:
            self.show_error(error)
        else:
            self.done("Role changed.")

    def delete_account(self):
        account = self.selected
        if account is None or self.is_me(account):
            return
        if not ask_confirm(self, "Delete account",
                           f"Delete the account '{account['username']}'? Their notes and history are kept.",
                           "Delete account"):
            return
        error = run_account_change(lambda: database.delete_account(account["user_id"]))
        if error:
            self.show_error(error)
            return
        self.selected = None
        self.done(f"Account '{account['username']}' deleted.")
