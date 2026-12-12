import tkinter as tk
from tkinter import messagebox, ttk

from .. import config, services
from . import theme
from .admin_tab import AdminTab
from .order_form import OrderForm
from .orders_tab import OrdersTab
from .settings_tab import SettingsTab

ROLE_LABEL = {"admin": "Directeur", "secretary": "Secrétariat", "production": "Production"}


class MainFrame(ttk.Frame):
    def __init__(self, parent, app, user, session_id):
        super().__init__(parent)
        self.app, self.user, self.session_id = app, user, session_id
        self.role = user["role"]
        self._after = None
        self._last_sig = None
        self._warned_closure = set()
        self._tick = 0

        # ---- barre supérieure
        top = tk.Frame(self, bg="white", padx=12, pady=6)
        top.pack(fill="x")
        self.logo = theme.logo_image(150)
        tk.Label(top, image=self.logo, bg="white").pack(side="left")
        tk.Label(top, text=f"{ROLE_LABEL[self.role]} — {user['name']}", bg="white",
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=20)
        ttk.Button(top, text="Déconnexion", command=lambda: app.logout()).pack(side="right")
        self.close_btn = None
        if self.role in ("secretary", "admin"):
            self.close_btn = ttk.Button(top, text="🔒 Clôturer la journée",
                                        style="Dark.TButton", command=self.close_day)
            self.close_btn.pack(side="right", padx=8)
        self.banner = ttk.Label(self, style="Alert.TLabel")

        # ---- onglets selon le niveau d'accès
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.form = self.orders = self.settings = self.admin_tab = None
        if self.role == "production":
            self.form = OrderForm(self.nb, app, user, on_saved=self.refresh_orders)
            self.nb.add(self.form, text="Nouvelle commande")
        self.orders = OrdersTab(self.nb, app, user, on_change=self.refresh_orders)
        self.nb.add(self.orders, text="Commandes")
        if self.role == "admin":
            self.admin_tab = AdminTab(self.nb, user)
            self.nb.add(self.admin_tab, text="Paramètres avancés")
        else:
            self.settings = SettingsTab(self.nb, user)
            self.nb.add(self.settings, text="Paramètres")

        self.check_closure()
        self._after = self.after(config.POLL_SECONDS * 1000, self.poll)

    def destroy(self):
        if self._after:
            self.after_cancel(self._after)
        super().destroy()

    # ------------------------------------------------------------ rafraîchissement
    def refresh_orders(self):
        self.orders.refresh()
        if self.settings:
            self.settings.refresh()
        if self.form:
            self.form.refresh()
        self.check_closure()

    def poll(self):
        self._after = None
        try:
            if not services.heartbeat(self.session_id):
                self.app.logout("Votre session a été fermée par le directeur "
                                "ou votre code a été révoqué.")
                return
            notifs = services.unread_notifications(self.user)
            for n in notifs:
                theme.toast(self.app, n["message"],
                            theme.GREEN if n["kind"] == "order_done" else theme.BLUE)
            if notifs:
                services.mark_notifications_read(self.user, [n["id"] for n in notifs])
            sig = services.orders_signature()
            if sig != self._last_sig:
                self._last_sig = sig
                self.refresh_orders()
            self._tick += 1
            if self.admin_tab and self._tick % 2 == 0:
                self.admin_tab.refresh_visible()
            if self._tick % 10 == 0:
                self.check_closure()
        except Exception as exc:           # base momentanément inaccessible, etc.
            self.banner.config(text=f"Connexion à la base de données : {exc}")
            self.banner.pack(fill="x", after=self.winfo_children()[0])
        self._after = self.after(config.POLL_SECONDS * 1000, self.poll)

    # ------------------------------------------------------------------ clôture
    def check_closure(self):
        day = services.day_to_close()
        if day and self.role in ("secretary", "admin"):
            self.banner.config(text=f"⏰ Il est temps de clôturer la journée du {day} "
                                    f"(clôture à {config.CLOSING_HOUR_UTC}h GMT). "
                                    "Cliquez sur « Clôturer la journée ».")
            self.banner.pack(fill="x", padx=8, pady=(6, 0), after=self.winfo_children()[0])
            if day not in self._warned_closure:
                self._warned_closure.add(day)
                theme.toast(self.app, f"Notification : clôturez la journée du {day}.",
                            theme.RED, 15000)
        else:
            self.banner.pack_forget()

    def close_day(self):
        day = services.day_to_close() or services.today_day()
        if services.is_day_closed(day):
            messagebox.showinfo("Clôture", f"La journée du {day} est déjà clôturée.")
            return
        rev = services.revenue(day, day)
        pending = services.pending_orders_count(day)
        msg = (f"Clôturer la journée du {day} ?\n\nCommandes : {rev['count']}\n"
               f"Chiffre d'affaires : {services.money(rev['total'])} {config.CURRENCY}")
        if pending:
            msg += f"\n\n⚠ {pending} commande(s) ne sont pas encore terminées."
        msg += "\n\nAucune nouvelle commande ne pourra être saisie pour cette journée."
        if not messagebox.askyesno("Clôture de la journée", msg):
            return
        try:
            services.close_day(self.user, day)
        except services.ServiceError as e:
            messagebox.showwarning("Clôture", str(e))
            return
        messagebox.showinfo("Clôture", f"Journée du {day} clôturée.")
        self.refresh_orders()
