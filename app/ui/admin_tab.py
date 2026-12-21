import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import config, db, services
from . import theme


class FieldsDialog(tk.Toplevel):
    """Petite fenêtre de saisie (1 à 3 champs)."""

    def __init__(self, parent, title, intro, fields, ok_text="Valider"):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=theme.BG)
        self.transient(parent.winfo_toplevel())
        self.result = None
        self.entries = []
        frame = ttk.Frame(self, padding=22)
        frame.pack()
        ttk.Label(frame, text=intro, style="H2.TLabel", wraplength=400).pack(anchor="w", pady=(0, 12))
        for label, initial in fields:
            ttk.Label(frame, text=label).pack(anchor="w")
            e = ttk.Entry(frame, width=42)
            e.insert(0, initial)
            e.pack(fill="x", pady=(2, 10))
            self.entries.append(e)
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text=ok_text, style="Accent.TButton", command=self._ok).pack(side="right")
        ttk.Button(row, text="Annuler", command=self.destroy).pack(side="right", padx=8)
        self.entries[0].focus()
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.wait_window()

    def _ok(self):
        self.result = [e.get() for e in self.entries]
        self.destroy()


def ask_fields(parent, title, intro, fields, ok_text="Valider"):
    return FieldsDialog(parent, title, intro, fields, ok_text).result


def choose_data_folder(widget) -> None:
    """Choisit le dossier (partagé en réseau) qui contient la base de données."""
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
    messagebox.showinfo("Dossier modifié",
                        "Le logiciel utilisera désormais ce dossier.\n"
                        "Fermez puis rouvrez le logiciel pour appliquer partout.")


class MaterialDialog(tk.Toplevel):
    """Nouveau support d'impression (directeur) : type, unité, prix unitaire, quantité initiale."""

    TYPES = ("Au mètre carré (rouleau, stock en mètres)", "À l'unité (sheet, pièce… stock en unités)")

    def __init__(self, parent, admin):
        super().__init__(parent)
        self.admin, self.result = admin, False
        self.title("Ajouter un support")
        self.configure(bg=theme.BG)
        self.transient(parent.winfo_toplevel())
        f = ttk.Frame(self, padding=22)
        f.pack()
        ttk.Label(f, text="Nouveau support d'impression", style="H2.TLabel").pack(anchor="w", pady=(0, 10))
        self.vars = {}

        def row(label, key, default=""):
            ttk.Label(f, text=label).pack(anchor="w")
            e = ttk.Entry(f, width=44)
            e.insert(0, default)
            e.pack(fill="x", pady=(2, 8))
            self.vars[key] = e

        row("Nom du support *", "name")
        ttk.Label(f, text="Type de support *").pack(anchor="w")
        self.kind = ttk.Combobox(f, state="readonly", values=self.TYPES, width=42)
        self.kind.current(0)
        self.kind.pack(fill="x", pady=(2, 8))
        row("Nom de l'unité (ex : sheet, pièce, carte) — pour les supports à l'unité", "unit", "unité")
        row("Prix unitaire (FCFA par m² ou par unité) *", "price")
        row("Largeur du rouleau en mètres (supports au m²)", "width", "1.6")
        row("Quantité initiale en stock (mètres ou unités)", "initial", "0")
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(6, 0))
        ttk.Button(b, text="Ajouter le support", style="Accent.TButton", command=self._ok).pack(side="right")
        ttk.Button(b, text="Annuler", command=self.destroy).pack(side="right", padx=8)
        self.vars["name"].focus()
        self.grab_set()
        self.wait_window()

    def _ok(self):
        try:
            kind = "roll" if self.kind.current() == 0 else "sheet"
            services.add_material(
                self.admin, self.vars["name"].get(), kind, self.vars["unit"].get(),
                theme.parse_float(self.vars["price"].get()),
                theme.parse_float(self.vars["width"].get() or "1.6"),
                theme.parse_float(self.vars["initial"].get() or "0"))
        except ValueError:
            messagebox.showwarning("Support", "Saisissez des nombres valides (prix, largeur, quantité).", parent=self)
            return
        except services.ServiceError as e:
            messagebox.showwarning("Support", str(e), parent=self)
            return
        self.result = True
        self.destroy()


