import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from .. import config, invoice, services, whatsapp
from . import theme


class InvoiceWindow(tk.Toplevel):
    """Facture à gauche, boutons Imprimer / Envoyer au client à côté."""

    def __init__(self, parent, order_id: int):
        super().__init__(parent)
        self.title("Facture")
        self.configure(bg=theme.BG)
        self.order = services.get_order(order_id)
        self.title(f"Facture {self.order['invoice_no']}")
        try:
            self.path = invoice.render_invoice(order_id)
        except Exception as exc:
            messagebox.showerror("Facture", f"Impossible de générer la facture : {exc}")
            self.destroy()
            return
        img = Image.open(self.path)
        h = min(780, self.winfo_screenheight() - 140)
        w = int(img.width * h / img.height)
        self.photo = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))

        left = tk.Frame(self, bg="#888888", padx=6, pady=6)
        left.pack(side="left", padx=12, pady=12)
        tk.Label(left, image=self.photo, bd=0).pack()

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
        ttk.Button(right, text="Fermer", command=self.destroy).pack(
            side="bottom", fill="x")
        self.transient(parent)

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
