import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import config, reports, services
from . import theme


class ReportsPage(ttk.Frame):
    """Tri et export PDF. Directeur : sans limite. Secrétariat/production : 7 jours en arrière."""

    def __init__(self, parent, app, user):
        super().__init__(parent, padding=(26, 20))
        self.user = user
        self.admin = user["role"] == "admin"
        sub = ("Triez par période, statut, employé ou client puis exportez en PDF" if self.admin
               else f"Rapports PDF limités aux {services.STAFF_HISTORY_DAYS} derniers jours "
                    f"(à partir du {services.fmt_fr_day(services.min_day_for(user))})")
        theme.page_header(self, "Rapports PDF", sub)

        card = tk.Frame(self, bg=theme.CARD, highlightbackground=theme.BORDER,
                        highlightthickness=1, padx=18, pady=14)
        card.pack(fill="x")
        kinds = reports.kinds_for(user)
        self.kind_keys = [k for k, _ in kinds]

        def lab(text, r, c):
            tk.Label(card, text=text, bg=theme.CARD, fg=theme.MUTED, font=("Segoe UI", 10)
                     ).grid(row=r, column=c, sticky="w", padx=(0, 14))

        lab("Type de rapport", 0, 0)
        self.kind = ttk.Combobox(card, state="readonly", width=34, values=[l for _, l in kinds])
        self.kind.current(0)
        self.kind.grid(row=1, column=0, padx=(0, 14), pady=(2, 10))
        self.kind.bind("<<ComboboxSelected>>", lambda e: self._kind_changed())
        lab("Statut", 0, 1)
        self.status = ttk.Combobox(card, state="readonly", width=16,
                                   values=list(reports.STATUS_KEYS.keys()))
        self.status.current(0)
        self.status.grid(row=1, column=1, padx=(0, 14), pady=(2, 10))
        lab("Saisi par", 0, 2)
        self.employee = ttk.Combobox(card, state="readonly", width=18)
        self.employee.grid(row=1, column=2, padx=(0, 14), pady=(2, 10))
        lab("Client (nom ou numéro)", 0, 3)
        self.client = ttk.Entry(card, width=22)
        self.client.grid(row=1, column=3, pady=(2, 10))

        lab("Du (jj/mm/aaaa)", 2, 0)
        lab("Au (jj/mm/aaaa)", 2, 1)
        self.d_from = ttk.Entry(card, width=16)
        self.d_to = ttk.Entry(card, width=16)
        self.d_from.grid(row=3, column=0, sticky="w", pady=(2, 0))
        self.d_to.grid(row=3, column=1, sticky="w", pady=(2, 0))
        presets = ttk.Frame(card, style="Card.TFrame")
        presets.grid(row=3, column=2, columnspan=3, sticky="w")
        items = [("Aujourd'hui", 0, 0), ("Hier", -1, -1), ("7 derniers jours", -6, 0)]
        if self.admin:
            items += [("Ce mois", "month", 0), ("Mois dernier", "lastmonth", 0)]
        for text, a, b in items:
            ttk.Button(presets, text=text, command=lambda a=a, b=b: self.preset(a, b)).pack(
                side="left", padx=(0, 6))

        act = ttk.Frame(self)
        act.pack(fill="x", pady=12)
        ttk.Button(act, text="🔍  Afficher les résultats", style="Blue.TButton",
                   command=self.search).pack(side="left")
        ttk.Button(act, text="📄  Exporter en PDF", style="Accent.TButton",
                   command=self.export).pack(side="left", padx=10)
        self.info = ttk.Label(act, style="Muted.TLabel")
        self.info.pack(side="left", padx=10)

        self.tree = ttk.Treeview(self, show="headings", height=10)
        self.tree.pack(fill="both", expand=True)
        self.total_lbl = ttk.Label(self, style="H2.TLabel")
        self.total_lbl.pack(anchor="e", pady=(8, 0))
        self.preset(0, 0)
        self._kind_changed()

    # ------------------------------------------------------------------ filtres
    def refresh(self):
        names = ["Tous"] + services.employee_names()
        cur = self.employee.get()
        self.employee.config(values=names)
        self.employee.set(cur if cur in names else "Tous")

    def _kind(self):
        return self.kind_keys[self.kind.current()]

    def _kind_changed(self):
        k = self._kind()
        inv = k in ("invoices", "invoices_full")
        self.status.config(state="readonly" if inv else "disabled")
        self.client.config(state="normal" if inv else "disabled")
        self.employee.config(state="readonly" if k != "summary" else "disabled")
        self.refresh()
        self.tree.delete(*self.tree.get_children())
        self.total_lbl.config(text="")

    def preset(self, a, b):
        t = services.today_day()
        if a == "month":
            d1, d2 = services.month_start_day(), t
        elif a == "lastmonth":
            first = services.month_start_day()
            from datetime import datetime, timedelta
            end = datetime.strptime(first, "%Y-%m-%d") - timedelta(days=1)
            d1, d2 = end.strftime("%Y-%m-01"), end.strftime("%Y-%m-%d")
        else:
            d1, d2 = services.day_offset(a), services.day_offset(b)
        for e, v in ((self.d_from, d1), (self.d_to, d2)):
            e.delete(0, "end")
            e.insert(0, services.fmt_fr_day(v))

    def _dataset(self):
        d1 = services.parse_fr_date(self.d_from.get())
        d2 = services.parse_fr_date(self.d_to.get())
        emp = self.employee.get()
        return reports.dataset(
            self.user, self._kind(), d1, d2,
            status=reports.STATUS_KEYS.get(self.status.get()) if self.status.instate(["!disabled"]) else None,
            employee=None if emp in ("", "Tous") else emp,
            client=self.client.get() if self.client.instate(["!disabled"]) else None)

    # ------------------------------------------------------------------ actions
    def search(self):
        try:
            ds = self._dataset()
        except services.ServiceError as e:
            messagebox.showwarning("Rapport", str(e))
            return None
        cols = [f"c{i}" for i in range(len(ds["columns"]))]
        self.tree.config(columns=cols)
        for c, (h, w, al) in zip(cols, ds["columns"]):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=int(w * 8), anchor="e" if al == "r" else "w")
        self.tree.delete(*self.tree.get_children())
        for r in ds["rows"]:
            self.tree.insert("", "end", values=r)
        label, vals = ds["totals"]
        last = ds["columns"][max(vals)][0]
        self.total_lbl.config(text=f"{len(ds['rows'])} ligne(s)  •  {label} {last} : "
                                   f"{vals[max(vals)]}")
        self.info.config(text="")
        return ds

    def export(self):
        ds = self.search()
        if ds is None:
            return
        if not ds["rows"]:
            messagebox.showinfo("Rapport", "Aucun résultat pour cette sélection.")
            return
        d1 = self.d_from.get().replace("/", "-")
        d2 = self.d_to.get().replace("/", "-")
        name = f"{ds['title'].split(' (')[0].replace(' ', '_')}_{d1}_au_{d2}.pdf"
        path = filedialog.asksaveasfilename(
            title="Enregistrer le rapport PDF", defaultextension=".pdf", initialfile=name,
            filetypes=[("Document PDF", "*.pdf")])
        if not path:
            return
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            reports.export_pdf(ds, path, self.user)
        except Exception as exc:
            self.config(cursor="")
            messagebox.showerror("Export PDF", f"Impossible de créer le PDF : {exc}")
            return
        self.config(cursor="")
        services.log_action(self.user, "REPORT_EXPORT", f"{ds['kind']} {name}")
        self.info.config(text=f"✔ Exporté : {os.path.basename(path)}")
        try:
            os.startfile(path)             # type: ignore[attr-defined]
        except Exception:
            pass
