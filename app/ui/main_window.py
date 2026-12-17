import tkinter as tk
from tkinter import messagebox, ttk

from .. import clientsvc, cloud, config, services
from . import theme
from .admin_tab import AdminTab
from .clients_page import ClientsPage
from .dashboard import DashboardPage
from .expenses_page import ExpensesPage
from .messages_page import MessagesPage
from .orders_page import OrdersPage
from .received_page import ReceivedPage
from .reports_page import ReportsPage

ROLE_LABEL = {"admin": "Directeur", "secretary": "Secrétariat", "production": "Production"}


class MainFrame(ttk.Frame):
    """Fenêtre principale : menu à gauche (Tableau de Bord / Factures-Commandes / Options avancées)."""

    def __init__(self, parent, app, user, session_id):
        super().__init__(parent)
        self.app, self.user, self.session_id = app, user, session_id
        self.role = user["role"]
        self._after = None
        self._last_sig = None
        self._warned_closure = set()
        self._tick = 0
        self.current = None

        # ============================ menu latéral gauche
        side = tk.Frame(self, bg=theme.SIDEBAR, width=268)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        logo_card = tk.Frame(side, bg="white")
        logo_card.pack(fill="x")
        self.logo = theme.logo_image(236)
        tk.Label(logo_card, image=self.logo, bg="white").pack(padx=10, pady=(14, 10))
        theme.Stripe(side, height=6, bg=theme.SIDEBAR).pack(fill="x")
        tk.Label(side, text="MENU", bg=theme.SIDEBAR, fg="#7C8190",
                 font=("Segoe UI Black", 9), anchor="w").pack(fill="x", padx=22, pady=(18, 6))

        self.nav = {}
        entries = [("dashboard", "📊   Tableau de Bord"),
                   ("orders", "🧾   Factures / Commandes"),
                   ("received", "📥   Commandes reçues"),
                   ("clients", "👥   Nos Clients"),
                   ("expenses", "💸   Dépenses"),
                   ("reports", "📄   Rapports PDF")]
        if self.role in ("admin", "secretary"):
            entries.insert(4, ("messages", "💬   Messagerie"))
        if self.role == "admin":
            entries.append(("admin", "⚙   Options avancées"))
        for key, text in entries:
            b = theme.NavButton(side, text, lambda k=key: self.show(k))
            b.pack(fill="x", pady=1)
            self.nav[key] = b

        # bas du menu : clôture, utilisateur, déconnexion
        bottom = tk.Frame(side, bg=theme.SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=16, pady=16)
        ttk.Button(bottom, text="⏻  Déconnexion", command=lambda: app.logout()).pack(
            side="bottom", fill="x", pady=(10, 0))
        self.cloud_lbl = tk.Label(bottom, bg=theme.SIDEBAR, fg="#9AA0AE", font=("Segoe UI", 9),
                                  anchor="w", justify="left", wraplength=220)
        self.cloud_lbl.pack(side="bottom", fill="x", pady=(8, 0))
        card = tk.Frame(bottom, bg=theme.SIDEBAR_ACTIVE, padx=12, pady=10)
        card.pack(side="bottom", fill="x")
        tk.Label(card, text=user["name"], bg=theme.SIDEBAR_ACTIVE, fg="white",
                 font=("Segoe UI Semibold", 13), anchor="w").pack(fill="x")
        tk.Label(card, text="● " + ROLE_LABEL[self.role], bg=theme.SIDEBAR_ACTIVE,
                 fg=theme.YELLOW, font=("Segoe UI Semibold", 10), anchor="w").pack(fill="x")
        if self.role in ("secretary", "admin"):
            ttk.Button(bottom, text="🔒  Clôturer la journée", style="Accent.TButton",
                       command=self.close_day).pack(side="bottom", fill="x", pady=(0, 10))

        # ============================ zone de contenu
        content = tk.Frame(self, bg=theme.BG)
        content.pack(side="left", fill="both", expand=True)
        self.banner = ttk.Label(content, style="Alert.TLabel")
        self.area = ttk.Frame(content)
        self.area.pack(fill="both", expand=True)

        self.pages = {
            "dashboard": DashboardPage(self.area, user),
            "orders": OrdersPage(self.area, app, user, on_change=self.refresh_all),
            "received": ReceivedPage(self.area, app, user),
            "clients": ClientsPage(self.area, app, user, on_new_order=self.new_order_for_client),
            "expenses": ExpensesPage(self.area, user),
            "reports": ReportsPage(self.area, app, user),
        }
        if self.role in ("admin", "secretary"):
            self.pages["messages"] = MessagesPage(self.area, app, user)
        if self.role == "admin":
            self.pages["admin"] = AdminTab(self.area, user)

        self.show("dashboard")                  # tableau de bord par défaut
        self.check_closure()
        self._after = self.after(config.POLL_SECONDS * 1000, self.poll)

    def destroy(self):
        if self._after:
            self.after_cancel(self._after)
        super().destroy()

    # ------------------------------------------------------------- navigation
    def show(self, key: str):
        if self.current:
            self.pages[self.current].pack_forget()
        self.current = key
        self.pages[key].pack(fill="both", expand=True)
        for k, b in self.nav.items():
            b.set_active(k == key)
        if hasattr(self.pages[key], "refresh"):
            self.pages[key].refresh()

    def new_order_for_client(self, name: str, phone: str):
        self.show("orders")
        self.pages["orders"].new_order_for(name, phone)

    def refresh_all(self):
        self.pages["dashboard"].refresh()
        self.pages["orders"].refresh()
        self.pages["expenses"].refresh()
        self.pages["clients"].refresh()
        self.pages["received"].refresh()
        if "messages" in self.pages:
            self.pages["messages"].refresh()
        self.update_badges()
        self.check_closure()

    def update_badges(self):
        n = clientsvc.pending_count()
        self.nav["received"].set_text("📥   Commandes reçues" + (f"  ({n})" if n else ""))
        if "messages" in self.nav:
            m = clientsvc.unread_messages()
            self.nav["messages"].set_text("💬   Messagerie" + (f"  ({m})" if m else ""))

    # ------------------------------------------------------------ rafraîchissement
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
                            theme.GREEN if n["kind"] == "order_done"
                            else theme.MAGENTA if n["kind"] == "client" else theme.BLUE)
            if notifs:
                services.mark_notifications_read(self.user, [n["id"] for n in notifs])
            sig = services.orders_signature()
            if sig != self._last_sig:
                self._last_sig = sig
                self.refresh_all()
            self._tick += 1
            self.cloud_lbl.config(text="☁ " + cloud.sync.status)
            if self.current == "admin" and self._tick % 2 == 0:
                self.pages["admin"].refresh()
            if self._tick % 10 == 0:
                self.check_closure()
                if self.current == "dashboard":
                    self.pages["dashboard"].refresh()
        except Exception as exc:           # base momentanément inaccessible, etc.
            self.banner.config(text=f"Connexion à la base de données : {exc}")
            self.banner.pack(fill="x", before=self.area)
        self._after = self.after(config.POLL_SECONDS * 1000, self.poll)

    # ------------------------------------------------------------------ clôture
    def check_closure(self):
        day = services.day_to_close()
        if day and self.role in ("secretary", "admin"):
            self.banner.config(text=f"⏰ Il est temps de clôturer la journée du {day} "
                                    f"(clôture à {config.CLOSING_HOUR_UTC}h GMT). "
                                    "Cliquez sur « Clôturer la journée ».")
            self.banner.pack(fill="x", padx=26, pady=(14, 0), before=self.area)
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
        self.refresh_all()