# ====================================================== Utilisateurs & accès
class UsersPanel(ttk.Frame):
    ROLE_LBL = {"admin": "Directeur", "secretary": "Secrétariat", "production": "Production"}

    def __init__(self, parent, admin):
        super().__init__(parent)
        self.admin = admin

        # ---- création d'un code d'accès
        box = ttk.LabelFrame(self, text="  CRÉER UN CODE D'ACCÈS  ", padding=12)
        box.pack(fill="x")
        ttk.Label(box, text="Prénom de l'utilisateur").grid(row=0, column=0, sticky="w")
        ttk.Label(box, text="Poste").grid(row=0, column=1, sticky="w", padx=10)
        self.name = ttk.Entry(box, width=26)
        self.name.grid(row=1, column=0, pady=3)
        self.role = ttk.Combobox(box, state="readonly", width=16,
                                 values=["Secrétariat", "Production"])
        self.role.current(0)
        self.role.grid(row=1, column=1, padx=10)
        self.gen_btn = ttk.Button(box, text="⚡ Générer le code", style="Accent.TButton",
                                  command=self.generate)
        self.gen_btn.grid(row=1, column=2, padx=6)
        self.last = tk.StringVar(value="—")
        tk.Label(box, textvariable=self.last, font=("Consolas", 22, "bold"), fg=theme.RED,
                 bg=theme.BG, width=8).grid(row=1, column=3, padx=10)
        ttk.Button(box, text="Copier", style="Blue.TButton",
                   command=lambda: self.last.get() != "—" and theme.copy_text(self, self.last.get())
                   ).grid(row=1, column=4)
        self.counters = ttk.Label(box, style="Muted.TLabel")
        self.counters.grid(row=2, column=0, columnspan=5, sticky="w", pady=(6, 0))
        self.name.bind("<Return>", lambda e: self.generate())

        # ---- liste des utilisateurs
        ttk.Label(self, text="Utilisateurs — cliquez sur un nom pour voir les actions",
                  style="H2.TLabel").pack(anchor="w", pady=(14, 6))
        cols = ("name", "role", "code", "state", "machine", "login", "access")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse", height=7)
        for c, h, w in (("name", "Nom", 150), ("role", "Poste", 110), ("code", "Code", 90),
                        ("state", "État", 110), ("machine", "Ordinateur", 140),
                        ("login", "Connecté depuis", 160), ("access", "Accès", 110)):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center")
        self.tree.tag_configure("online", foreground=theme.GREEN)
        self.tree.tag_configure("blocked", foreground=theme.RED)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._update_actions())

        # ---- actions (visibles après un clic sur un utilisateur)
        self.actions = tk.Frame(self, bg=theme.CARD, highlightbackground=theme.BORDER,
                                highlightthickness=1, padx=14, pady=10)
        self.sel_lbl = tk.Label(self.actions, bg=theme.CARD, fg=theme.DARK,
                                font=("Segoe UI Semibold", 12))
        self.sel_lbl.pack(side="left", padx=(0, 16))
        self.btn_copy = ttk.Button(self.actions, text="Copier le code", command=self.copy_code)
        self.btn_copy.pack(side="left", padx=4)
        self.btn_reset = ttk.Button(self.actions, text="🔑 Initialiser le code",
                                    style="Blue.TButton", command=self.reset_code)
        self.btn_reset.pack(side="left", padx=4)
        self.btn_lock = ttk.Button(self.actions, text="🔒 Verrouiller accès",
                                   style="Orange.TButton", command=self.toggle_lock)
        self.btn_lock.pack(side="left", padx=4)
        self.btn_revoke = ttk.Button(self.actions, text="🗑 Révoquer et supprimer",
                                     style="Accent.TButton", command=self.revoke)
        self.btn_revoke.pack(side="left", padx=4)
        self.rows = {}
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.rows = {u["id"]: u for u in services.users_overview()}
        for u in self.rows.values():
            allowed = bool(u["access_allowed"])
            tag = "online" if u["online"] else ("blocked" if not allowed else "")
            self.tree.insert("", "end", iid=str(u["id"]), tags=(tag,), values=(
                u["name"], self.ROLE_LBL[u["role"]], u["code"] or "—",
                "● En ligne" if u["online"] else "Hors ligne", u["machine"] or "—",
                services.fmt_local(u["login_at"]) if u["online"] else "—",
                "Autorisé" if allowed else "VERROUILLÉ"))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        n1, n2 = services.count_codes("secretary"), services.count_codes("production")
        mx = config.MAX_CODES_PER_ROLE
        self.counters.config(text=f"Secrétariat : {n1}/{mx} codes actifs   •   "
                                  f"Production : {n2}/{mx} codes actifs")
        self._update_actions()

    def _selected(self):
        sel = self.tree.selection()
        return self.rows.get(int(sel[0])) if sel else None

    def _update_actions(self):
        u = self._selected()
        if not u:
            self.actions.pack_forget()
            return
        self.actions.pack(fill="x", pady=(10, 0))
        if u["role"] == "admin":
            self.sel_lbl.config(text=f"👤 {u['name']} (Directeur)")
            for b in (self.btn_copy, self.btn_reset, self.btn_lock, self.btn_revoke):
                b.state(["disabled"])
            return
        self.sel_lbl.config(text=f"👤 {u['name']}  •  {u['code']}")
        for b in (self.btn_copy, self.btn_reset, self.btn_lock, self.btn_revoke):
            b.state(["!disabled"])
        if u["access_allowed"]:
            self.btn_lock.config(text="🔒 Verrouiller accès", style="Orange.TButton")
        else:
            self.btn_lock.config(text="✔ Autoriser accès", style="Green.TButton")

    # ------------------------------------------------------------------ actions
    def generate(self):
        role = "secretary" if self.role.get() == "Secrétariat" else "production"
        try:
            res = services.create_code(self.admin, role, self.name.get())
        except services.ServiceError as e:
            messagebox.showwarning("Code d'accès", str(e))
            return
        self.name.delete(0, "end")
        self.last.set(res["code"])
        theme.copy_text(self, res["code"])
        self.refresh()

    def copy_code(self):
        u = self._selected()
        if u and u["code"]:
            theme.copy_text(self, u["code"])

    def reset_code(self):
        u = self._selected()
        if not u or not messagebox.askyesno(
                "Initialiser le code",
                f"Générer un NOUVEAU code pour {u['name']} ?\n"
                "L'ancien code sera invalide et sa session sera fermée."):
            return
        try:
            code = services.reset_code(self.admin, u["id"])
        except services.ServiceError as e:
            messagebox.showwarning("Code d'accès", str(e))
            return
        theme.copy_text(self, code)
        self.last.set(code)
        messagebox.showinfo("Nouveau code", f"Nouveau code de {u['name']} : {code}\n"
                                            "(copié dans le presse-papiers)")
        self.refresh()

    def toggle_lock(self):
        u = self._selected()
        if not u:
            return
        if u["access_allowed"]:
            if messagebox.askyesno("Verrouiller l'accès",
                                   f"Fermer la session de {u['name']} et verrouiller son accès ?\n"
                                   "Son code est conservé."):
                services.force_logout_user(self.admin, u["id"])
        else:
            services.allow_user(self.admin, u["id"])
        self.refresh()

    def revoke(self):
        u = self._selected()
        if u and messagebox.askyesno(
                "Révoquer et supprimer",
                f"Fermer la session de {u['name']} et SUPPRIMER son code {u['code']} ?"):
            services.revoke_code(self.admin, u["id"])
            self.tree.selection_remove(self.tree.selection())
            self.refresh()


