import tkinter as tk
from tkinter import messagebox, ttk

from .. import config, services, whatsapp
from . import theme
from .invoice_window import InvoiceWindow

STATUS_LABEL = {"new": "Nouvelle", "in_production": "EN COURS DE PRODUCTION",
                "done": "Terminée"}
SCOPES = (("Aujourd'hui", "today"), ("Hier", "yesterday"),
          ("En cours (non terminées)", "active"), ("Toutes", "all"))


class OrdersTab(ttk.Frame):
    def __init__(self, parent, app, user, on_change=None):
        super().__init__(parent)
        self.app, self.user, self.on_change = app, user, on_change
        role = user["role"]

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Factures et commandes d'impression", style="H2.TLabel").pack(side="left")
        self.scope = ttk.Combobox(bar, state="readonly", width=26,
                                  values=[s[0] for s in SCOPES])
        self.scope.current(0)
        self.scope.pack(side="right")
        self.scope.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(bar, text="Afficher : ").pack(side="right")

        cols = ("no", "date", "client", "phone", "total", "status", "by", "notified")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        for c, h, w, a in (("no", "N° facture", 90, "center"),
                           ("date", "Date et heure", 150, "center"),
                           ("client", "Client", 190, "w"), ("phone", "WhatsApp", 130, "w"),
                           ("total", "Total (FCFA)", 100, "e"),
                           ("status", "Statut", 190, "center"),
                           ("by", "Saisi par", 110, "w"), ("notified", "Client prévenu", 100, "center")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.tag_configure("new", background="#FFF8E1")
        self.tree.tag_configure("in_production", background="#FFE0B2",
                                foreground="#B34700")
        self.tree.tag_configure("done", background="#E6F4EA")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.view_invoice())

        btns = ttk.Frame(self)
        btns.pack(fill="x", pady=10)
        ttk.Button(btns, text="🧾 Voir la facture", style="Dark.TButton",
                   command=self.view_invoice).pack(side="left")
        if role in ("production", "admin"):
            ttk.Button(btns, text="▶ Lancer la production", style="Orange.TButton",
                       command=self.start).pack(side="left", padx=8)
            ttk.Button(btns, text="✔ Commande terminée", style="Green.TButton",
                       command=self.finish).pack(side="left")
        if role in ("secretary", "admin"):
            ttk.Button(btns, text="📲 Prévenir le client : impression prête",
                       style="Green.TButton", command=self.notify_client).pack(
                side="left", padx=8)
        self.refresh()

    def selected_id(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Commande", "Sélectionnez d'abord une commande.")
            return None
        return int(sel[0])

    def refresh(self):
        sel = self.tree.selection()
        scope = SCOPES[self.scope.current()][1]
        self.tree.delete(*self.tree.get_children())
        for o in services.list_orders(scope):
            self.tree.insert("", "end", iid=str(o["id"]), tags=(o["status"],), values=(
                o["invoice_no"], services.fmt_local(o["created_at"]), o["client_name"],
                o["client_phone"], services.money(o["total"]), STATUS_LABEL[o["status"]],
                o["created_by_name"], "✔ Oui" if o["client_notified"] else "—"))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])

    def _changed(self):
        self.refresh()
        if self.on_change:
            self.on_change()

    def view_invoice(self):
        oid = self.selected_id()
        if oid:
            InvoiceWindow(self.winfo_toplevel(), oid)

    def start(self):
        oid = self.selected_id()
        if not oid:
            return
        try:
            services.start_production(self.user, oid)
        except services.ServiceError as e:
            messagebox.showwarning("Production", str(e))
        self._changed()

    def finish(self):
        oid = self.selected_id()
        if not oid:
            return
        o = services.get_order(oid)
        if not messagebox.askyesno("Commande terminée",
                                   f"Valider la commande {o['invoice_no']} "
                                   f"({o['client_name']}) comme TERMINÉE ?\n"
                                   "La secrétaire sera notifiée."):
            return
        try:
            services.finish_order(self.user, oid)
        except services.ServiceError as e:
            messagebox.showwarning("Production", str(e))
        self._changed()

    def notify_client(self):
        oid = self.selected_id()
        if not oid:
            return
        o = services.get_order(oid)
        if o["status"] != "done":
            messagebox.showinfo("Client", "L'impression n'est pas encore terminée.")
            return
        whatsapp.send_ready_message(o["client_phone"])
        messagebox.showinfo(
            "WhatsApp",
            "WhatsApp s'ouvre avec le message prêt à envoyer :\n\n« "
            f"{config.READY_MESSAGE} »\n\nAppuyez sur Entrée dans WhatsApp pour l'envoyer.")
        services.mark_client_notified(self.user, oid)
        self._changed()
