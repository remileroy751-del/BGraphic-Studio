import tkinter as tk
from tkinter import ttk

from .. import config, services
from . import theme


class DashboardPage(ttk.Frame):
    """Tableau de bord : CA, dépenses et clients servis — journée en cours (rouge/noir)
    et hier (bleu/noir), sur la même ligne."""

    def __init__(self, parent, user):
        super().__init__(parent, padding=(26, 20))
        self.user = user
        theme.page_header(self, "Tableau de Bord",
                          f"Bienvenue {user['name']} — vue d'ensemble de l'activité")

        row = tk.Frame(self, bg=theme.BG)
        row.pack(fill="x")
        for c in range(6):
            row.columnconfigure(c, weight=1, uniform="cards")
        self.t_title = tk.Label(row, bg=theme.BG, fg=theme.RED, font=("Segoe UI Black", 12),
                                anchor="w")
        self.t_title.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        self.y_title = tk.Label(row, bg=theme.BG, fg=theme.BLUE_DARK,
                                font=("Segoe UI Black", 12), anchor="w")
        self.y_title.grid(row=0, column=3, columnspan=3, sticky="w", pady=(0, 6), padx=(10, 0))

        # aujourd'hui : rouge et noir — hier : bleu et noir
        spec = [
            ("t_ca", "Chiffre d'affaires", "💰", theme.RED),
            ("t_dep", "Dépenses", "💸", theme.DARK),
            ("t_cl", "Clients servis", "👥", theme.RED),
            ("y_ca", "Chiffre d'affaires", "💰", theme.BLUE),
            ("y_dep", "Dépenses", "💸", theme.DARK),
            ("y_cl", "Clients servis", "👥", theme.BLUE),
        ]
        self.cards = {}
        for c, (key, title, icon, color) in enumerate(spec):
            card = theme.StatCard(row, title, icon, color, compact=True)
            card.grid(row=1, column=c, sticky="nsew",
                      padx=(0 if c in (0,) else (10 if c == 3 else 6), 0))
            self.cards[key] = card

        # directeur : ligne du mois en cours
        self.month = None
        if user["role"] == "admin":
            tk.Label(self, text="MOIS EN COURS", bg=theme.BG, fg=theme.DARK,
                     font=("Segoe UI Black", 12)).pack(anchor="w", pady=(14, 6))
            inner = tk.Frame(self, bg=theme.BG)
            inner.pack(fill="x")
            for c in range(3):
                inner.columnconfigure(c, weight=1, uniform="m")
            self.month = {
                "ca": theme.StatCard(inner, "Chiffre d'affaires", "📈", theme.DARK, compact=True),
                "dep": theme.StatCard(inner, "Dépenses", "💸", theme.DARK, compact=True),
                "cl": theme.StatCard(inner, "Clients servis", "👥", theme.DARK, compact=True),
            }
            for c, k in enumerate(("ca", "dep", "cl")):
                self.month[k].grid(row=0, column=c, sticky="nsew", padx=(0 if c == 0 else 8, 0))

        # bannières recadrées en bas
        self.banners = tk.Frame(self, bg=theme.BG)
        self.banners.pack(side="bottom", fill="x", pady=(14, 0))
        h = 235 if user["role"] == "admin" else 285
        self.img_studio = theme.banner_image("studio", height=h)
        self.img_contact = theme.banner_image("contact", height=h)
        for img in (self.img_studio, self.img_contact):
            holder = tk.Frame(self.banners, bg=theme.CARD, highlightbackground=theme.BORDER,
                              highlightthickness=1)
            holder.pack(side="left", padx=(0, 12))
            tk.Label(holder, image=img, bd=0, bg=theme.CARD).pack()
        self.refresh()

    def refresh(self):
        t, y = services.today_day(), services.yesterday_day()
        self.t_title.config(text=f"JOURNÉE EN COURS  •  {services.fmt_fr_day(t)}")
        self.y_title.config(text=f"HIER  •  {services.fmt_fr_day(y)}")
        for p, day in (("t", t), ("y", y)):
            s = services.day_stats(day)
            self.cards[f"{p}_ca"].set(
                services.money(s["total"]),
                f"{config.CURRENCY} • {s['orders']} commande(s)")
            self.cards[f"{p}_dep"].set(
                services.money(s["expenses"]),
                f"{config.CURRENCY} • {s['expenses_count']} dépense(s)")
            self.cards[f"{p}_cl"].set(str(s["clients"]), "client(s) différent(s)")
        if self.month:
            m = services.period_stats(services.month_start_day(), t)
            self.month["ca"].set(services.money(m["total"]),
                                 f"{config.CURRENCY} • {m['orders']} commande(s)")
            self.month["dep"].set(services.money(m["expenses"]),
                                  f"{config.CURRENCY} • {m['expenses_count']} dépense(s)")
            self.month["cl"].set(str(m["clients"]), "client(s) différent(s)")