# ============================================================ Stock et tarifs
class StockPanel(ttk.Frame):
    def __init__(self, parent, admin):
        super().__init__(parent)
        self.admin = admin
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Supports d'impression — cliquez sur un support pour agir",
                  style="H2.TLabel").pack(side="left")
        ttk.Button(top, text="➕ Ajouter un support", style="Green.TButton",
                   command=self.new_material).pack(side="right")
        cols = ("name", "kind", "stock", "price", "width")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse", height=9)
        for c, h, w, a in (("name", "Support", 190, "w"), ("kind", "Type", 120, "center"),
                           ("stock", "Stock actuel", 150, "e"),
                           ("price", "Prix unitaire (FCFA / m² ou unité)", 230, "e"),
                           ("width", "Largeur rouleau (m)", 160, "center")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.tag_configure("empty", foreground=theme.RED)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._update_actions())

        self.actions = tk.Frame(self, bg=theme.CARD, highlightbackground=theme.BORDER,
                                highlightthickness=1, padx=14, pady=10)
        self.sel_lbl = tk.Label(self.actions, bg=theme.CARD, font=("Segoe UI Semibold", 12))
        self.sel_lbl.pack(side="left", padx=(0, 16))
        ttk.Button(self.actions, text="💲 Modifier le prix unitaire", style="Blue.TButton",
                   command=self.edit_price).pack(side="left", padx=4)
        ttk.Button(self.actions, text="📥 Faire une entrée en stock", style="Green.TButton",
                   command=self.add_stock).pack(side="left", padx=4)

        self.hist_lbl = ttk.Label(self, text="Derniers mouvements du support sélectionné",
                                  style="H2.TLabel")
        self.hist = ttk.Treeview(self, columns=("d", "q", "k", "n", "u"), show="headings", height=4)
        for c, h, w in (("d", "Date", 150), ("q", "Quantité", 90), ("k", "Type", 100),
                        ("n", "Note", 260), ("u", "Par", 120)):
            self.hist.heading(c, text=h)
            self.hist.column(c, width=w, anchor="center")
        self.mats = {}
        self.refresh()

    def refresh(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.mats = {m["id"]: m for m in services.list_materials()}
        for m in self.mats.values():
            unit = "m" if m["kind"] == "roll" else (m["unit_label"] or "unités")
            self.tree.insert("", "end", iid=str(m["id"]),
                             tags=("empty",) if m["stock"] <= 0 else (), values=(
                m["name"], "Rouleau (prix au m²)" if m["kind"] == "roll" else "À l'unité",
                f"{m['stock']:.2f}".rstrip("0").rstrip(".") + f" {unit}" if m["stock"] else f"0 {unit}  ⛔",
                services.money(m["price"]) if m["price"] else "— non défini",
                f"{m['roll_width']:g}" if m["kind"] == "roll" else "—"))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        self._update_actions()

    def new_material(self):
        if MaterialDialog(self, self.admin).result:
            self.refresh()

    def _selected(self):
        sel = self.tree.selection()
        return self.mats.get(int(sel[0])) if sel else None

    def _update_actions(self):
        m = self._selected()
        if not m:
            self.actions.pack_forget()
            self.hist_lbl.pack_forget()
            self.hist.pack_forget()
            return
        self.sel_lbl.config(text=f"📦 {m['name']}")
        self.actions.pack(fill="x", pady=(10, 0))
        self.hist_lbl.pack(anchor="w", pady=(10, 4))
        self.hist.pack(fill="x")
        self.hist.delete(*self.hist.get_children())
        for mv in services.list_movements(m["id"]):
            self.hist.insert("", "end", values=(
                services.fmt_local(mv["created_at"], False), f"{mv['qty']:g}",
                "Initial" if mv["kind"] == "initial" else "Entrée", mv["note"] or "",
                mv["user_name"] or ""))

    def edit_price(self):
        m = self._selected()
        if not m:
            return
        unit = "par m²" if m["kind"] == "roll" else "par unité"
        fields = [(f"Nouveau prix unitaire de facturation ({unit}, FCFA)",
                   f"{m['price']:g}" if m["price"] else "")]
        if m["kind"] == "roll":
            fields.append(("Largeur du rouleau (m)", f"{m['roll_width']:g}"))
        res = ask_fields(self, "Modifier le prix unitaire", f"Prix de « {m['name']} »", fields)
        if res is None:
            return
        try:
            width = theme.parse_float(res[1]) if m["kind"] == "roll" else None
            services.update_price(self.admin, m["id"], theme.parse_float(res[0]), width)
        except ValueError:
            messagebox.showwarning("Prix", "Saisissez des nombres valides.")
            return
        except services.ServiceError as e:
            messagebox.showwarning("Prix", str(e))
            return
        self.refresh()

    def add_stock(self):
        m = self._selected()
        if not m:
            return
        unit = "mètres" if m["kind"] == "roll" else (m["unit_label"] or "unités")
        res = ask_fields(self, "Entrée en stock", f"Entrée en stock : « {m['name']} »",
                         [(f"Quantité reçue ({unit})", ""),
                          ("Note (fournisseur, n° de bon… — facultatif)", "")],
                         ok_text="Valider l'entrée")
        if res is None:
            return
        try:
            services.add_stock(self.admin, m["id"], theme.parse_float(res[0]), res[1])
        except ValueError:
            messagebox.showwarning("Stock", "Saisissez une quantité valide.")
            return
        except services.ServiceError as e:
            messagebox.showwarning("Stock", str(e))
            return
        if m["price"] <= 0:
            messagebox.showinfo("Stock", "Entrée enregistrée.\nPensez à définir le prix "
                                         "unitaire pour pouvoir facturer ce support.")
        self.refresh()


# ============================================================== Statistiques
class StatsPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        row = tk.Frame(self, bg=theme.BG)
        row.pack(fill="x")
        for c in range(3):
            row.columnconfigure(c, weight=1, uniform="s")
        self.cards = {}
        for c, (key, title, icon, color) in enumerate((
                ("today", "Journée en cours", "📅", theme.RED),
                ("yesterday", "Hier", "🕘", theme.BLUE),
                ("month", "Mois en cours", "📈", theme.DARK))):
            card = theme.StatCard(row, title, icon, color)
            card.grid(row=0, column=c, sticky="nsew", padx=(0 if c == 0 else 8, 0))
            self.cards[key] = card
        ttk.Label(self, text="Détail par jour (mois en cours)", style="H2.TLabel").pack(
            anchor="w", pady=(16, 6))
        self.tree = ttk.Treeview(self, columns=("day", "n", "total", "closed"),
                                 show="headings", height=9)
        for c, h, w, a in (("day", "Jour (GMT)", 120, "center"), ("n", "Commandes", 100, "center"),
                           ("total", "Chiffre d'affaires", 170, "e"),
                           ("closed", "Clôture", 320, "w")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.pack(fill="both", expand=True)

    def refresh(self):
        t, y, m0 = services.today_day(), services.yesterday_day(), services.month_start_day()
        for key, (a, b) in (("today", (t, t)), ("yesterday", (y, y)), ("month", (m0, t))):
            r = services.period_stats(a, b)
            self.cards[key].set(f"{services.money(r['total'])} {config.CURRENCY}",
                                f"{r['orders']} commande(s) • {r['clients']} client(s)")
        self.tree.delete(*self.tree.get_children())
        for d in services.daily_totals(m0, t):
            closed = (f"Clôturée par {d['closed_by_name']} ({services.fmt_local(d['closed_at'], False)})"
                      if d["closed_by_name"] else "Non clôturée")
            self.tree.insert("", "end", values=(d["day"], d["n"], services.money(d["total"]), closed))


# ================================================================== Options
class OptionsPanel(ttk.Frame):
    def __init__(self, parent, admin):
        super().__init__(parent)
        self.admin = admin
        ttk.Label(self, text="Compte directeur", style="H2.TLabel").pack(anchor="w")
        ttk.Label(self, text=admin.get("email") or "", style="Muted.TLabel").pack(anchor="w", pady=(2, 8))
        ttk.Button(self, text="🔑 Changer mon mot de passe", style="Blue.TButton",
                   command=self.change_pw).pack(anchor="w")
        ttk.Label(self, text="Données", style="H2.TLabel").pack(anchor="w", pady=(24, 0))
        ttk.Label(self, text="Dossier de la base de données : " + config.data_dir(),
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 8))
        ttk.Button(self, text="📁 Changer le dossier de données (réseau)…",
                   command=lambda: choose_data_folder(self)).pack(anchor="w")

    def change_pw(self):
        old = simpledialog.askstring("Mot de passe", "Mot de passe actuel :", show="•", parent=self)
        if old is None:
            return
        new = simpledialog.askstring("Mot de passe", "Nouveau mot de passe (8 car. min.) — enregistré en ligne :",
                                     show="•", parent=self)
        if new is None:
            return
        try:
            services.change_admin_password(self.admin, old, new)
            messagebox.showinfo("Mot de passe", "Mot de passe modifié.")
        except services.ServiceError as e:
            messagebox.showwarning("Mot de passe", str(e))


class AdminTab(ttk.Frame):
    """« Options avancées » — réservé au directeur."""

    def __init__(self, parent, admin):
        super().__init__(parent, padding=(26, 20))
        theme.page_header(self, "Options avancées",
                          "Codes d'accès, utilisateurs, entrées en stock, prix unitaires")
        self.tabs = theme.PillTabs(self)
        self.tabs.pack(fill="both", expand=True)
        b = self.tabs.body
        self.tabs.add("👥  Utilisateurs et codes d'accès", UsersPanel(b, admin))
        self.tabs.add("📦  Stock et tarifs", StockPanel(b, admin))
        self.tabs.add("📊  Statistiques", StatsPanel(b))
        self.tabs.add("⚙  Options", OptionsPanel(b, admin))

    def refresh(self):
        f = self.tabs.current_frame()
        if f is not None and hasattr(f, "refresh"):
            f.refresh()

    refresh_visible = refresh
