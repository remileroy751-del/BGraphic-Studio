import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from .. import config, services
from . import theme
from .codes_panel import CodesPanel


class StatsPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=14)
        row = ttk.Frame(self)
        row.pack(anchor="w")
        self.cards = {}
        for key, title in (("today", "Journée en cours"), ("yesterday", "Hier"),
                           ("month", "Mois en cours")):
            card = ttk.Frame(row, style="Card.TFrame", padding=18)
            card.pack(side="left", padx=(0, 14))
            ttk.Label(card, text=title, style="Card.TLabel").pack(anchor="w")
            val = ttk.Label(card, style="Big.TLabel")
            val.pack(anchor="w")
            sub = ttk.Label(card, style="Card.TLabel", foreground="#666")
            sub.pack(anchor="w")
            self.cards[key] = (val, sub)
        ttk.Label(self, text="Détail par jour (mois en cours)", style="H2.TLabel").pack(
            anchor="w", pady=(16, 6))
        self.tree = ttk.Treeview(self, columns=("day", "n", "total", "closed"),
                                 show="headings", height=12)
        for c, h, w, a in (("day", "Jour (GMT)", 120, "center"), ("n", "Commandes", 100, "center"),
                           ("total", "Chiffre d'affaires", 170, "e"),
                           ("closed", "Clôture", 300, "w")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.pack(fill="both", expand=True)

    def refresh(self):
        t, y, m0 = services.today_day(), services.yesterday_day(), services.month_start_day()
        for key, (a, b) in (("today", (t, t)), ("yesterday", (y, y)), ("month", (m0, t))):
            r = services.revenue(a, b)
            val, sub = self.cards[key]
            val.config(text=f"{services.money(r['total'])} {config.CURRENCY}")
            sub.config(text=f"{r['count']} commande(s)")
        self.tree.delete(*self.tree.get_children())
        for d in services.daily_totals(m0, t):
            closed = (f"Clôturée par {d['closed_by_name']} ({services.fmt_local(d['closed_at'], False)})"
                      if d["closed_by_name"] else "Non clôturée")
            self.tree.insert("", "end", values=(d["day"], d["n"], services.money(d["total"]), closed))


class UsersPanel(ttk.Frame):
    def __init__(self, parent, admin):
        super().__init__(parent, padding=14)
        self.admin = admin
        ttk.Label(self, text="Utilisateurs connectés en temps réel", style="H2.TLabel").pack(anchor="w")
        cols = ("name", "role", "code", "state", "machine", "login", "access")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        for c, h, w in (("name", "Nom", 140), ("role", "Poste", 110), ("code", "Code", 80),
                        ("state", "État", 110), ("machine", "Ordinateur", 140),
                        ("login", "Connecté depuis", 150), ("access", "Accès", 120)):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="center")
        self.tree.tag_configure("online", foreground=theme.GREEN)
        self.tree.tag_configure("blocked", foreground=theme.RED)
        self.tree.pack(fill="both", expand=True, pady=8)
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="⛔ Fermer la session et interdire l'accès",
                   style="Accent.TButton", command=self.block).pack(side="left")
        ttk.Button(bar, text="✔ Autoriser l'accès", style="Green.TButton",
                   command=self.allow).pack(side="left", padx=8)

    def refresh(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        role_lbl = {"admin": "Directeur", "secretary": "Secrétariat", "production": "Production"}
        for u in services.users_overview():
            allowed = bool(u["access_allowed"])
            tag = "online" if u["online"] else ("blocked" if not allowed else "")
            self.tree.insert("", "end", iid=str(u["id"]), tags=(tag,), values=(
                u["name"], role_lbl[u["role"]], u["code"] or "—",
                "● En ligne" if u["online"] else "Hors ligne", u["machine"] or "—",
                services.fmt_local(u["login_at"]) if u["online"] else "—",
                "Autorisé" if allowed else "INTERDIT"))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])

    def _selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Utilisateurs", "Sélectionnez un utilisateur.")
            return None
        return int(sel[0])

    def block(self):
        uid = self._selected()
        if uid is None:
            return
        row = self.tree.item(str(uid), "values")
        if row[1] == "Directeur":
            messagebox.showinfo("Utilisateurs", "Un directeur ne peut pas être bloqué.")
            return
        if messagebox.askyesno("Fermer la session",
                               f"Fermer la session de {row[0]} et lui interdire l'accès ?"):
            services.force_logout_user(self.admin, uid)
            self.refresh()

    def allow(self):
        uid = self._selected()
        if uid is not None:
            services.allow_user(self.admin, uid)
            self.refresh()


