from tkinter import ttk

from . import theme
from .order_form import OrderForm
from .orders_tab import OrdersTab


class OrdersPage(ttk.Frame):
    """« Factures/Commandes » : liste des commandes ; production et directeur peuvent
    aussi émettre une nouvelle commande d'impression."""

    def __init__(self, parent, app, user, on_change=None):
        super().__init__(parent, padding=(26, 20))
        self.user = user
        theme.page_header(self, "Factures / Commandes",
                          "Suivi des impressions : nouvelle, en cours de production, terminée")
        self.tabs = theme.PillTabs(self)
        self.tabs.pack(fill="both", expand=True)
        self.orders = OrdersTab(self.tabs.body, app, user, on_change=on_change)
        self.tabs.add("📋  Liste des commandes", self.orders)
        self.form = None
        if user["role"] in ("production", "admin"):
            self.form = OrderForm(self.tabs.body, app, user, on_saved=self._saved)
            self.tabs.add("➕  Nouvelle commande", self.form)
        self.on_change = on_change

    def _saved(self):
        self.tabs.select("📋  Liste des commandes")
        if self.on_change:
            self.on_change()

    def new_order_for(self, name: str, phone: str):
        """Ouvre « Nouvelle commande » avec le client déjà renseigné."""
        if self.form:
            self.tabs.select("➕  Nouvelle commande")
            self.form.prefill(name, phone)

    def refresh(self):
        self.orders.refresh()
        if self.form:
            self.form.refresh()
