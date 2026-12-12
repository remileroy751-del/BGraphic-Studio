import tkinter as tk
from tkinter import messagebox, ttk

from .. import config, services
from . import theme


class CodesPanel(ttk.Frame):
    """Génération / copie / révocation des codes (3 max par poste)."""

    ROLES = (("secretary", "Secrétariat (codes commençant par S)"),
             ("production", "Production (codes commençant par P)"))

    def __init__(self, parent, admin, on_change=None):
        super().__init__(parent, padding=10)
        self.admin = admin
        self.on_change = on_change
        self.trees, self.names, self.counters, self.gen_btns, self.last = {}, {}, {}, {}, {}
        for col, (role, title) in enumerate(self.ROLES):
            box = ttk.LabelFrame(self, text=title, padding=10)
            box.grid(row=0, column=col, sticky="nsew", padx=6)
            self.columnconfigure(col, weight=1)
            self.counters[role] = ttk.Label(box, style="H2.TLabel")
            self.counters[role].pack(anchor="w", pady=(0, 6))

            tree = ttk.Treeview(box, columns=("name", "code"), show="headings",
                                height=5, selectmode="browse")
            tree.heading("name", text="Prénom")
            tree.heading("code", text="Code d'accès")
            tree.column("name", width=150)
            tree.column("code", width=120, anchor="center")
            tree.pack(fill="x")
            self.trees[role] = tree

            row = ttk.Frame(box)
            row.pack(fill="x", pady=(8, 0))
            ttk.Button(row, text="Copier le code",
                       command=lambda r=role: self.copy_selected(r)).pack(side="left")
            ttk.Button(row, text="Révoquer / supprimer",
                       command=lambda r=role: self.revoke(r)).pack(side="left", padx=6)

            ttk.Separator(box).pack(fill="x", pady=10)
            ttk.Label(box, text="Prénom de la personne qui utilisera le code :").pack(anchor="w")
            var = tk.StringVar()
            self.names[role] = var
            e = ttk.Entry(box, textvariable=var)
            e.pack(fill="x", pady=4)
            e.bind("<Return>", lambda ev, r=role: self.generate(r))
            self.gen_btns[role] = ttk.Button(box, text="Générer le code",
                                             style="Accent.TButton",
                                             command=lambda r=role: self.generate(r))
            self.gen_btns[role].pack(fill="x", pady=(2, 8))

            res = ttk.Frame(box, style="Card.TFrame", padding=8)
            res.pack(fill="x")
            self.last[role] = tk.StringVar(value="—")
            ttk.Label(res, textvariable=self.last[role], style="Card.TLabel",
                      font=("Consolas", 22, "bold"), foreground=theme.RED).pack(side="left")
            ttk.Button(res, text="Copier", style="Blue.TButton",
                       command=lambda r=role: self.copy_last(r)).pack(side="right")
        self.refresh()

    def refresh(self):
        for role, _ in self.ROLES:
            tree = self.trees[role]
            tree.delete(*tree.get_children())
            codes = services.list_codes(role)
            for c in codes:
                tree.insert("", "end", iid=str(c["id"]), values=(c["name"], c["code"]))
            n = len(codes)
            self.counters[role].config(text=f"{n} / {config.MAX_CODES_PER_ROLE} codes actifs")
            self.gen_btns[role].state(["disabled"] if n >= config.MAX_CODES_PER_ROLE
                                      else ["!disabled"])

    def generate(self, role):
        try:
            res = services.create_code(self.admin, role, self.names[role].get())
        except services.ServiceError as e:
            messagebox.showwarning("Code d'accès", str(e))
            return
        self.names[role].set("")
        self.last[role].set(res["code"])
        self.refresh()
        theme.copy_text(self, res["code"])
        if self.on_change:
            self.on_change()

    def copy_last(self, role):
        code = self.last[role].get()
        if code != "—":
            theme.copy_text(self, code)

    def copy_selected(self, role):
        sel = self.trees[role].selection()
        if not sel:
            messagebox.showinfo("Copier", "Sélectionnez d'abord un code dans la liste.")
            return
        theme.copy_text(self, self.trees[role].item(sel[0], "values")[1])

    def revoke(self, role):
        sel = self.trees[role].selection()
        if not sel:
            messagebox.showinfo("Révoquer", "Sélectionnez d'abord un code dans la liste.")
            return
        name, code = self.trees[role].item(sel[0], "values")
        if messagebox.askyesno("Révoquer le code",
                               f"Révoquer le code {code} de {name} ?\n"
                               "Sa session sera fermée immédiatement."):
            services.revoke_code(self.admin, int(sel[0]))
            self.refresh()
            if self.on_change:
                self.on_change()
