import tkinter as tk
from datetime import datetime
from tkinter import ttk

from .. import config, services
from . import theme


def _fmt_day(day: str) -> str:
    return datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y")


class DashboardPage(ttk.Frame):
    """Tableau de bord : comptes de la journée en cours et d'hier (même ligne)."""

    def __init__(self, parent, user):
        super().__init__(parent, padding=(26, 20))
        self.user = user
        self.head = theme.page_header(self, "Tableau de Bord",
                                      f"Bienvenue {user['name']} — vue d'ensemble de l'activité")

        # ---- ligne unique : [CA aujourd'hui][Clients aujourd'hui][CA hier][Clients hier]
        row = tk.Frame(self, bg=theme.BG)
        row.pack(fill="x")
        for c in range(4):
            row.columnconfigure(c, weight=1, uniform="cards")
        self.t_title = tk.Label(row, bg=theme.BG, fg=theme.RED, font=("Segoe UI Black", 12),
                                anchor="w")
        self.t_title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self.y_title = tk.Label(row, bg=theme.BG, fg=theme.BLUE_DARK,
                                font=("Segoe UI Black", 12), anchor="w")
        self.y_title.grid(row=0, column=2, columnspan=2, sticky="w", pady=(0, 6), padx=(8, 0))
        self.cards = {
            "t_ca": theme.StatCard(row, "Chiffre d'affaires", "💰", theme.RED),
            "t_cl": theme.StatCard(row, "Clients servis", "👥", theme.MAGENTA),
            "y_ca": theme.StatCard(row, "Chiffre d'affaires", "💰", theme.BLUE),
            "y_cl": theme.StatCard(row, "Clients servis", "👥", theme.GREEN),
        }
        for c, key in enumerate(("t_ca", "t_cl", "y_ca", "y_cl")):
            self.cards[key].grid(row=1, column=c, sticky="nsew",
                                 padx=(0 if c == 0 else 8, 0))

        # ---- directeur : ligne supplémentaire du mois en cours
        self.month = None
        if user["role"] == "admin":
            mrow = tk.Frame(self, bg=theme.BG)
            mrow.pack(fill="x", pady=(14, 0))
            tk.Label(mrow, text="MOIS EN COURS", bg=theme.BG, fg=theme.DARK,
                     font=("Segoe UI Black", 12)).pack(anchor="w", pady=(0, 6))
            inner = tk.Frame(mrow, bg=theme.BG)
            inner.pack(fill="x")
            for c in range(4):
                inner.columnconfigure(c, weight=1, uniform="m")
            self.month = {
                "ca": theme.StatCard(inner, "Chiffre d'affaires du mois", "📈", theme.DARK),
                "cl": theme.StatCard(inner, "Clients du mois", "👥", theme.ORANGE),
            }
            self.month["ca"].grid(row=0, column=0, columnspan=2, sticky="nsew")
            self.month["cl"].grid(row=0, column=2, columnspan=2, sticky="nsew", padx=(8, 0))

        # ---- bannières recadrées en bas du tableau de bord
        self.banners = tk.Frame(self, bg=theme.BG)
        self.banners.pack(side="bottom", fill="x", pady=(14, 0))
        h = 250 if user["role"] == "admin" else 285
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
        self.t_title.config(text=f"JOURNÉE EN COURS  •  {_fmt_day(t)}")
        self.y_title.config(text=f"HIER  •  {_fmt_day(y)}")
        for prefix, day in (("t", t), ("y", y)):
            s = services.day_stats(day)
            self.cards[f"{prefix}_ca"].set(
                f"{services.money(s['total'])} {config.CURRENCY}",
                f"{s['orders']} commande(s) • {s['done']} terminée(s)")
            self.cards[f"{prefix}_cl"].set(
                str(s["clients"]), "client(s) différent(s) servi(s)")
        if self.month:
            m = services.period_stats(services.month_start_day(), t)
            self.month["ca"].set(f"{services.money(m['total'])} {config.CURRENCY}",
                                 f"{m['orders']} commande(s)")
            self.month["cl"].set(str(m["clients"]), "client(s) différent(s)")
