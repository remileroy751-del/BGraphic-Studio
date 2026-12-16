import tkinter as tk
from tkinter import ttk

from .. import config, services
from . import theme
from .invoice_window import InvoiceWindow
from .orders_tab import STATUS_LABEL


class ClientsPage(ttk.Frame):
    """« Nos Clients » : créés automatiquement à la première commande (aucun ajout manuel)."""

    def __init__(self, parent, app, user, on_new_order):
        super().__init__(parent, padding=(26, 20))
        self.app, self.user, self.on_new_order = app, user, on_new_order
        theme.page_header(self, "Nos Clients",
                          "Un client apparaît ici dès sa première commande d'impression")

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 10))
        ttk.Label(bar, text="Rechercher (nom ou numéro) : ").pack(side="left")
        self.search = ttk.Entry(bar, width=30)
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda e: self.refresh())
        self.count_lbl = ttk.Label(bar, style="Muted.TLabel")
        self.count_lbl.pack(side="right")

        cols = ("total", "name", "phone", "orders", "last")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse", height=9)
        for c, h, w, a in (("total", "Total des factures (FCFA)", 190, "e"),
                           ("name", "Nom et prénom", 260, "w"),
                           ("phone", "Téléphone", 150, "w"),
                           ("orders", "Commandes", 100, "center"),
                           ("last", "Dernière commande", 150, "center")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._select())

        # actions + factures du client sélectionné
        self.detail = tk.Frame(self, bg=theme.CARD, highlightbackground=theme.BORDER,
                               highlightthickness=1, padx=14, pady=10)
        head = tk.Frame(self.detail, bg=theme.CARD)
        head.pack(fill="x")
        self.sel_lbl = tk.Label(head, bg=theme.CARD, fg=theme.DARK, font=("Segoe UI Semibold", 12))
        self.sel_lbl.pack(side="left")
        if user["role"] in ("production", "admin"):
            ttk.Button(head, text="➕  Nouvelle commande", style="Accent.TButton",
                       command=self.new_order).pack(side="right")
        self.inv = ttk.Treeview(self.detail, columns=("no", "date", "total", "status"),
                                show="headings", height=4)
        for c, h, w, a in (("no", "N° facture", 110, "center"), ("date", "Date", 160, "center"),
                           ("total", "Total (FCFA)", 130, "e"), ("status", "Statut", 200, "center")):
            self.inv.heading(c, text=h)
            self.inv.column(c, width=w, anchor=a)
        self.inv.pack(fill="x", pady=(8, 0))
        self.inv.bind("<Double-1>", lambda e: self.view_invoice())
        tk.Label(self.detail, text="Double-clic sur une facture pour l'ouvrir", bg=theme.CARD,
                 fg=theme.MUTED, font=("Segoe UI", 9)).pack(anchor="w")
        self.rows = {}
        self.refresh()

    def refresh(self):
        sel = self.tree.selection()
        rows = services.list_clients(self.search.get())
        self.rows = {r["phone"]: r for r in rows}
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            self.tree.insert("", "end", iid=r["phone"], values=(
                services.money(r["total"]), r["name"], r["phone"], r["orders"],
                services.fmt_local(r["last_at"], False)))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        self.count_lbl.config(text=f"{len(rows)} client(s)")
        self._select()

    def _selected(self):
        sel = self.tree.selection()
        return self.rows.get(sel[0]) if sel else None

    def _select(self):
        c = self._selected()
        if not c:
            self.detail.pack_forget()
            return
        self.detail.pack(fill="x", pady=(10, 0))
        self.sel_lbl.config(text=f"👤 {c['name']}  •  {c['phone']}  •  Total : "
                                 f"{services.money(c['total'])} {config.CURRENCY}")
        self.inv.delete(*self.inv.get_children())
        for o in services.client_orders(c["phone"]):
            self.inv.insert("", "end", iid=str(o["id"]), values=(
                o["invoice_no"], services.fmt_local(o["created_at"], False),
                services.money(o["total"]), STATUS_LABEL[o["status"]]))

    def new_order(self):
        c = self._selected()
        if c:
            self.on_new_order(c["name"], c["phone"])

    def view_invoice(self):
        sel = self.inv.selection()
        if sel:
            InvoiceWindow(self.winfo_toplevel(), int(sel[0]))
