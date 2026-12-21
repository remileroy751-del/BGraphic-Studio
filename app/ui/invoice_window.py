import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from .. import config, invoice, services, whatsapp
from . import theme


class InvoiceWindow(tk.Toplevel):
    """Facture (avec zoom) à gauche, boutons Imprimer / Envoyer au client à côté."""

    def __init__(self, parent, order_id: int):
        super().__init__(parent)
        self.configure(bg=theme.BG)
        self.order = services.get_order(order_id)
        self.title(f"Facture {self.order['invoice_no']}")
        try:
            self.path = invoice.render_invoice(order_id)
        except Exception as exc:
            messagebox.showerror("Facture", f"Impossible de générer la facture : {exc}")
            self.destroy()
            return
        self.pil = Image.open(self.path)
        self.base_h = min(780, self.winfo_screenheight() - 160)
        self.zoom = 1.0

        left = tk.Frame(self, bg="#888888", padx=4, pady=4)
        left.pack(side="left", padx=12, pady=12)
        bar = tk.Frame(left, bg="#888888")
        bar.pack(fill="x", pady=(0, 4))
        for text, cmd in (("🔍+", lambda: self.set_zoom(self.zoom * 1.25)),
                          ("🔍−", lambda: self.set_zoom(self.zoom / 1.25)),
                          ("Ajuster", lambda: self.set_zoom(1.0))):
            tk.Button(bar, text=text, command=cmd, bd=0, padx=10, pady=2).pack(side="left", padx=2)
        tk.Label(bar, text="  Ctrl + molette : zoom", bg="#888888", fg="white",
                 font=("Segoe UI", 9)).pack(side="left")
        wrap = tk.Frame(left, bg="#888888")
        wrap.pack()
        w0 = int(self.pil.width * self.base_h / self.pil.height)
        self.canvas = tk.Canvas(wrap, width=w0, height=self.base_h, bg="#888888", highlightthickness=0)
        sy = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        sx = ttk.Scrollbar(left, orient="horizontal", command=self.canvas.xview)
        self.canvas.config(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.canvas.grid(row=0, column=0)
        sy.grid(row=0, column=1, sticky="ns")
        sx.pack(fill="x")
        self.canvas.bind("<Control-MouseWheel>",
                         lambda e: self.set_zoom(self.zoom * (1.15 if e.delta > 0 else 1 / 1.15)))
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 * (e.delta // 120), "units"))
        self.set_zoom(1.0)

        right = ttk.Frame(self, padding=16)
        right.pack(side="left", fill="y", pady=12, padx=(0, 12))
        o = self.order
        ttk.Label(right, text=f"Facture N° {o['invoice_no']}", style="H2.TLabel").pack(anchor="w")
        info = (f"Client : {o['client_name']}\nWhatsApp : {o['client_phone']}\n"
                f"Total : {services.money(o['total'])} {config.CURRENCY}\n\n"
                f"Saisi par : {o['created_by_name']}\n"
                f"le {services.fmt_local(o['created_at'])}")
        ttk.Label(right, text=info, justify="left").pack(anchor="w", pady=12)
        ttk.Button(right, text="🖨  Imprimer", style="Dark.TButton",
                   command=self.print_it).pack(fill="x", pady=6)
        ttk.Button(right, text="📲  Envoyer au client\n(WhatsApp Desktop, facture en PNG)",
                   style="Green.TButton", command=self.send_it).pack(fill="x", pady=6)
        ttk.Button(right, text="Fermer", command=self.destroy).pack(side="bottom", fill="x")
        self.transient(parent)

    def set_zoom(self, z: float):
        self.zoom = max(0.5, min(z, 4.0))
        h = int(self.base_h * self.zoom)
        w = int(self.pil.width * h / self.pil.height)
        self.photo = ImageTk.PhotoImage(self.pil.resize((w, h), Image.LANCZOS))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.canvas.config(scrollregion=(0, 0, w, h))

    def print_it(self):
        try:
            invoice.print_invoice(self.path)
        except services.ServiceError as e:
            messagebox.showerror("Impression", str(e), parent=self)

    def send_it(self):
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            msg = whatsapp.send_invoice(self.order["client_phone"], self.path)
        except services.ServiceError as e:
            self.config(cursor="")
            messagebox.showerror("WhatsApp", str(e), parent=self)
            return
        self.config(cursor="")
        theme.toast(self.master, msg, theme.GREEN, 12000)
