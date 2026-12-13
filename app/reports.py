"""Rapports PDF : jeux de données filtrés + génération du PDF (Pillow, sans dépendance en plus)."""
from datetime import datetime

from PIL import Image, ImageDraw

from . import config, invoice, services
from .invoice import _font

PW, PH = 2339, 1654            # A4 paysage à 200 dpi
M = 90
BLACK = (20, 20, 20)
GRAY = (110, 110, 110)
ZEBRA = (244, 246, 250)
RED = (217, 41, 28)
STATUS_FR = {"new": "Nouvelle", "in_production": "En production", "done": "Terminée"}
STATUS_KEYS = {"Tous": None, "Nouvelle": "new", "En production": "in_production",
               "Terminée": "done"}

KINDS = [("invoices", "Liste des factures (tableau)"),
         ("invoices_full", "Factures complètes (une par page)"),
         ("expenses", "Dépenses"),
         ("summary", "Synthèse par jour (CA, dépenses, solde)")]


def kinds_for(user) -> list:
    """Le directeur a tous les rapports ; les autres : factures et dépenses."""
    return KINDS if user["role"] == "admin" else [k for k in KINDS if k[0] != "summary"]


def kind_label(kind: str) -> str:
    return dict(KINDS)[kind]


# ================================================================ données
def dataset(user, kind, day_from, day_to, status=None, employee=None, client=None) -> dict:
    """Retourne {title, info, columns[(entête, poids, align)], rows, totals, order_ids}."""
    services.validate_period(user, day_from, day_to)
    info = [f"Période : du {services.fmt_fr_day(day_from)} au {services.fmt_fr_day(day_to)}"]
    if kind in ("invoices", "invoices_full"):
        orders = services.query_orders(day_from, day_to, status, employee, client)
        if status:
            info.append(f"Statut : {STATUS_FR[status]}")
        if employee:
            info.append(f"Saisi par : {employee}")
        if client and client.strip():
            info.append(f"Client contient : {client.strip()}")
        total = sum(o["total"] for o in orders)
        info.append(f"Nombre de factures : {len(orders)}   •   Montant total : "
                    f"{services.money(total)} {config.CURRENCY}")
        return {
            "kind": kind, "title": kind_label(kind), "info": info,
            "columns": [("N° facture", 11, "l"), ("Date et heure", 16, "l"),
                        ("Client", 20, "l"), ("WhatsApp", 14, "l"), ("Statut", 12, "l"),
                        ("Saisi par", 12, "l"), ("Total (FCFA)", 14, "r")],
            "rows": [(o["invoice_no"], services.fmt_local(o["created_at"], False),
                      o["client_name"], o["client_phone"], STATUS_FR[o["status"]],
                      o["created_by_name"], services.money(o["total"])) for o in orders],
            "totals": ("TOTAL", {6: services.money(total)}),
            "order_ids": [o["id"] for o in orders]}
    if kind == "expenses":
        exps = services.list_expenses(day_from, day_to, employee)
        if employee:
            info.append(f"Saisi par : {employee}")
        total = sum(e["amount"] for e in exps)
        info.append(f"Nombre de dépenses : {len(exps)}   •   Montant total : "
                    f"{services.money(total)} {config.CURRENCY}")
        return {
            "kind": kind, "title": "Rapport des dépenses", "info": info,
            "columns": [("Date", 12, "l"), ("Désignation", 40, "l"),
                        ("Saisi par", 16, "l"), ("Enregistré le", 18, "l"),
                        ("Montant (FCFA)", 14, "r")],
            "rows": [(services.fmt_fr_day(e["day"]), e["designation"], e["created_by_name"],
                      services.fmt_local(e["created_at"], False), services.money(e["amount"]))
                     for e in exps],
            "totals": ("TOTAL", {4: services.money(total)}), "order_ids": []}
    if kind == "summary":
        if user["role"] != "admin":
            raise services.ServiceError("Ce rapport est réservé au directeur.")
        days = services.daily_summary(day_from, day_to)
        rev = sum(d["revenue"] for d in days)
        exp = sum(d["expenses"] for d in days)
        info.append(f"Chiffre d'affaires : {services.money(rev)}   •   Dépenses : "
                    f"{services.money(exp)}   •   Solde : {services.money(rev - exp)} "
                    f"{config.CURRENCY}")
        return {
            "kind": kind, "title": "Synthèse par jour", "info": info,
            "columns": [("Jour", 14, "l"), ("Commandes", 12, "r"), ("Clients", 12, "r"),
                        ("Chiffre d'affaires", 20, "r"), ("Dépenses", 20, "r"),
                        ("Solde", 20, "r")],
            "rows": [(services.fmt_fr_day(d["day"]), str(d["orders"]), str(d["clients"]),
                      services.money(d["revenue"]), services.money(d["expenses"]),
                      services.money(d["balance"])) for d in days],
            "totals": ("TOTAL", {1: str(sum(d["orders"] for d in days)),
                                 3: services.money(rev), 4: services.money(exp),
                                 5: services.money(rev - exp)}),
            "order_ids": []}
    raise services.ServiceError("Type de rapport inconnu.")


