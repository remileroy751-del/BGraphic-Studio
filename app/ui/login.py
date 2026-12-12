import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import config, db, services
from . import theme


class LoginFrame(ttk.Frame):
    def __init__(self, parent, app, message=None):
        super().__init__(parent)
        self.app = app
        card = ttk.Frame(self, style="Card.TFrame", padding=30)
        card.place(relx=0.5, rely=0.45, anchor="center")

        self.logo = theme.logo_image(340)
        ttk.Label(card, image=self.logo, style="Card.TLabel").pack(pady=(0, 6))
        ttk.Label(card, text="Gestion d'impression numérique grand format",
                  style="Card.TLabel", foreground="#666").pack(pady=(0, 14))
        if message:
            ttk.Label(card, text=message, style="Alert.TLabel", wraplength=340).pack(
                fill="x", pady=(0, 10))

        nb = ttk.Notebook(card)
        nb.pack(fill="x")

        # --- Directeur
        d = ttk.Frame(nb, padding=16, style="Card.TFrame")
        nb.add(d, text="Directeur")
        ttk.Label(d, text="Adresse e-mail", style="Card.TLabel").pack(anchor="w")
        self.email = ttk.Entry(d, width=38)
        self.email.pack(fill="x", pady=(2, 8))
        ttk.Label(d, text="Mot de passe", style="Card.TLabel").pack(anchor="w")
        self.password = ttk.Entry(d, show="•")
        self.password.pack(fill="x", pady=(2, 12))
        ttk.Button(d, text="Se connecter", style="Accent.TButton",
                   command=self.login_admin).pack(fill="x")
        self.password.bind("<Return>", lambda e: self.login_admin())
        self.email.bind("<Return>", lambda e: self.password.focus())

        # --- Personnel
        s = ttk.Frame(nb, padding=16, style="Card.TFrame")
        nb.add(s, text="Secrétariat / Production")
        ttk.Label(s, text="Code d'accès (5 caractères)", style="Card.TLabel").pack(anchor="w")
        self.code_var = tk.StringVar()
        self.code_var.trace_add("write", self._upper)
        self.code = ttk.Entry(s, textvariable=self.code_var, font=("Consolas", 20, "bold"),
                              justify="center", width=8)
        self.code.pack(pady=(6, 12))
        ttk.Button(s, text="Se connecter", style="Accent.TButton",
                   command=self.login_staff).pack(fill="x")
        self.code.bind("<Return>", lambda e: self.login_staff())

        foot = ttk.Frame(self)
        foot.pack(side="bottom", fill="x", pady=8, padx=12)
        self.folder_lbl = ttk.Label(foot, style="Muted.TLabel",
                                    text="Données : " + config.data_dir())
        self.folder_lbl.pack(side="left")
        ttk.Button(foot, text="Changer le dossier de données (réseau)…",
                   command=self.change_folder).pack(side="right")
        self.email.focus()

    def _upper(self, *_):
        v = "".join(ch for ch in self.code_var.get().upper() if ch.isalnum())[:5]
        if v != self.code_var.get():
            self.code_var.set(v)

    def login_admin(self):
        email = self.email.get().strip().lower()
        pw = self.password.get()
        try:
            if services.admin_needs_password(email):
                if not messagebox.askyesno(
                        "Première connexion",
                        "C'est votre première connexion.\nVoulez-vous créer votre mot "
                        "de passe maintenant ?"):
                    return
                p1 = simpledialog.askstring("Nouveau mot de passe",
                                            "Choisissez un mot de passe (8 caractères min.) :",
                                            show="•", parent=self)
                if not p1:
                    return
                p2 = simpledialog.askstring("Confirmation", "Confirmez le mot de passe :",
                                            show="•", parent=self)
                if p1 != p2:
                    messagebox.showerror("Erreur", "Les deux mots de passe sont différents.")
                    return
                services.set_admin_password(email, p1)
                pw = p1
            user = services.login_admin(email, pw)
        except services.ServiceError as e:
            messagebox.showerror("Connexion impossible", str(e))
            return
        self.app.on_login(user)

    def login_staff(self):
        try:
            user = services.login_staff(self.code_var.get())
        except services.ServiceError as e:
            messagebox.showerror("Connexion impossible", str(e))
            return
        self.app.on_login(user)

    def change_folder(self):
        path = filedialog.askdirectory(
            title="Dossier partagé contenant la base de données (identique sur tous les PC)")
        if not path:
            return
        config.set_option("data_dir", path)
        try:
            db.init_db()
        except Exception as exc:
            messagebox.showerror("Erreur", f"Dossier inutilisable : {exc}")
            return
        self.folder_lbl.config(text="Données : " + config.data_dir())
        messagebox.showinfo("Dossier modifié", "Le logiciel utilisera désormais ce dossier.")
