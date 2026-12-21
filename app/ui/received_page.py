import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import clientsvc, config, db, services
from . import theme
from .invoice_window import InvoiceWindow


def _size(n) -> str:
    n = n or 0
    return f"{n / 1048576:.1f} Mo" if n >= 1048576 else f"{max(n // 1024, 1)} Ko"


class ReceivedPage(ttk.Frame):
    """« Commandes reçues » : commandes envoyées par les clients depuis leur application."""

    def __init__(self, parent, app, user):
        super().__init__(parent, padding=(26, 20))
        self.app, self.user = app, user
        theme.page_header(self, "Commandes reçues",
                          "Images envoyées par les clients — téléchargez-les puis saisissez leurs vraies dimensions")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="📂  Ouvrir / traiter la commande", style="Accent.TButton",
                   command=self.open_detail).pack(side="left")
        self.count = ttk.Label(bar, style="Muted.TLabel")
        self.count.pack(side="right")

        cols = ("date", "client", "phone", "support", "files", "status")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        for c, h, w, a in (("date", "Date et heure", 150, "center"), ("client", "Client", 200, "w"),
                           ("phone", "Téléphone", 140, "w"), ("support", "Support choisi", 140, "w"),
                           ("files", "Images", 70, "center"), ("status", "Statut", 220, "center")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.tag_configure("received", background="#FFF1D6")
        self.tree.tag_configure("done", background="#E6F4EA")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.open_detail())
        self.refresh()

    def refresh(self):
        sel = self.tree.selection()
        rows = clientsvc.received_orders()
        self.tree.delete(*self.tree.get_children())
        for r in rows:
            tag = "received" if r["status"] == "received" else ("done" if r["label"] == "Terminée" else "")
            self.tree.insert("", "end", iid=r["id"], tags=(tag,), values=(
                services.fmt_local(r["created_at"], False), r["client_name"], r["client_phone"],
                r["support"], r["nfiles"], r["label"]))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        self.count.config(text=f"{len(rows)} commande(s) • {clientsvc.pending_count()} à facturer")

    def open_detail(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Commandes reçues", "Sélectionnez d'abord une commande.")
            return
        ReceivedDetail(self.winfo_toplevel(), self.user, sel[0], self.refresh)


class ReceivedDetail(tk.Toplevel):
    def __init__(self, parent, user, co_id, on_done):
        super().__init__(parent)
        self.user, self.co_id, self.on_done = user, co_id, on_done
        self.co = db.fetchone("SELECT * FROM cl_orders WHERE id=?", (co_id,))
        self.files = clientsvc.files_of(co_id)
        self.title(f"Commande de {self.co['client_name']}")
        self.configure(bg=theme.BG)
        self.geometry("960x680")
        self.transient(parent)

        outer = ttk.Frame(self, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text=self.co["client_name"], style="H2.TLabel").pack(anchor="w")
        info = (f"Téléphone : {self.co['client_phone']}   •   Supports : {self.co['support']}   •   "
                f"Reçue le {services.fmt_local(self.co['created_at'], False)}")
        ttk.Label(outer, text=info, style="Muted.TLabel").pack(anchor="w", pady=(2, 0))
        if self.co["note"]:
            ttk.Label(outer, text="Message du client : " + self.co["note"], wraplength=880).pack(anchor="w", pady=4)

        # ---- fichiers
        box = ttk.LabelFrame(outer, text="  IMAGES ENVOYÉES (format d'origine)  ", padding=10)
        box.pack(fill="x", pady=(10, 8))
        self.tree = ttk.Treeview(box, columns=("name", "support", "qty", "size"), show="headings",
                                 height=min(max(len(self.files), 2), 5), selectmode="extended")
        for c, h, w, a in (("name", "Fichier", 330, "w"), ("support", "Format / support demandé", 210, "w"),
                           ("qty", "Copies", 70, "center"), ("size", "Taille", 90, "e")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        for f in self.files:
            self.tree.insert("", "end", iid=f["id"], values=(f["file_name"], f["support"] or "",
                                                              f["qty"] or 1, _size(f["size_bytes"])))
        self.tree.pack(fill="x")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="⬇ Télécharger la sélection", style="Blue.TButton",
                   command=lambda: self.download(selected=True)).pack(side="left")
        ttk.Button(row, text="⬇ Tout télécharger", style="Blue.TButton",
                   command=lambda: self.download(selected=False)).pack(side="left", padx=6)
        ttk.Button(row, text="👁 Ouvrir", command=self.open_one).pack(side="left")

        # ---- facture
        self.form_box = ttk.LabelFrame(outer, text="  FACTURE : dimensions réelles de chaque image  ", padding=10)
        self.form_box.pack(fill="both", expand=True)
        if self.co["status"] == "received" and user["role"] in ("production", "admin"):
            self._build_form()
        else:
            if self.co["status"] == "invoiced":
                txt = f"Facture établie : {self.co['invoice_no']} (par {self.co['invoiced_by'] or '—'}). " \
                      "Le client la voit dans son application."
            else:
                txt = "Seules la production et le directeur peuvent établir la facture."
            ttk.Label(self.form_box, text=txt).pack(anchor="w")
            if self.co["invoice_no"]:
                o = db.fetchone("SELECT id FROM orders WHERE invoice_no=?", (self.co["invoice_no"],))
                if o:
                    ttk.Button(self.form_box, text="🧾 Voir la facture", style="Dark.TButton",
                               command=lambda: InvoiceWindow(self, o["id"])).pack(anchor="w", pady=8)

    # ------------------------------------------------------------------ fichiers
    def _chosen(self, selected):
        ids = self.tree.selection() if selected else [f["id"] for f in self.files]
        if not ids:
            messagebox.showinfo("Fichiers", "Sélectionnez d'abord un ou plusieurs fichiers.", parent=self)
            return []
        return [f for f in self.files if f["id"] in ids]

    def download(self, selected):
        chosen = self._chosen(selected)
        if not chosen:
            return
        folder = filedialog.askdirectory(title="Dossier de destination", parent=self)
        if not folder:
            return
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            for f in chosen:
                clientsvc.download_file(f, folder)
        except services.ServiceError as e:
            self.config(cursor="")
            messagebox.showerror("Téléchargement", str(e), parent=self)
            return
        self.config(cursor="")
        messagebox.showinfo("Téléchargement", f"{len(chosen)} fichier(s) enregistré(s) dans :\n{folder}", parent=self)
        try:
            os.startfile(folder)             # type: ignore[attr-defined]
        except Exception:
            pass

    def open_one(self):
        chosen = self._chosen(True)
        if not chosen:
            return
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            clientsvc.open_file(chosen[0])
        except services.ServiceError as e:
            messagebox.showerror("Ouverture", str(e), parent=self)
        self.config(cursor="")

    # ------------------------------------------------------------------ facture
    def _build_form(self):
        mats = services.list_materials()
        self.mats = {m["name"]: m for m in mats}
        names = [m["name"] for m in mats]
        for c, h in enumerate(("Image", "Support", "Largeur (m)", "Hauteur (m)", "Qté")):
            ttk.Label(self.form_box, text=h, style="Muted.TLabel").grid(row=0, column=c, sticky="w", padx=4)
        self.rows = []
        for i, f in enumerate(self.files, 1):
            ttk.Label(self.form_box, text=f["file_name"][:38]).grid(row=i, column=0, sticky="w", padx=4, pady=3)
            cb = ttk.Combobox(self.form_box, values=names, state="readonly", width=18)
            cb.set(f["support"] if f["support"] in names else (names[0] if names else ""))
            cb.grid(row=i, column=1, padx=4)
            w, h, q = (ttk.Entry(self.form_box, width=10), ttk.Entry(self.form_box, width=10),
                       ttk.Entry(self.form_box, width=6))
            w.grid(row=i, column=2, padx=4)
            h.grid(row=i, column=3, padx=4)
            q.grid(row=i, column=4, padx=4)
            q.insert(0, str(f["qty"] or 1))
            self.rows.append((f, cb, w, h, q))
        ttk.Label(self.form_box, style="Muted.TLabel",
                  text="Largeur / hauteur : uniquement pour les supports au mètre. La facture sera visible "
                       "par le client dans son application.").grid(row=len(self.files) + 1, column=0,
                                                                   columnspan=6, sticky="w", pady=(8, 4))
        ttk.Button(self.form_box, text="✔  ENREGISTRER LA FACTURE", style="Accent.TButton",
                   command=self.save).grid(row=len(self.files) + 2, column=0, columnspan=3, sticky="w", pady=6)

    def save(self):
        lines = []
        for f, cb, w, h, q in self.rows:
            m = self.mats.get(cb.get())
            if not m:
                messagebox.showwarning("Facture", "Choisissez le support de chaque image.", parent=self)
                return
            try:
                qty = int(q.get())
                if m["kind"] == "roll":
                    width, height = theme.parse_float(w.get()), theme.parse_float(h.get())
                else:
                    width = height = None
            except ValueError:
                messagebox.showwarning("Facture", f"Vérifiez les nombres de « {f['file_name']} ».", parent=self)
                return
            name = os.path.splitext(f["file_name"])[0]
            lines.append({"material_name": m["name"], "note": name, "qty": qty,
                          "width": width, "height": height})
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            inv = clientsvc.register_invoice(self.user, self.co_id, lines)
        except services.ServiceError as e:
            self.config(cursor="")
            messagebox.showwarning("Facture", str(e), parent=self)
            return
        self.config(cursor="")
        messagebox.showinfo("Facture établie", f"Facture {inv} enregistrée.\nLe client la voit dans son application.",
                            parent=self)
        self.on_done()
        self.destroy()
