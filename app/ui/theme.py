"""Thème moderne (couleurs du logo) et composants d'interface réutilisables."""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from .. import config

# ---- palette tirée du logo B-Graphic Studio
RED = "#D9291C"
RED_DARK = "#B01E13"
BLUE = "#12A0D7"
BLUE_DARK = "#0C7FAD"
DARK = "#141414"
SIDEBAR = "#17181C"
SIDEBAR_HOVER = "#24262C"
SIDEBAR_ACTIVE = "#2E3038"
BG = "#F1F3F8"
CARD = "#FFFFFF"
BORDER = "#E1E5EE"
GREEN = "#1E9E4A"
ORANGE = "#F08C00"
MAGENTA = "#E6007E"
CYAN = "#00AEEF"
YELLOW = "#FFD400"
MUTED = "#6B7280"

# ---- polices bien grasses et lisibles
F_BASE = ("Segoe UI", 11)
F_BOLD = ("Segoe UI Semibold", 11)
F_TITLE = ("Segoe UI Black", 24)
F_H2 = ("Segoe UI Black", 14)
F_NAV = ("Segoe UI Semibold", 12)
F_NUM = ("Segoe UI Semibold", 17)

_images = {}


def apply_theme(root: tk.Tk) -> None:
    root.configure(bg=BG)
    root.option_add("*Font", F_BASE)
    root.option_add("*TCombobox*Listbox.font", F_BASE)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", font=F_BASE, background=BG, foreground=DARK)
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=CARD)
    st.configure("TLabel", background=BG, foreground=DARK, font=F_BASE)
    st.configure("Card.TLabel", background=CARD, font=F_BASE)
    st.configure("Title.TLabel", font=F_TITLE, background=BG)
    st.configure("H2.TLabel", font=F_H2, background=BG)
    st.configure("Big.TLabel", font=F_NUM, background=CARD, foreground=RED)
    st.configure("Muted.TLabel", foreground=MUTED, font=("Segoe UI", 10))
    st.configure("Alert.TLabel", background="#FDECEA", foreground=RED_DARK,
                 font=F_BOLD, padding=10)
    st.configure("TLabelframe", background=BG, bordercolor=BORDER)
    st.configure("TLabelframe.Label", background=BG, font=("Segoe UI Black", 11),
                 foreground=RED)
    st.configure("TNotebook", background=BG, borderwidth=0)
    st.configure("TNotebook.Tab", padding=(18, 9), font=F_BOLD)
    st.map("TNotebook.Tab", background=[("selected", CARD)],
           foreground=[("selected", RED)])
    st.configure("TEntry", padding=7, font=F_BASE, fieldbackground="white",
                 bordercolor=BORDER)
    st.configure("TCombobox", padding=6, font=F_BASE, fieldbackground="white")
    st.configure("TCheckbutton", background=BG, font=F_BASE)
    st.configure("TButton", padding=(14, 9), font=F_BOLD, background="#E5E8EF",
                 borderwidth=0)
    st.map("TButton", background=[("active", "#D4D9E4")])
    for name, color, hover in (("Accent", RED, RED_DARK), ("Blue", BLUE, BLUE_DARK),
                               ("Green", GREEN, "#167B3A"), ("Orange", ORANGE, "#C97200"),
                               ("Dark", DARK, "#33343A"), ("Magenta", MAGENTA, "#B8005F")):
        st.configure(f"{name}.TButton", background=color, foreground="white",
                     font=("Segoe UI Semibold", 10), padding=(18, 11), borderwidth=0)
        st.map(f"{name}.TButton",
               background=[("disabled", "#C7CBD4"), ("active", hover)],
               foreground=[("disabled", "#F3F4F6")])
    st.configure("Treeview", rowheight=36, font=F_BASE, background=CARD,
                 fieldbackground=CARD, bordercolor=BORDER, borderwidth=1)
    st.map("Treeview", background=[("selected", "#FBD9D5")],
           foreground=[("selected", DARK)])
    st.configure("Treeview.Heading", font=("Segoe UI Semibold", 10), background=DARK,
                 foreground="white", padding=(8, 9), relief="flat")
    st.map("Treeview.Heading", background=[("active", "#2C2D33")])


# ------------------------------------------------------------------ images
def logo_image(width: int) -> ImageTk.PhotoImage:
    key = ("logo", width)
    if key not in _images:
        img = Image.open(config.resource_path("assets/logo.png")).convert("RGB")
        img = img.resize((width, int(img.height * width / img.width)), Image.LANCZOS)
        _images[key] = ImageTk.PhotoImage(img)
    return _images[key]


def banner_image(name: str, height: int = None, width: int = None) -> ImageTk.PhotoImage:
    """Image recadrée des bannières (assets/banner_<name>.jpg) à une hauteur ou largeur."""
    key = ("banner", name, height, width)
    if key not in _images:
        img = Image.open(config.resource_path(f"assets/banner_{name}.jpg")).convert("RGB")
        if height:
            img = img.resize((int(img.width * height / img.height), height), Image.LANCZOS)
        elif width:
            img = img.resize((width, int(img.height * width / img.width)), Image.LANCZOS)
        _images[key] = ImageTk.PhotoImage(img)
    return _images[key]


def parse_float(text: str) -> float:
    return float(str(text).strip().replace(",", ".").replace(" ", ""))


def copy_text(widget: tk.Misc, text: str) -> None:
    widget.clipboard_clear()
    widget.clipboard_append(text)
    widget.update()