# ================================================================== rendu
def _fit(draw, text, font, max_w):
    text = str(text)
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _table_pages(ds: dict, user_name: str) -> list:
    f_title, f_head = _font(50, True), _font(25, True)
    f_cell, f_info, f_bold = _font(24), _font(28), _font(26, True)
    logo = Image.open(config.resource_path("assets/logo.png")).convert("RGB")
    logo = logo.resize((300, int(logo.height * 300 / logo.width)), Image.LANCZOS)
    x0, x1 = M, PW - M
    wsum = sum(c[1] for c in ds["columns"])
    xs = [x0]
    for c in ds["columns"]:
        xs.append(xs[-1] + (x1 - x0) * c[1] / wsum)
    row_h, head_h, pad = 48, 58, 14
    pages = []

    def new_page(first):
        img = Image.new("RGB", (PW, PH), "white")
        d = ImageDraw.Draw(img)
        img.paste(logo, (M, 46))
        w = d.textlength(ds["title"], font=f_title)
        d.text((x1 - w, 62), ds["title"], font=f_title, fill=BLACK)
        third = (x1 - x0) / 3
        for i, col in enumerate(((0, 174, 239), (230, 0, 126), (255, 212, 0))):
            d.rectangle((x0 + i * third, 170, x0 + (i + 1) * third, 178), fill=col)
        y = 204
        if first:
            for line in ds["info"]:
                d.text((M, y), line, font=f_info, fill=BLACK)
                y += 42
            y += 12
        d.rectangle((x0, y, x1, y + head_h), fill=BLACK)
        for i, (h, _, al) in enumerate(ds["columns"]):
            t = _fit(d, h, f_head, xs[i + 1] - xs[i] - 2 * pad)
            tx = xs[i] + pad if al == "l" else xs[i + 1] - pad - d.textlength(t, font=f_head)
            d.text((tx, y + 15), t, font=f_head, fill="white")
        pages.append((img, d))
        return d, y + head_h

    d, y = new_page(True)
    limit = PH - 120
    for n, row in enumerate(ds["rows"]):
        if y + row_h > limit:
            d, y = new_page(False)
        if n % 2:
            d.rectangle((x0, y, x1, y + row_h), fill=ZEBRA)
        for i, cell in enumerate(row):
            al = ds["columns"][i][2]
            t = _fit(d, cell, f_cell, xs[i + 1] - xs[i] - 2 * pad)
            tx = xs[i] + pad if al == "l" else xs[i + 1] - pad - d.textlength(t, font=f_cell)
            d.text((tx, y + 11), t, font=f_cell, fill=BLACK)
        y += row_h
    if not ds["rows"]:
        d.text((x0 + pad, y + 20), "Aucune donnée pour cette sélection.", font=f_info, fill=GRAY)
        y += 70
    # ligne de total
    if y + row_h + 10 > limit:
        d, y = new_page(False)
    label, vals = ds["totals"]
    d.rectangle((x0, y + 6, x1, y + row_h + 8), outline=RED, width=3)
    d.text((xs[0] + pad, y + 16), label, font=f_bold, fill=RED)
    for i, text in vals.items():
        d.text((xs[i + 1] - pad - d.textlength(text, font=f_bold), y + 16), text,
               font=f_bold, fill=RED)

    # pieds de page avec numérotation
    now = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    total_pages = len(pages)
    f_foot = _font(21)
    out = []
    for i, (img, dr) in enumerate(pages, 1):
        dr.line((x0, PH - 85, x1, PH - 85), fill=(210, 214, 222), width=2)
        dr.text((x0, PH - 70), "B-Graphic Studio  •  " + "  •  ".join(config.COMPANY_LINES[2:]),
                font=f_foot, fill=GRAY)
        mid = f"Généré le {now} par {user_name}"
        dr.text(((PW - dr.textlength(mid, font=f_foot)) / 2, PH - 70), mid, font=f_foot,
                fill=GRAY)
        pg = f"Page {i} / {total_pages}"
        dr.text((x1 - dr.textlength(pg, font=f_foot), PH - 70), pg, font=f_foot, fill=GRAY)
        out.append(img)
    return out


def export_pdf(ds: dict, path: str, user) -> None:
    """Écrit le PDF du rapport. « Factures complètes » : une facture par page."""
    if ds["kind"] == "invoices_full":
        if not ds["order_ids"]:
            raise services.ServiceError("Aucune facture sur cette période.")
        pages = [Image.open(invoice.render_invoice(oid)).convert("RGB")
                 for oid in ds["order_ids"]]
        res = 212.0
    else:
        pages = _table_pages(ds, user["name"])
        res = 200.0
    pages[0].save(path, "PDF", save_all=True, append_images=pages[1:], resolution=res,
                  quality=95)
