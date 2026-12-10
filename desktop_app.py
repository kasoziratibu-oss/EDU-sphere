import argparse
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from sqlalchemy import select

from school_app.database import get_session, init_db
from school_app.models import ClassRoom, School, Subject
from school_app.services.auth import authenticate, change_password, update_school_profile
from school_app.services.operations import (
    add_class,
    add_subject,
    delete_class,
    delete_subject,
    update_class,
    update_subject,
)
from school_app.services.school_logos import save_school_logo


WINDOW_TITLE = "Edusphere School management system"
ACADEMIC_ROLES = {"Headteacher", "Deputy Headteacher", "Director of Studies"}
SCHOOL_PROFILE_FIELDS = (
    ("name", "Official school name"),
    ("registration_number", "School registration number"),
    ("po_box", "P.O. Box"),
    ("uneb_center_number", "UNEB centre number"),
    ("school_type", "School type"),
    ("education_levels", "Education levels"),
    ("ownership", "Ownership"),
    ("address", "Physical address"),
    ("district", "District"),
    ("region", "Region"),
    ("phone", "School telephone"),
    ("email", "Official email"),
)


class EduSphereDesktopApp:
    def __init__(self):
        init_db()
        self.root = tk.Tk()
        self.root.title(WINDOW_TITLE)
        self.root.geometry("1180x760")
        self.root.minsize(940, 620)
        self.root.configure(bg="#f4f6fb")
        self.user = None
        self.body = None
        self.profile_school_id = None
        self.logo_file = None

        style = ttk.Style(self.root)
        style.configure("Treeview", rowheight=28)
        style.configure("TButton", padding=(10, 6))
        style.configure("Header.TLabel", font=("Segoe UI", 18, "bold"))
        self.show_login()

    def clear_window(self):
        for child in self.root.winfo_children():
            child.destroy()

    def show_login(self):
        self.clear_window()
        card = ttk.Frame(self.root, padding=32)
        card.place(relx=0.5, rely=0.45, anchor="center")
        ttk.Label(card, text=WINDOW_TITLE, style="Header.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        ttk.Label(card, text="Sign in with your existing EduSphere account.").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(0, 20)
        )
        ttk.Label(card, text="Username").grid(row=2, column=0, sticky="w", pady=5)
        ttk.Label(card, text="Password").grid(row=3, column=0, sticky="w", pady=5)
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()
        username = ttk.Entry(card, textvariable=self.username_var, width=34)
        password = ttk.Entry(card, textvariable=self.password_var, show="*", width=34)
        username.grid(row=2, column=1, sticky="ew", padx=(14, 0), pady=5)
        password.grid(row=3, column=1, sticky="ew", padx=(14, 0), pady=5)
        password.bind("<Return>", lambda _event: self.sign_in())
        ttk.Button(card, text="Sign in", command=self.sign_in).grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(18, 0)
        )
        username.focus_set()

    def sign_in(self):
        try:
            with get_session() as db:
                user = authenticate(db, self.username_var.get(), self.password_var.get())
        except Exception as exc:
            messagebox.showerror("Sign-in error", str(exc), parent=self.root)
            return
        if not user:
            messagebox.showerror(
                "Sign-in failed",
                "Check your username, password and school account status.",
                parent=self.root,
            )
            return
        self.user = user
        if user.get("must_change_password"):
            self.show_password_change()
        else:
            self.show_shell()

    def show_password_change(self):
        self.clear_window()
        card = ttk.Frame(self.root, padding=30)
        card.place(relx=0.5, rely=0.45, anchor="center")
        ttk.Label(
            card, text="Change your temporary password", style="Header.TLabel"
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 18))
        self.new_password_var = tk.StringVar()
        self.confirm_password_var = tk.StringVar()
        ttk.Label(card, text="New password").grid(row=1, column=0, sticky="w", pady=5)
        ttk.Entry(card, textvariable=self.new_password_var, show="*", width=34).grid(
            row=1, column=1, padx=(14, 0), pady=5
        )
        ttk.Label(card, text="Confirm password").grid(row=2, column=0, sticky="w", pady=5)
        ttk.Entry(card, textvariable=self.confirm_password_var, show="*", width=34).grid(
            row=2, column=1, padx=(14, 0), pady=5
        )
        ttk.Button(card, text="Update password", command=self.save_new_password).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(18, 0)
        )

    def save_new_password(self):
        password = self.new_password_var.get()
        if not password or password != self.confirm_password_var.get():
            messagebox.showerror("Password error", "Enter matching passwords.", parent=self.root)
            return
        try:
            with get_session() as db:
                change_password(db, self.user["id"], password)
        except Exception as exc:
            messagebox.showerror("Password error", str(exc), parent=self.root)
            return
        self.user["must_change_password"] = False
        self.notify("Changes have been saved.")
        self.show_shell()

    def navigation_items(self):
        role = self.user["role"]
        if role == "Platform Super Administrator":
            return ["Platform overview", "Schools & billing", "Platform audit", "Backup & settings"]
        if role == "Parent":
            return ["Family portal", "Reports", "Announcements"]
        if role == "Bursar":
            return ["Overview", "Students", "Fees", "Announcements"]
        if role == "Teacher":
            return ["Overview", "Marks", "Attendance", "Reports", "Announcements"]
        if role == "Class Teacher":
            return ["Overview", "Students", "Marks", "Attendance", "Reports", "Announcements"]
        if role == "Director of Studies":
            return [
                "Overview", "Academics", "Requirements", "Marks", "Attendance",
                "Reports", "Announcements", "Audit",
            ]
        if role == "Deputy Headteacher":
            return [
                "Overview", "Students", "Staff & Parents", "Academics",
                "Requirements", "Marks", "Attendance", "Reports", "Announcements", "Audit",
            ]
        return [
            "Overview", "Students", "Staff & Parents", "Academics", "Fees",
            "Requirements", "Marks", "Attendance", "Reports", "Announcements",
            "Audit", "Backup & settings",
        ]

    def show_shell(self):
        self.clear_window()
        top = ttk.Frame(self.root, padding=(18, 12))
        top.pack(fill="x")
        ttk.Label(top, text=WINDOW_TITLE, style="Header.TLabel").pack(side="left")
        ttk.Label(
            top,
            text=f"{self.user['full_name']}  |  {self.user['role']}",
        ).pack(side="right", padx=(0, 14))
        ttk.Button(top, text="Sign out", command=self.sign_out).pack(side="right")

        layout = ttk.Frame(self.root)
        layout.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        sidebar = ttk.Frame(layout, padding=10)
        sidebar.pack(side="left", fill="y")
        self.body = ttk.Frame(layout, padding=20)
        self.body.pack(side="left", fill="both", expand=True, padx=(12, 0))
        for page in self.navigation_items():
            ttk.Button(
                sidebar,
                text=page,
                command=lambda selected_page=page: self.show_page(selected_page),
                width=22,
            ).pack(fill="x", pady=3)
        self.show_page(self.navigation_items()[0])

    def sign_out(self):
        self.user = None
        self.show_login()

    def show_page(self, page):
        for child in self.body.winfo_children():
            child.destroy()
        if page == "Academics":
            self.render_academics()
        elif page == "Schools & billing":
            self.render_school_profiles()
        elif page in {"Overview", "Platform overview"}:
            self.render_overview()
        else:
            ttk.Label(
                self.body,
                text=page,
                style="Header.TLabel",
            ).pack(anchor="w", pady=(0, 12))
            ttk.Label(
                self.body,
                text=(
                    "This workflow is scheduled for a later native-desktop migration phase. "
                    "The existing Streamlit version remains available for the other workflows."
                ),
                wraplength=760,
            ).pack(anchor="w")

    def render_overview(self):
        ttk.Label(self.body, text="Welcome to EduSphere", style="Header.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        ttk.Label(
            self.body,
            text=f"Signed in as {self.user['full_name']} ({self.user['role']}).",
        ).pack(anchor="w")
        school_name = "Platform administration"
        if self.user.get("school_id"):
            with get_session() as db:
                school = db.get(School, self.user["school_id"])
                if school:
                    school_name = school.name
        ttk.Label(self.body, text=school_name).pack(anchor="w", pady=(4, 18))
        ttk.Label(
            self.body,
            text=(
                "Native migration phase 1 includes secure sign-in, academic class/subject "
                "maintenance, and platform school-profile editing. Other workflows will be "
                "migrated before the Streamlit interface is retired."
            ),
            wraplength=760,
        ).pack(anchor="w")

    def render_academics(self):
        if self.user["role"] not in ACADEMIC_ROLES:
            ttk.Label(
                self.body,
                text="Academic setup is available to school academic leaders.",
            ).pack(anchor="w")
            return
        ttk.Label(self.body, text="Academic setup", style="Header.TLabel").pack(
            anchor="w", pady=(0, 14)
        )
        notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        classes_tab = ttk.Frame(notebook, padding=14)
        subjects_tab = ttk.Frame(notebook, padding=14)
        notebook.add(classes_tab, text="Classes")
        notebook.add(subjects_tab, text="Subjects")
        self.build_class_editor(classes_tab)
        self.build_subject_editor(subjects_tab)

    def build_class_editor(self, parent):
        columns = ("name", "level")
        tree = ttk.Treeview(parent, columns=columns, show="headings", height=10)
        tree.heading("name", text="Class")
        tree.heading("level", text="Education level")
        tree.column("name", width=250)
        tree.column("level", width=260)
        tree.pack(fill="x", expand=False)
        name_var = tk.StringVar()
        level_var = tk.StringVar()
        selected_id = {"value": None}
        form = ttk.LabelFrame(parent, text="Class details", padding=12)
        form.pack(fill="x", pady=(14, 0))
        ttk.Label(form, text="Class name").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=name_var, width=36).grid(
            row=0, column=1, padx=10, pady=5, sticky="ew"
        )
        ttk.Label(form, text="Education level").grid(row=1, column=0, sticky="w")
        ttk.Combobox(
            form,
            textvariable=level_var,
            values=("Nursery", "Primary", "Lower Secondary", "Upper Secondary", "Other"),
            width=33,
        ).grid(row=1, column=1, padx=10, pady=5, sticky="ew")
        status = ttk.Label(form, text="")
        status.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def refresh():
            with get_session() as db:
                classes = list(db.scalars(
                    select(ClassRoom).where(
                        ClassRoom.school_id == self.user["school_id"]
                    ).order_by(ClassRoom.name)
                ).all())
            children = tree.get_children()
            if children:
                tree.delete(*children)
            for classroom in classes:
                tree.insert(
                    "",
                    "end",
                    iid=str(classroom.id),
                    values=(classroom.name, classroom.level or ""),
                )
            if selected_id["value"] and tree.exists(str(selected_id["value"])):
                tree.selection_set(str(selected_id["value"]))

        def select_class(_event=None):
            selection = tree.selection()
            if not selection:
                return
            selected_id["value"] = int(selection[0])
            name, level = tree.item(selection[0], "values")
            name_var.set(name)
            level_var.set(level)

        def clear_form():
            selected_id["value"] = None
            name_var.set("")
            level_var.set("")
            selection = tree.selection()
            if selection:
                tree.selection_remove(*selection)
            status.config(text="")

        def save():
            name = name_var.get().strip()
            if not name:
                messagebox.showerror("Class error", "Class name is required.", parent=self.root)
                return
            try:
                with get_session() as db:
                    if selected_id["value"]:
                        update_class(
                            db,
                            self.user["school_id"],
                            selected_id["value"],
                            name,
                            level_var.get(),
                            self.user["id"],
                        )
                    else:
                        add_class(
                            db,
                            self.user["school_id"],
                            name,
                            level_var.get() or None,
                        )
            except Exception as exc:
                messagebox.showerror("Could not save class", str(exc), parent=self.root)
                return
            status.config(text="Changes have been saved.")
            clear_form()
            refresh()
            status.config(text="Changes have been saved.")

        def remove():
            if not selected_id["value"]:
                messagebox.showinfo("Select a class", "Choose a class to delete.", parent=self.root)
                return
            if not messagebox.askyesno(
                "Confirm class deletion",
                "Delete this class? Classes with streams, students or linked records cannot be deleted.",
                parent=self.root,
            ):
                return
            try:
                with get_session() as db:
                    delete_class(
                        db,
                        self.user["school_id"],
                        selected_id["value"],
                        self.user["id"],
                    )
            except Exception as exc:
                messagebox.showerror("Could not delete class", str(exc), parent=self.root)
                return
            clear_form()
            refresh()
            status.config(text="Changes have been saved.")

        tree.bind("<<TreeviewSelect>>", select_class)
        buttons = ttk.Frame(form)
        buttons.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(buttons, text="New class", command=clear_form).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Save class", command=save).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Delete class", command=remove).pack(side="left")
        form.columnconfigure(1, weight=1)
        refresh()

    def build_subject_editor(self, parent):
        columns = ("code", "name", "active")
        tree = ttk.Treeview(parent, columns=columns, show="headings", height=10)
        for column, heading, width in (
            ("code", "Code", 140),
            ("name", "Subject", 300),
            ("active", "Active", 100),
        ):
            tree.heading(column, text=heading)
            tree.column(column, width=width)
        tree.pack(fill="x")
        name_var = tk.StringVar()
        code_var = tk.StringVar()
        selected_id = {"value": None}
        form = ttk.LabelFrame(parent, text="Subject details", padding=12)
        form.pack(fill="x", pady=(14, 0))
        ttk.Label(form, text="Subject name").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=name_var, width=36).grid(
            row=0, column=1, padx=10, pady=5, sticky="ew"
        )
        ttk.Label(form, text="Subject code").grid(row=1, column=0, sticky="w")
        ttk.Entry(form, textvariable=code_var, width=36).grid(
            row=1, column=1, padx=10, pady=5, sticky="ew"
        )
        status = ttk.Label(form, text="")
        status.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def refresh():
            with get_session() as db:
                subjects = list(db.scalars(
                    select(Subject).where(
                        Subject.school_id == self.user["school_id"]
                    ).order_by(Subject.name)
                ).all())
            children = tree.get_children()
            if children:
                tree.delete(*children)
            for subject in subjects:
                tree.insert(
                    "",
                    "end",
                    iid=str(subject.id),
                    values=(subject.code, subject.name, "Yes" if subject.active else "No"),
                )
            if selected_id["value"] and tree.exists(str(selected_id["value"])):
                tree.selection_set(str(selected_id["value"]))

        def select_subject(_event=None):
            selection = tree.selection()
            if not selection:
                return
            selected_id["value"] = int(selection[0])
            code, name, _active = tree.item(selection[0], "values")
            name_var.set(name)
            code_var.set(code)

        def clear_form():
            selected_id["value"] = None
            name_var.set("")
            code_var.set("")
            selection = tree.selection()
            if selection:
                tree.selection_remove(*selection)
            status.config(text="")

        def save():
            name = name_var.get().strip()
            code = code_var.get().strip()
            if not name or not code:
                messagebox.showerror(
                    "Subject error",
                    "Subject name and code are required.",
                    parent=self.root,
                )
                return
            try:
                with get_session() as db:
                    if selected_id["value"]:
                        update_subject(
                            db,
                            self.user["school_id"],
                            selected_id["value"],
                            name,
                            code,
                            self.user["id"],
                        )
                    else:
                        add_subject(db, self.user["school_id"], name, code)
            except Exception as exc:
                messagebox.showerror("Could not save subject", str(exc), parent=self.root)
                return
            clear_form()
            refresh()
            status.config(text="Changes have been saved.")

        def remove():
            if not selected_id["value"]:
                messagebox.showinfo("Select a subject", "Choose a subject to delete.", parent=self.root)
                return
            if not messagebox.askyesno(
                "Confirm subject deletion",
                "This permanently deletes the subject, its teaching assignments, student "
                "subject selections, marks, marksheets, correction requests and comments. Continue?",
                parent=self.root,
            ):
                return
            try:
                with get_session() as db:
                    delete_subject(
                        db,
                        self.user["school_id"],
                        selected_id["value"],
                        self.user["id"],
                    )
            except Exception as exc:
                messagebox.showerror("Could not delete subject", str(exc), parent=self.root)
                return
            clear_form()
            refresh()
            status.config(text="Changes have been saved.")

        tree.bind("<<TreeviewSelect>>", select_subject)
        buttons = ttk.Frame(form)
        buttons.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(buttons, text="New subject", command=clear_form).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Save subject", command=save).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Delete subject", command=remove).pack(side="left")
        form.columnconfigure(1, weight=1)
        refresh()

    def render_school_profiles(self):
        if self.user["role"] != "Platform Super Administrator":
            ttk.Label(
                self.body,
                text="Only the Platform Super Administrator can edit school profiles.",
            ).pack(anchor="w")
            return
        ttk.Label(self.body, text="Registered school details", style="Header.TLabel").pack(
            anchor="w", pady=(0, 12)
        )
        with get_session() as db:
            schools = list(db.scalars(select(School).order_by(School.name)).all())
        if not schools:
            ttk.Label(self.body, text="No registered schools are available.").pack(anchor="w")
            return
        labels = {f"{school.name} (ID {school.id})": school.id for school in schools}
        school_choice = tk.StringVar(value=next(iter(labels)))
        selector = ttk.Combobox(
            self.body,
            textvariable=school_choice,
            values=list(labels),
            state="readonly",
            width=52,
        )
        selector.pack(anchor="w", pady=(0, 12))
        form = ttk.Frame(self.body)
        form.pack(fill="x")
        self.profile_vars = {}
        for index, (field, label) in enumerate(SCHOOL_PROFILE_FIELDS):
            column = index % 2
            row = index // 2
            field_frame = ttk.Frame(form, padding=(0, 4, 18, 4))
            field_frame.grid(row=row, column=column, sticky="ew")
            ttk.Label(field_frame, text=label).pack(anchor="w")
            value = tk.StringVar()
            ttk.Entry(field_frame, textvariable=value, width=38).pack(fill="x", pady=(3, 0))
            self.profile_vars[field] = value
        form.columnconfigure(0, weight=1)
        form.columnconfigure(1, weight=1)
        logo_label = ttk.Label(self.body, text="No new school badge selected.")
        logo_label.pack(anchor="w", pady=(12, 4))
        status = ttk.Label(self.body, text="")
        status.pack(anchor="w", pady=(10, 0))

        def load_selected(_event=None):
            school_id = labels.get(school_choice.get())
            if school_id is None:
                return
            self.profile_school_id = school_id
            self.logo_file = None
            with get_session() as db:
                school = db.get(School, school_id)
                if not school:
                    return
                for field, _label in SCHOOL_PROFILE_FIELDS:
                    self.profile_vars[field].set(getattr(school, field) or "")
            logo_label.config(text="No new school badge selected.")
            status.config(text="")

        def choose_logo():
            filename = filedialog.askopenfilename(
                parent=self.root,
                title="Choose school badge",
                filetypes=[("School logo", "*.png *.jpg *.jpeg")],
            )
            if filename:
                self.logo_file = Path(filename)
                logo_label.config(text=self.logo_file.name)

        def save_profile():
            if self.profile_school_id is None:
                return
            saved_logo = None
            try:
                values = {
                    field: variable.get().strip()
                    for field, variable in self.profile_vars.items()
                }
                if self.logo_file:
                    relative_logo, saved_logo = save_school_logo(self.logo_file.read_bytes())
                    values["logo_path"] = relative_logo
                with get_session() as db:
                    update_school_profile(
                        db,
                        self.profile_school_id,
                        values,
                        self.user["id"],
                    )
            except Exception as exc:
                if saved_logo and saved_logo.exists():
                    saved_logo.unlink()
                messagebox.showerror("Could not save school details", str(exc), parent=self.root)
                return
            old_label = school_choice.get()
            updated_label = f"{values['name']} (ID {self.profile_school_id})"
            if old_label != updated_label:
                labels.pop(old_label, None)
                labels[updated_label] = self.profile_school_id
                selector.configure(values=list(labels))
                school_choice.set(updated_label)
            self.logo_file = None
            logo_label.config(text="School details saved.")
            status.config(text="Changes have been saved.")

        selector.bind("<<ComboboxSelected>>", load_selected)
        actions = ttk.Frame(self.body)
        actions.pack(anchor="w", pady=(12, 0))
        ttk.Button(actions, text="Choose badge/logo", command=choose_logo).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Save school details", command=save_profile).pack(side="left")
        load_selected()

    def notify(self, message):
        messagebox.showinfo("EduSphere", message, parent=self.root)

    def run(self):
        self.root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=WINDOW_TITLE)
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Create the native login window and exit (for automated launch checks).",
    )
    args = parser.parse_args()
    app = EduSphereDesktopApp()
    if args.smoke_test:
        app.root.withdraw()
        app.root.update_idletasks()
        app.root.destroy()
        return
    app.run()


if __name__ == "__main__":
    main()
