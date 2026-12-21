import tkinter as tk
from tkinter import messagebox, ttk

from .. import clientsvc, services
from . import theme


class MessagesPage(ttk.Frame):
    """Messagerie client ↔ direction, comme une discussion WhatsApp (conservée 15 jours)."""

    def __init__(self, parent, app, user):
        super().__init__(parent, padding=(26, 20))
        self.user = user
        self.current = None
        self._sig = None
        theme.page_header(self, "Messagerie",
                          "Discussions avec les clients — supprimées automatiquement après 14 jours")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="y", padx=(0, 12))
        self.search = ttk.Entry(left, width=34)
        self.search.pack(fill="x", pady=(0, 6))
        self.search.bind("<KeyRelease>", lambda e: self.refresh(force=True))
        self.tree = ttk.Treeview(left, columns=("name", "last", "n"), show="headings",
                                 selectmode="browse", height=16)
        for c, h, w, a in (("name", "Client", 170, "w"), ("last", "Dernier message", 120, "w"),
                           ("n", "", 36, "center")):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor=a)
        self.tree.tag_configure("unread", foreground=theme.RED)
        self.tree.pack(fill="y", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._select())

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        self.title_lbl = tk.Label(right, text="Sélectionnez un client", bg=theme.DARK, fg="white",
                                  font=("Segoe UI Semibold", 12), anchor="w", padx=14, pady=10)
        self.title_lbl.pack(fill="x")
        wrap = tk.Frame(right, bg="#ECE5DD")
        wrap.pack(fill="both", expand=True)
        self.txt = tk.Text(wrap, bg="#ECE5DD", bd=0, wrap="word", state="disabled", padx=8, pady=8,
                           font=("Segoe UI", 11), cursor="arrow")
        sb = ttk.Scrollbar(wrap, command=self.txt.yview)
        self.txt.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt.pack(fill="both", expand=True)
        self.txt.tag_configure("client", background="#FFFFFF", lmargin1=8, lmargin2=8, rmargin=160,
                               spacing1=8, spacing3=0)
        self.txt.tag_configure("staff", background="#DCF8C6", justify="right", lmargin1=160,
                               lmargin2=160, rmargin=8, spacing1=8, spacing3=0)
        self.txt.tag_configure("meta_c", foreground="#888888", font=("Segoe UI", 8), lmargin1=8,
                               rmargin=160, spacing3=2)
        self.txt.tag_configure("meta_s", foreground="#888888", font=("Segoe UI", 8), justify="right",
                               lmargin1=160, rmargin=8, spacing3=2)
        send = tk.Frame(right, bg=theme.BG)
        send.pack(fill="x", pady=(8, 0))
        self.entry = ttk.Entry(send)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.send())
        ttk.Button(send, text="Envoyer ➤", style="Green.TButton", command=self.send).pack(side="right")
        self.refresh(force=True)

    def refresh(self, force=False):
        convs = clientsvc.conversations()
        q = self.search.get().strip().lower()
        if q:
            convs = [c for c in convs if q in c["name"].lower() or q in c["phone"]]
        sig = (tuple((c["id"], c["last_at"], c["unread"]) for c in convs), self.current)
        if sig != self._sig or force:
            self._sig = sig
            self.tree.delete(*self.tree.get_children())
            for c in convs:
                body = (c["last_body"] or "")
                self.tree.insert("", "end", iid=c["id"], tags=("unread",) if c["unread"] else (),
                                 values=(c["name"], body[:24] + ("…" if len(body) > 24 else ""),
                                         c["unread"] or ""))
            if self.current and self.tree.exists(self.current):
                self.tree.selection_set(self.current)
            self._render()

    def _select(self):
        sel = self.tree.selection()
        if sel and sel[0] != self.current:
            self.current = sel[0]
            self._render()

    def _render(self):
        if not self.current:
            return
        k = next((c for c in clientsvc.conversations() if c["id"] == self.current), None)
        if not k:
            return
        self.title_lbl.config(text=f"  {k['name']}  •  {k['phone']}")
        msgs = clientsvc.messages_of(self.current, mark_seen=bool(self.winfo_ismapped()))
        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")
        for m in msgs:
            who = "staff" if m["sender"] == "staff" else "client"
            self.txt.insert("end", " " + m["body"] + " \n", who)
            meta = services.fmt_local(m["created_at"], False)
            if who == "staff":
                meta = f"{m['staff_label'] or m['staff_name'] or 'Direction'} • {meta} ✓"
            self.txt.insert("end", meta + "\n", "meta_s" if who == "staff" else "meta_c")
        self.txt.config(state="disabled")
        self.txt.see("end")

    def send(self):
        if not self.current:
            messagebox.showinfo("Messagerie", "Sélectionnez d'abord un client.")
            return
        body = self.entry.get().strip()
        if not body:
            return
        try:
            clientsvc.send_message(self.user, self.current, body)
        except services.ServiceError as e:
            messagebox.showwarning("Messagerie", str(e))
            return
        self.entry.delete(0, "end")
        self._render()
        self.refresh(force=True)
