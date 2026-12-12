"""Thème visuel et petits utilitaires d'interface."""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from .. import config

RED = "#D9291C"
BLUE = "#12A0D7"
DARK = "#141414"
BG = "#F4F5F7"
CARD = "#FFFFFF"
GREEN = "#1E8E3E"
ORANGE = "#E67E22"

_images = {}


def apply_theme(root: tk.Tk) -> None:
    root.configure(bg=BG)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", font=("Segoe UI", 10), background=BG)
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=CARD)
    st.configure("TLabel", background=BG, foreground=DARK)
    st.configure("Card.TLabel", background=CARD)
    st.configure("Title.TLabel", font=("Segoe UI", 18, "bold"), background=BG)
    st.configure("H2.TLabel", font=("Segoe UI", 13, "bold"), background=BG)
    st.configure("Big.TLabel", font=("Segoe UI", 22, "bold"), background=CARD,
                 foreground=RED)
    st.configure("Muted.TLabel", foreground="#666666")
    st.configure("Alert.TLabel", background="#FDECEA", foreground=RED,
                 font=("Segoe UI", 10, "bold"), padding=8)
    st.configure("TLabelframe", background=BG)
    st.configure("TLabelframe.Label", background=BG, font=("Segoe UI", 10, "bold"))
    st.configure("TNotebook", background=BG)
    st.configure("TNotebook.Tab", padding=(16, 8), font=("Segoe UI", 10, "bold"))
    st.map("TNotebook.Tab", background=[("selected", CARD)],
           foreground=[("selected", RED)])
    st.configure("TButton", padding=(12, 7))
    for name, color in (("Accent", RED), ("Blue", BLUE), ("Green", GREEN),
                        ("Orange", ORANGE), ("Dark", DARK)):
        st.configure(f"{name}.TButton", background=color, foreground="white",
                     font=("Segoe UI", 10, "bold"), padding=(14, 9), borderwidth=0)
        st.map(f"{name}.TButton",
               background=[("disabled", "#BBBBBB"), ("active", color)],
               foreground=[("disabled", "#EEEEEE")])
    st.configure("Treeview", rowheight=30, font=("Segoe UI", 10), background=CARD,
                 fieldbackground=CARD)
    st.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))


def logo_image(width: int) -> ImageTk.PhotoImage:
    key = ("logo", width)
    if key not in _images:
        img = Image.open(config.resource_path("assets/logo.png")).convert("RGB")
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
    """Petite notification en bas à droite de l'écran de l'application."""
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg=color)
    tk.Label(win, text=message, bg=color, fg="white", font=("Segoe UI", 11, "bold"),
             justify="left", wraplength=380, padx=18, pady=14).pack()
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