def toast(root: tk.Misc, message: str, color: str = DARK, ms: int = 9000) -> None:
    """Notification en bas à droite de la fenêtre."""
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg=color)
    tk.Frame(win, bg=YELLOW, height=4).pack(fill="x")
    tk.Label(win, text=message, bg=color, fg="white", font=("Segoe UI Semibold", 11),
             justify="left", wraplength=400, padx=20, pady=16).pack()
    win.update_idletasks()
    x = root.winfo_rootx() + root.winfo_width() - win.winfo_width() - 24
    y = root.winfo_rooty() + root.winfo_height() - win.winfo_height() - 56
    win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    win.bind("<Button-1>", lambda e: win.destroy())
    win.after(ms, lambda: win.winfo_exists() and win.destroy())
    try:
        import winsound
        winsound.MessageBeep()
    except Exception:
        pass


# ------------------------------------------------------------- composants
class Stripe(tk.Canvas):
    """Bande tricolore cyan / magenta / jaune, comme sous le logo."""

    def __init__(self, parent, height=5, **kw):
        super().__init__(parent, height=height, highlightthickness=0, bd=0, **kw)
        self.bind("<Configure>", self._draw)

    def _draw(self, _=None):
        self.delete("all")
        w, h = self.winfo_width(), int(self["height"])
        third = w / 3
        for i, c in enumerate((CYAN, MAGENTA, YELLOW)):
            self.create_rectangle(i * third, 0, (i + 1) * third + 1, h, fill=c, width=0)


class StatCard(tk.Frame):
    """Carte chiffre-clé : bandeau de couleur, titre, chiffre (couleur au choix)."""

    def __init__(self, parent, title: str, icon: str, color: str, value_color: str = None,
                 compact: bool = False):
        super().__init__(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        tk.Frame(self, bg=color, height=6).pack(fill="x")
        body = tk.Frame(self, bg=CARD, padx=12 if compact else 18, pady=10)
        body.pack(fill="both", expand=True)
        head = tk.Frame(body, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text=icon, bg=CARD, fg=color,
                 font=("Segoe UI Emoji", 13 if compact else 18)).pack(side="left")
        tk.Label(head, text=title, bg=CARD, fg="#444",
                 font=("Segoe UI Semibold", 10 if compact else 11)).pack(side="left", padx=6)
        self.value = tk.Label(body, text="0", bg=CARD, fg=value_color or color,
                              font=("Segoe UI Semibold", 17 if compact else 24), anchor="w")
        self.value.pack(fill="x", pady=(6, 0))
        self.sub = tk.Label(body, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 9),
                            anchor="w")
        self.sub.pack(fill="x")

    def set(self, value: str, sub: str = ""):
        self.value.config(text=value)
        self.sub.config(text=sub)


class NavButton(tk.Frame):
    """Bouton du menu latéral gauche."""

    def __init__(self, parent, text: str, command):
        super().__init__(parent, bg=SIDEBAR, cursor="hand2")
        self.active = False
        self.bar = tk.Frame(self, width=6, bg=SIDEBAR)
        self.bar.pack(side="left", fill="y")
        self.lbl = tk.Label(self, text=text, bg=SIDEBAR, fg="white", font=F_NAV,
                            anchor="w", padx=16, pady=15)
        self.lbl.pack(side="left", fill="x", expand=True)
        for w in (self, self.lbl, self.bar):
            w.bind("<Button-1>", lambda e: command())
            w.bind("<Enter>", lambda e: self._paint(True))
            w.bind("<Leave>", lambda e: self._paint(False))

    def _paint(self, hover: bool):
        bg = SIDEBAR_ACTIVE if self.active else (SIDEBAR_HOVER if hover else SIDEBAR)
        for w in (self, self.lbl):
            w.config(bg=bg)
        self.bar.config(bg=RED if self.active else bg)

    def set_active(self, on: bool):
        self.active = on
        self._paint(False)

    def set_text(self, text: str):
        self.lbl.config(text=text)


class PillTabs(ttk.Frame):
    """Sous-onglets en « pilules » ; les pages sont affichées dans la zone du dessous."""

    def __init__(self, parent):
        super().__init__(parent)
        self.bar = tk.Frame(self, bg=BG)
        self.bar.pack(fill="x", pady=(0, 12))
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.items = {}      # nom -> (label_widget, frame)
        self.current = None

    def add(self, name: str, frame: tk.Misc):
        lbl = tk.Label(self.bar, text=name, font=("Segoe UI Semibold", 11), padx=18, pady=9,
                       cursor="hand2", bg=CARD, fg=DARK, highlightbackground=BORDER,
                       highlightthickness=1)
        lbl.pack(side="left", padx=(0, 8))
        lbl.bind("<Button-1>", lambda e, n=name: self.select(n))
        self.items[name] = (lbl, frame)
        if self.current is None:
            self.select(name)

    def select(self, name: str):
        for n, (lbl, frame) in self.items.items():
            if n == name:
                lbl.config(bg=RED, fg="white", highlightbackground=RED)
                frame.pack(in_=self.body, fill="both", expand=True)
            else:
                lbl.config(bg=CARD, fg=DARK, highlightbackground=BORDER)
                frame.pack_forget()
        self.current = name
        frame = self.items[name][1]
        if hasattr(frame, "refresh"):
            frame.refresh()

    def current_frame(self):
        return self.items[self.current][1] if self.current else None


def page_header(parent, title: str, subtitle: str = ""):
    head = tk.Frame(parent, bg=BG)
    head.pack(fill="x", pady=(0, 6))
    tk.Label(head, text=title, bg=BG, fg=DARK, font=F_TITLE).pack(anchor="w")
    if subtitle:
        tk.Label(head, text=subtitle, bg=BG, fg=MUTED,
                 font=("Segoe UI", 11)).pack(anchor="w")
    Stripe(head, height=5, bg=BG).pack(fill="x", pady=(8, 10))
    return head
