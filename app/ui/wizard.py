import tkinter as tk
from tkinter import messagebox, ttk

from .. import config, services
from . import theme
from .admin_tab import MaterialDialog
from .codes_panel import CodesPanel


class WizardFrame(ttk.Frame):
    """Configuration obligatoire à la prise en main : stock initial puis codes d'accès."""

    def __init__(self, parent, app, admin):
        super().__init__(parent, padding=26)
        self.app, self.admin = app, admin
        self.body = None
        if services.stock_configured():
            self.show_codes()
        else:
            self.show_stock()

    def _reset(self, title, subtitle):
        if self.body:
            self.body.destroy()
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        ttk.Label(self.body, text=title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.body, text=subtitle, style="Muted.TLabel", wraplength=1000).pack(
            anchor="w", pady=(2, 12))

    # ------------------------------------------------------------ étape 1
    def show_stock(self, restore=None):
        self._reset("Configuration initiale — Étape 1 sur 2 : stock et tarifs",
                    "Saisissez le stock de départ de chaque matière première et son prix "
                    "de facturation. Supports en rouleau : stock en mètres, prix par m². "
                    "Supports en sheet : stock en feuilles, prix par sheet. "
                    "Si vous laissez le stock d'un support vide, il vaut 0 : il ne pourra "
                    "pas être facturé tant qu'une entrée en stock n'aura pas été faite "
                    "(Options avancées).")
        self.entries = {}
        mats = services.list_materials()
        wrap = ttk.Frame(self.body)
        wrap.pack(fill="both", expand=True)
        for col, (kind, title, unit, price_lbl) in enumerate((
                ("roll", "Supports au mètre (rouleaux)", "mètres", "Prix par m² (FCFA)"),
                ("sheet", "Supports en sheet", "sheets", "Prix par sheet (FCFA)"))):
            box = ttk.LabelFrame(wrap, text=title, padding=10)
            box.grid(row=0, column=col, sticky="nsew", padx=6)
            wrap.columnconfigure(col, weight=1)
            heads = ["Support", f"Stock initial ({unit})", price_lbl]
            if kind == "roll":
                heads.append("Largeur rouleau (m)")
            for c, h in enumerate(heads):
                ttk.Label(box, text=h, font=("Segoe UI Semibold", 9)).grid(
                    row=0, column=c, padx=4, pady=(0, 6), sticky="w")
            r = 1
            for m in mats:
                if m["kind"] != kind:
                    continue
                ttk.Label(box, text=m["name"]).grid(row=r, column=0, sticky="w", padx=4, pady=3)
                st = ttk.Entry(box, width=12)
                pr = ttk.Entry(box, width=14)
                st.grid(row=r, column=1, padx=4)
                pr.grid(row=r, column=2, padx=4)
                if m["stock"]:
                    st.insert(0, f"{m['stock']:g}")
                if m["price"]:
                    pr.insert(0, f"{m['price']:g}")
                rw = None
                if kind == "roll":
                    rw = ttk.Entry(box, width=10)
                    rw.grid(row=r, column=3, padx=4)
                    rw.insert(0, f"{m['roll_width']:g}")
                if restore and m["id"] in restore:
                    for w_, v in zip((st, pr, rw), restore[m["id"]]):
                        if w_ is not None and v != "":
                            w_.delete(0, "end")
                            w_.insert(0, v)
                self.entries[m["id"]] = (m, st, pr, rw)
                r += 1
        ttk.Label(self.body, style="Muted.TLabel", wraplength=1000,
                  text="La largeur du rouleau sert à calculer la consommation réelle de "
                       "mètres de rouleau (surface imprimée ÷ largeur du rouleau).").pack(
            anchor="w", pady=8)
        bar = ttk.Frame(self.body)
        bar.pack(fill="x")
        ttk.Button(bar, text="➕ Ajouter un autre support", style="Green.TButton",
                   command=self.add_material).pack(side="left")
        ttk.Button(bar, text="Enregistrer et passer à l'étape 2  ➜",
                   style="Accent.TButton", command=self.save_stock).pack(side="right")

    def add_material(self):
        """Nouveau support : on conserve ce qui est déjà saisi dans le tableau."""
        keep = {mid: tuple((e.get() if e is not None else "") for e in (st, pr, rw))
                for mid, (m, st, pr, rw) in self.entries.items()}
        if MaterialDialog(self, self.admin).result:
            self.show_stock(restore=keep)

    @staticmethod
    def _num(entry, default=0.0):
        txt = entry.get().strip()
        return default if txt == "" else theme.parse_float(txt)

    def save_stock(self):
        rows = []
        for mid, (m, st, pr, rw) in self.entries.items():
            try:
                rows.append({"id": mid, "stock": self._num(st), "price": self._num(pr),
                             "roll_width": self._num(rw, 1.6) if rw else 1.0})
            except ValueError:
                messagebox.showwarning("Valeur invalide",
                                       f"Vérifiez les nombres de la ligne « {m['name']} ».")
                return
        try:
            services.save_initial_stock(self.admin, rows)
        except services.ServiceError as e:
            messagebox.showwarning("Stock", str(e))
            return
        self.show_codes()

    # ------------------------------------------------------------ étape 2
    def show_codes(self):
        self._reset("Configuration initiale — Étape 2 sur 2 : codes d'accès du personnel",
                    "Saisissez le prénom de chaque employé puis cliquez sur « Générer le "
                    "code ». Copiez le code pour l'envoyer par e-mail ou WhatsApp. "
                    "Créez au moins un code Secrétariat et un code Production "
                    "(3 maximum par poste).")
        self.codes = CodesPanel(self.body, self.admin, on_change=self._update_finish)
        self.codes.pack(fill="both", expand=True)
        self.finish_btn = ttk.Button(self.body, text="Terminer la configuration  ✔",
                                     style="Green.TButton", command=self.finish)
        self.finish_btn.pack(anchor="e", pady=10)
        self._update_finish()

    def _update_finish(self):
        ok = services.count_codes("secretary") >= 1 and services.count_codes("production") >= 1
        self.finish_btn.state(["!disabled"] if ok else ["disabled"])

    def finish(self):
        try:
            services.finish_setup(self.admin)
        except services.ServiceError as e:
            messagebox.showwarning("Configuration", str(e))
            return
        self.app.show_main()
