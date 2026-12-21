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

        # bas de page : logo, activité et contacts (s'adapte à la place disponible)
        self.brand = tk.Canvas(self, bg=theme.CARD, height=230, bd=0, highlightthickness=1,
                               highlightbackground=theme.BORDER)
        self.brand.pack(fill="both", expand=True, pady=(14, 0))
        self.brand.bind("<Configure>", self._draw_brand)
        self.refresh()

    def _draw_brand(self, event):
        """Logo centré, avec le texte aligné en dessous."""
        c, w, h = self.brand, event.width, event.height
        c.delete("all")
        cx = w // 2
        # textes d'abord : leur hauteur réelle détermine la taille du logo
        items = [
            c.create_text(cx, 0, anchor="n", fill=theme.DARK, font=("Segoe UI Black", 15),
                          text="INFOGRAPHIE  -  IMPRIMERIE  -  PUB"),
            c.create_text(cx, 0, anchor="n", fill=theme.RED, font=("Segoe UI Semibold", 13),
                          text="+228 98 05 05 50  /  90 32 70 00"),
            c.create_text(cx, 0, anchor="n", fill=theme.MUTED, font=("Segoe UI Semibold", 11),
                          text="Baguida - TOGO"),
        ]
        heights = [c.bbox(i)[3] - c.bbox(i)[1] for i in items]
        gaps = (6, 14, 2)                       # au-dessus de chaque ligne
        text_h = sum(heights) + sum(gaps)
        ratio = 326 / 1080                      # proportions de assets/logo.png
        logo_w = int(min(480, w - 40, (h - text_h - 20) / ratio))
        logo_w = max(logo_w // 10 * 10, 160)
        self.img_logo = theme.logo_image(logo_w)
        logo_h = self.img_logo.height()
        y = max((h - logo_h - text_h) // 2, 4)
        c.create_image(cx, y, anchor="n", image=self.img_logo)
        y += logo_h
        for item, gap, height in zip(items, gaps, heights):
            y += gap
            c.coords(item, cx, y)
            y += height
        # petit filet tricolore (couleurs du logo) entre l'activité et les numéros
        line_y = c.coords(items[1])[1] - gaps[1] // 2
        for i, color in enumerate((theme.CYAN, theme.MAGENTA, theme.YELLOW)):
            x = cx - 90 + i * 60
            c.create_rectangle(x, line_y - 1, x + 60, line_y + 2, fill=color, width=0)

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
