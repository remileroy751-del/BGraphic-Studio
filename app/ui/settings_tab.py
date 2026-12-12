from tkinter import ttk

from .. import config, services


class SettingsTab(ttk.Frame):
    """Paramètres du secrétariat / de la production : CA d'aujourd'hui et d'hier uniquement."""

    def __init__(self, parent, user):
        super().__init__(parent, padding=16)
        self.user = user
        ttk.Label(self, text="Paramètres", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self, text="Chiffre d'affaires", style="H2.TLabel").pack(anchor="w", pady=(14, 8))
        row = ttk.Frame(self)
        row.pack(anchor="w")
        self.cards = {}
        for key, title in (("today", "Aujourd'hui"), ("yesterday", "Hier")):
            card = ttk.Frame(row, style="Card.TFrame", padding=20)
            card.pack(side="left", padx=(0, 16))
            ttk.Label(card, text=title, style="Card.TLabel").pack(anchor="w")
            val = ttk.Label(card, style="Big.TLabel")
            val.pack(anchor="w")
            sub = ttk.Label(card, style="Card.TLabel", foreground="#666")
            sub.pack(anchor="w")
            self.cards[key] = (val, sub)
        ttk.Label(self, text=f"Connecté : {user['name']}  •  Dossier de données : "
                             f"{config.data_dir()}", style="Muted.TLabel").pack(
            anchor="w", pady=24)
        self.refresh()

    def refresh(self):
        for key, day in (("today", services.today_day()),
                         ("yesterday", services.yesterday_day())):
            r = services.revenue(day, day)
            val, sub = self.cards[key]
            val.config(text=f"{services.money(r['total'])} {config.CURRENCY}")
            sub.config(text=f"{r['count']} commande(s)")