class StockPanel(ttk.Frame):
    def __init__(self, parent, admin):
        super().__init__(parent, padding=14)
        self.admin = admin
        ttk.Label(self, text="Stock et tarifs", style="H2.TLabel").pack(anchor="w")
        cols = ("name", "kind", "stock", "price", "width")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        for c, h, w, a in (("name", "Support", 180, "w"), ("kind", "Type", 110, "center"),
                           ("stock", "Stock (m ou sheets)", 150, "e"),
                           ("price", "Prix (FCFA / m² ou sheet)", 190, "e"),
                           ("width", "Largeur rouleau (m)", 150, "center")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.tag_configure("low", foreground=theme.RED)
        self.tree.pack(fill="both", expand=True, pady=8)
        ttk.Button(self, text="Modifier le stock / le prix du support sélectionné",
                   style="Blue.TButton", command=self.edit).pack(anchor="w")

    def refresh(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for m in services.list_materials():
            self.tree.insert("", "end", iid=str(m["id"]),
                             tags=("low",) if m["stock"] <= 0 else (), values=(
                m["name"], "Rouleau (m)" if m["kind"] == "roll" else "Sheet",
                f"{m['stock']:.2f}".rstrip("0").rstrip("."), services.money(m["price"]),
                f"{m['roll_width']:g}" if m["kind"] == "roll" else "—"))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])

    def edit(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Stock", "Sélectionnez un support.")
            return
        m = next(x for x in services.list_materials() if x["id"] == int(sel[0]))
        try:
            stock = simpledialog.askfloat("Stock", f"Nouveau stock de « {m['name']} » :",
                                          initialvalue=round(m["stock"], 2), parent=self)
            if stock is None:
                return
            price = simpledialog.askfloat("Prix", "Nouveau prix de facturation "
                                          f"({'par m²' if m['kind'] == 'roll' else 'par sheet'}) :",
                                          initialvalue=m["price"], parent=self)
            if price is None:
                return
            width = m["roll_width"]
            if m["kind"] == "roll":
                width = simpledialog.askfloat("Rouleau", "Largeur du rouleau (m) :",
                                              initialvalue=m["roll_width"], parent=self)
                if width is None:
                    return
            services.update_material(self.admin, m["id"], price, stock, width)
        except services.ServiceError as e:
            messagebox.showwarning("Stock", str(e))
        self.refresh()


class OptionsPanel(ttk.Frame):
    def __init__(self, parent, admin):
        super().__init__(parent, padding=14)
        self.admin = admin
        ttk.Label(self, text="Options de cet ordinateur", style="H2.TLabel").pack(anchor="w")
        self.auto = tk.BooleanVar(value=bool(config.get_option("auto_paste", True)))
        ttk.Checkbutton(self, text="WhatsApp : coller automatiquement la facture (Ctrl+V) "
                                   "après l'ouverture de la discussion",
                        variable=self.auto,
                        command=lambda: config.set_option("auto_paste", self.auto.get())
                        ).pack(anchor="w", pady=10)
        ttk.Label(self, text="Compte directeur : " + (admin.get("email") or ""),
                  style="Muted.TLabel").pack(anchor="w", pady=(10, 4))
        ttk.Button(self, text="Changer mon mot de passe", command=self.change_pw).pack(anchor="w")

    def change_pw(self):
        old = simpledialog.askstring("Mot de passe", "Mot de passe actuel :", show="•", parent=self)
        if old is None:
            return
        new = simpledialog.askstring("Mot de passe", "Nouveau mot de passe (8 car. min.) :",
                                     show="•", parent=self)
        if new is None:
            return
        try:
            services.change_admin_password(self.admin, old, new)
            messagebox.showinfo("Mot de passe", "Mot de passe modifié.")
        except services.ServiceError as e:
            messagebox.showwarning("Mot de passe", str(e))


class AdminTab(ttk.Frame):
    """Paramètres avancés — réservés au directeur."""

    def __init__(self, parent, admin):
        super().__init__(parent, padding=8)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        self.panels = {
            "Statistiques": StatsPanel(self.nb),
            "Utilisateurs connectés": UsersPanel(self.nb, admin),
            "Codes d'accès": CodesPanel(self.nb, admin),
            "Stock et tarifs": StockPanel(self.nb, admin),
            "Options": OptionsPanel(self.nb, admin),
        }
        for title, panel in self.panels.items():
            self.nb.add(panel, text=title)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.refresh_visible())
        self.refresh_visible()

    def refresh_visible(self):
        panel = self.nametowidget(self.nb.select())
        if hasattr(panel, "refresh"):
            panel.refresh()
