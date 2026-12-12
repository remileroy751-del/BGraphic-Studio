import tkinter as tk
from tkinter import messagebox, ttk

from .. import config, services
from . import theme


class OrderForm(ttk.Frame):
    """Saisie d'une commande par la production (dimensions, client, téléphone)."""

    def __init__(self, parent, app, user, on_saved=None):
        super().__init__(parent, padding=14)
        self.app, self.user, self.on_saved = app, user, on_saved
        self.lines = []
        self.mats = {m["name"]: m for m in services.list_materials()}

        ttk.Label(self, text="Nouvelle commande d'impression", style="Title.TLabel").pack(anchor="w")
        self.closed_lbl = ttk.Label(self, style="Alert.TLabel",
                                    text="Journée clôturée : la saisie est bloquée jusqu'à demain.")

        top = ttk.LabelFrame(self, text="Client", padding=10)
        top.pack(fill="x", pady=10)
        ttk.Label(top, text="Nom du client *").grid(row=0, column=0, sticky="w")
        self.client = ttk.Entry(top, width=34)
        self.client.grid(row=1, column=0, padx=(0, 16), pady=2)
        ttk.Label(top, text="Numéro WhatsApp * (avec indicatif pays)").grid(row=0, column=1, sticky="w")
        self.phone = ttk.Entry(top, width=26)
        self.phone.grid(row=1, column=1, pady=2)
        self.phone.insert(0, config.DEFAULT_COUNTRY_CODE)

        add = ttk.LabelFrame(self, text="Ajouter une impression", padding=10)
        add.pack(fill="x")
        self.support = ttk.Combobox(add, state="readonly", width=20,
                                    values=list(self.mats.keys()))
        self.support.grid(row=1, column=0, padx=4)
        self.note = ttk.Entry(add, width=28)
        self.note.grid(row=1, column=1, padx=4)
        self.width = ttk.Entry(add, width=9)
        self.width.grid(row=1, column=2, padx=4)
        self.height = ttk.Entry(add, width=9)
        self.height.grid(row=1, column=3, padx=4)
        self.qty = ttk.Entry(add, width=7)
        self.qty.grid(row=1, column=4, padx=4)
        self.qty.insert(0, "1")
        for c, h in enumerate(("Support *", "Désignation (ex : affiche mariage)",
                               "Largeur (m)", "Hauteur (m)", "Quantité *")):
            ttk.Label(add, text=h).grid(row=0, column=c, sticky="w", padx=4)
        ttk.Button(add, text="＋ Ajouter la ligne", style="Blue.TButton",
                   command=self.add_line).grid(row=1, column=5, padx=10)
        self.support.bind("<<ComboboxSelected>>", self._support_changed)
        self.qty.bind("<Return>", lambda e: self.add_line())

        cols = ("qty", "desig", "pu", "total")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=8)
        for c, h, w in (("qty", "Qté", 70), ("desig", "Désignation", 480),
                        ("pu", "Prix unitaire", 120), ("total", "Prix total", 130)):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="w" if c == "desig" else "e")
        self.tree.pack(fill="both", expand=True, pady=10)

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="Supprimer la ligne", command=self.remove_line).pack(side="left")
        self.total_lbl = ttk.Label(bar, text="TOTAL : 0 FCFA", style="H2.TLabel")
        self.total_lbl.pack(side="left", padx=30)
        self.save_btn = ttk.Button(bar, text="✔ Enregistrer la commande",
                                   style="Accent.TButton", command=self.save)
        self.save_btn.pack(side="right")
        self.refresh()

    def refresh(self):
        self.mats = {m["name"]: m for m in services.list_materials()}
        closed = services.is_day_closed(services.today_day())
        if closed:
            self.closed_lbl.pack(fill="x", pady=6)
            self.save_btn.state(["disabled"])
        else:
            self.closed_lbl.pack_forget()
            self.save_btn.state(["!disabled"])

    def _support_changed(self, _=None):
        roll = self.mats[self.support.get()]["kind"] == "roll"
        for w in (self.width, self.height):
            w.state(["!disabled"] if roll else ["disabled"])
            if not roll:
                w.delete(0, "end")

    def add_line(self):
        name = self.support.get()
        if not name:
            messagebox.showwarning("Ligne", "Choisissez un support.")
            return
        m = self.mats[name]
        try:
            qty = int(self.qty.get())
            w = theme.parse_float(self.width.get()) if m["kind"] == "roll" else None
            h = theme.parse_float(self.height.get()) if m["kind"] == "roll" else None
            c = services.compute_line(m, qty, w, h)
        except ValueError:
            messagebox.showwarning("Ligne", "Vérifiez la quantité et les dimensions (nombres).")
            return
        except services.ServiceError as e:
            messagebox.showwarning("Ligne", str(e))
            return
        note = self.note.get().strip()
        c["designation"] = c["label"] + (f" - {note}" if note else "")
        c["note"] = note
        self.lines.append(c)
        self._redraw()
        self.note.delete(0, "end")
        self.width.delete(0, "end")
        self.height.delete(0, "end")
        self.qty.delete(0, "end")
        self.qty.insert(0, "1")

    def remove_line(self):
        sel = self.tree.selection()
        if sel:
            del self.lines[int(sel[0])]
            self._redraw()

    def _redraw(self):
        self.tree.delete(*self.tree.get_children())
        for i, c in enumerate(self.lines):
            self.tree.insert("", "end", iid=str(i), values=(
                c["qty"], c["designation"], services.money(c["unit_price"]),
                services.money(c["line_total"])))
        total = sum(c["line_total"] for c in self.lines)
        self.total_lbl.config(text=f"TOTAL : {services.money(total)} {config.CURRENCY}")

    def save(self):
        try:
            oid = services.create_order(self.user, self.client.get(), self.phone.get(), [
                {"material_id": c["material_id"], "note": c["note"], "qty": c["qty"],
                 "width": c["width"], "height": c["height"]} for c in self.lines])
        except services.ServiceError as e:
            messagebox.showwarning("Commande", str(e))
            self.refresh()
            return
        order = services.get_order(oid)
        messagebox.showinfo("Commande enregistrée",
                            f"Facture {order['invoice_no']} créée.\n"
                            "La secrétaire est notifiée.")
        self.lines.clear()
        self._redraw()
        self.client.delete(0, "end")
        self.phone.delete(0, "end")
        self.phone.insert(0, config.DEFAULT_COUNTRY_CODE)
        if self.on_saved:
            self.on_saved()
