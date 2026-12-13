import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import config, db, services
from . import theme


class LoginFrame(ttk.Frame):
    """Écran de connexion : visuel à gauche, formulaire à droite."""

    def __init__(self, parent, app, message=None):
        super().__init__(parent)
        self.app = app

        # ---------- colonne gauche : visuel B-Graphic Studio
        left = tk.Frame(self, bg="white", width=620)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        theme.Stripe(left, height=8, bg="white").pack(fill="x", side="top")
        theme.Stripe(left, height=8, bg="white").pack(fill="x", side="bottom")
        self.visual = theme.banner_image("studio", width=590)
        tk.Label(left, image=self.visual, bg="white", bd=0).place(relx=.5, rely=.5, anchor="center")

        # ---------- colonne droite : connexion
        right = tk.Frame(self, bg=theme.BG)
        right.pack(side="left", fill="both", expand=True)
        card = tk.Frame(right, bg="white", highlightbackground=theme.BORDER,
                        highlightthickness=1, padx=38, pady=32)
        card.place(relx=.5, rely=.46, anchor="center")
        tk.Label(card, text="Bienvenue", bg="white", fg=theme.DARK,
                 font=("Segoe UI Black", 26)).pack(anchor="w")
        tk.Label(card, text="Connectez-vous pour accéder à votre espace", bg="white",
                 fg=theme.MUTED, font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 12))
        if message:
            tk.Label(card, text=message, bg="#FDECEA", fg=theme.RED_DARK, wraplength=380,
                     font=("Segoe UI", 10, "bold"), padx=10, pady=8, justify="left").pack(
                fill="x", pady=(0, 10))

        # sélecteur Directeur / Personnel
        tabs = tk.Frame(card, bg="white")
        tabs.pack(fill="x", pady=(0, 14))
        self.tab_lbls = {}
        for key, text in (("admin", "👑  Directeur"), ("staff", "👥  Secrétariat / Production")):
            lbl = tk.Label(tabs, text=text, font=("Segoe UI Black", 11), padx=16, pady=9,
                           cursor="hand2", highlightthickness=1)
            lbl.pack(side="left", padx=(0, 8))
            lbl.bind("<Button-1>", lambda e, k=key: self.switch(k))
            self.tab_lbls[key] = lbl

        self.forms = {}
        # --- Directeur
        d = tk.Frame(card, bg="white")
        tk.Label(d, text="Adresse e-mail", bg="white", font=("Segoe UI Black", 10)).pack(anchor="w")
        self.email = ttk.Entry(d, width=40)
        self.email.pack(fill="x", pady=(3, 10))
        tk.Label(d, text="Mot de passe", bg="white", font=("Segoe UI Black", 10)).pack(anchor="w")
        self.password = ttk.Entry(d, show="•")
        self.password.pack(fill="x", pady=(3, 14))
        ttk.Button(d, text="SE CONNECTER", style="Accent.TButton",
                   command=self.login_admin).pack(fill="x")
        self.password.bind("<Return>", lambda e: self.login_admin())
        self.email.bind("<Return>", lambda e: self.password.focus())
        self.forms["admin"] = d

        # --- Personnel
        s = tk.Frame(card, bg="white")
        tk.Label(s, text="Code d'accès (5 caractères)", bg="white",
                 font=("Segoe UI Black", 10)).pack(anchor="w")
        self.code_var = tk.StringVar()
        self.code_var.trace_add("write", self._upper)
        self.code = ttk.Entry(s, textvariable=self.code_var, font=("Consolas", 26, "bold"),
                              justify="center", width=8)
        self.code.pack(pady=(8, 16))
        ttk.Button(s, text="SE CONNECTER", style="Accent.TButton",
                   command=self.login_staff).pack(fill="x")
        self.code.bind("<Return>", lambda e: self.login_staff())
        self.forms["staff"] = s
        self.switch("admin")

        foot = tk.Frame(right, bg=theme.BG)
        foot.pack(side="bottom", fill="x", pady=10, padx=14)
        self.folder_lbl = ttk.Label(foot, style="Muted.TLabel",
                                    text="Données : " + config.data_dir())
        self.folder_lbl.pack(side="left")
        ttk.Button(foot, text="Dossier de données (réseau)…",
                   command=self.change_folder).pack(side="right")

    def switch(self, key):
        for k, lbl in self.tab_lbls.items():
            on = k == key
            lbl.config(bg=theme.RED if on else "white", fg="white" if on else theme.DARK,
                       highlightbackground=theme.RED if on else theme.BORDER)
            if on:
                self.forms[k].pack(fill="x")
            else:
                self.forms[k].pack_forget()
        (self.email if key == "admin" else self.code).focus()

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
