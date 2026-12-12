"""Génération de la facture en PNG (reproduction du modèle PDF, format A5)."""
import os

from PIL import Image, ImageDraw, ImageFont

from . import config, services

W, BASE_H = 1240, 1748          # A5 portrait ~212 dpi
MARGIN = 88
BLACK = (20, 20, 20)
GRAY_BG = (232, 232, 232)
GRAY_TXT = (110, 110, 110)
COLS = (0.186, 0.364, 0.224, 0.226)   # QUANTITE | DESIGNATION | PRIX UNITAIRE | PRIX TOTAL


def _font(size, bold=False):
    names = (["arialbd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf"] if bold
             else ["arial.ttf", "calibri.ttf", "DejaVuSans.ttf"])
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def _center(draw, text, font, x0, x1, y, fill=BLACK):
    w = draw.textlength(text, font=font)
    draw.text(((x0 + x1 - w) / 2, y), text, font=font, fill=fill)


def _right(draw, text, font, x1, y, fill=BLACK):
    draw.text((x1 - draw.textlength(text, font=font), y), text, font=font, fill=fill)


def render_invoice(order_id: int) -> str:
    o = services.get_order(order_id)
    f_txt, f_bold = _font(30), _font(30, True)
    f_small, f_head = _font(24), _font(25, True)
    f_total = _font(40, True)

    # --- calcul de la hauteur nécessaire (lignes de désignation multiples)
    x0, x1 = MARGIN, W - MARGIN
    tw = x1 - x0
    cx = [x0]
    for r in COLS:
        cx.append(cx[-1] + int(tw * r))
    cx[-1] = x1
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = []
    for ln in o["lines"]:
        wrapped = _wrap(probe, ln["designation"], f_txt, cx[2] - cx[1] - 28)
        rows.append((ln, wrapped, max(1, len(wrapped)) * 40 + 30))
    table_top = 445
    head_h = 62
    body_min_end = 1215
    body_end = max(body_min_end, table_top + head_h + sum(r[2] for r in rows) + 10)
    total_h = 84
    table_bottom = body_end + total_h
    H = max(BASE_H, table_bottom + 420)

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    # --- en-tête : logo + coordonnées
    logo = Image.open(config.resource_path("assets/logo.png")).convert("RGB")
    lw = 350
    logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
    img.paste(logo, (MARGIN - 10, 70))
    ly = 70 + logo.height + 14
    lcx = MARGIN - 10 + lw / 2
    for i, line in enumerate(config.COMPANY_LINES):
        font = _font(20, bold=i in (0, 1, 3))
        w = d.textlength(line, font=font)
        d.text((lcx - w / 2, ly + i * 30), line, font=font, fill=BLACK)

    # --- date, numéro
    date_txt = "Date : " + services.fmt_local(o["created_at"])
    _right(d, date_txt, _font(32), x1, 190)
    _right(d, "Facture N° " + o["invoice_no"], _font(34, True), x1, 290)

    # --- client
    d.text((MARGIN, 395), "Client :", font=_font(36), fill=BLACK)
    cl_x = MARGIN + d.textlength("Client : ", font=_font(36)) + 6
    d.text((cl_x, 395), o["client_name"], font=_font(36, True), fill=BLACK)
    d.line((MARGIN, 440, MARGIN + 140, 440), fill=BLACK, width=2)
    _right(d, "WhatsApp : " + o["client_phone"], f_small, x1, 405, GRAY_TXT)

    # --- tableau
    d.rectangle((x0, table_top, x1, table_top + head_h), fill=GRAY_BG)
    heads = ["QUANTITE", "DESIGNATION", "PRIX UNITAIRE", "PRIX TOTAL"]
    for i, h in enumerate(heads):
        _center(d, h, f_head, cx[i], cx[i + 1], table_top + 17)
    y = table_top + head_h
    for ln, wrapped, h in rows:
        _center(d, str(ln["qty"]), f_txt, cx[0], cx[1], y + 15)
        for k, t in enumerate(wrapped):
            d.text((cx[1] + 14, y + 15 + k * 40), t, font=f_txt, fill=BLACK)
        _right(d, services.money(ln["unit_price"]), f_txt, cx[3] - 16, y + 15)
        _right(d, services.money(ln["line_total"]), f_txt, x1 - 16, y + 15)
        y += h

    # --- ligne TOTAL
    d.line((x0, body_end, x1, body_end), fill=BLACK, width=4)
    _center(d, "TOTAL", f_total, cx[2], cx[3], body_end + 16)
    _right(d, services.money(o["total"]) + " " + config.CURRENCY, _font(29, True),
           x1 - 16, body_end + 28)

    # --- cadre et séparations (épais, comme le modèle)
    d.rectangle((x0, table_top, x1, table_bottom), outline=BLACK, width=5)
    for i in (1, 2, 3):
        d.line((cx[i], table_top, cx[i], table_bottom), fill=BLACK, width=4)
    d.line((x0, table_top + head_h, x1, table_top + head_h), fill=BLACK, width=4)

    # --- pied de facture
    fy = table_bottom + 34
    d.text((MARGIN, fy), "Arrêtons cette facture à la somme de :", font=f_txt, fill=BLACK)
    words = services.number_to_words(int(o["total"]))
    words = words[:1].upper() + words[1:] + " francs CFA"
    for k, t in enumerate(_wrap(d, words, f_bold, tw)):
        d.text((MARGIN, fy + 48 + k * 40), t, font=f_bold, fill=BLACK)
    ty = fy + 190
    d.text((MARGIN + 30, ty), "NOUS VOUS REMERCIONS DE NOUS AVOIR CHOISIS",
           font=_font(27), fill=BLACK)
    _right(d, "Signature", _font(30), x1, ty + 40)

    # --- traçabilité
    d.text((MARGIN, H - 80), f"Saisi par : {o['created_by_name']}  •  "
           f"{services.fmt_local(o['created_at'])}", font=_font(21), fill=GRAY_TXT)

    path = os.path.join(config.invoices_dir(), f"FACTURE_{o['invoice_no']}.png")
    img.save(path, "PNG", dpi=(212, 212))
    return path


def print_invoice(path: str) -> None:
    """Envoie l'image à l'imprimante par défaut de Windows."""
    try:
        os.startfile(path, "print")          # type: ignore[attr-defined]
    except (AttributeError, OSError):
        try:
            os.startfile(path)               # type: ignore[attr-defined]
        except (AttributeError, OSError) as exc:
            raise services.ServiceError(f"Impression impossible : {exc}")
