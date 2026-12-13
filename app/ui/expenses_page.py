import tkinter as tk
from tkinter import messagebox, ttk

from .. import config, services
from . import theme
from .admin_tab import ask_fields


class ExpensesPage(ttk.Frame):
    """Onglet « Dépenses » : tout le monde peut saisir ; chaque dépense porte le nom de son auteur."""

    def __init__(self, parent, user):
        super().__init__(parent, padding=(26, 20))
        self.user = user
        theme.page_header(self, "Dépenses", "Chaque dépense est enregistrée avec le nom de la personne qui l'a saisie")

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 10))
        ttk.Button(bar, text="➕  Nouvelle dépense", style="Accent.TButton",
                   command=self.new_expense).pack(side="left")
        self.scopes = [("Aujourd'hui", 0, 0), ("Hier", -1, -1), ("7 derniers jours", -6, 0)]
        if user["role"] == "admin":
            self.scopes += [("Mois en cours", None, 0), ("Tout l'historique", "all", 0)]
        self.scope = ttk.Combobox(bar, state="readonly", width=22,
                                  values=[s[0] for s in self.scopes])
        self.scope.current(0)
        self.scope.pack(side="right")
        self.scope.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(bar, text="Afficher : ").pack(side="right")

        cols = ("day", "desig", "amount", "by", "at")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        for c, h, w, a in (("day", "Date", 110, "center"), ("desig", "Désignation", 420, "w"),
                           ("amount", "Montant (FCFA)", 140, "e"),
                           ("by", "Saisi par", 140, "w"), ("at", "Enregistré le", 170, "center")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.pack(fill="both", expand=True)
        self.total_lbl = ttk.Label(self, style="H2.TLabel")
        self.total_lbl.pack(anchor="e", pady=(10, 0))
        self.refresh()

    def _range(self):
        _, a, b = self.scopes[self.scope.current()]
        if a is None:
            return services.month_start_day(), services.today_day()
        if a == "all":
            return "0000-01-01", services.today_day()
        return services.day_offset(a), services.day_offset(b)

    def refresh(self):
        d1, d2 = self._range()
        rows = services.list_expenses(d1, d2)
        self.tree.delete(*self.tree.get_children())
        for e in reversed(rows):
            self.tree.insert("", "end", values=(
                services.fmt_fr_day(e["day"]), e["designation"], services.money(e["amount"]),
                e["created_by_name"], services.fmt_local(e["created_at"], False)))
        total = sum(e["amount"] for e in rows)
        self.total_lbl.config(text=f"{len(rows)} dépense(s)  •  Total : "
                                   f"{services.money(total)} {config.CURRENCY}")

    def new_expense(self):
        date_txt, desig, amount = services.fmt_fr_day(services.today_day()), "", ""
        while True:
            res = ask_fields(self, "Nouvelle dépense", "Saisir une dépense",
                             [("Date (jj/mm/aaaa)", date_txt), ("Désignation", desig),
                              ("Montant (FCFA)", amount)], ok_text="Enregistrer")
            if res is None:
                return
            date_txt, desig, amount = res
            try:
                services.add_expense(self.user, services.parse_fr_date(date_txt), desig,
                                     int(round(theme.parse_float(amount))))
            except ValueError:
                messagebox.showwarning("Dépense", "Le montant doit être un nombre.")
                continue
            except services.ServiceError as e:
                messagebox.showwarning("Dépense", str(e))
                continue
            break
        self.refresh()
