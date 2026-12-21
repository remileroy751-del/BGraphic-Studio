"""Commandes reçues des clients (application mobile clients) et messagerie."""
import os
import tempfile

from . import cloud, db, services

_ERRORS = {
    "OFFLINE": "Connexion en ligne indisponible : vérifiez Internet et la synchronisation (☁).",
    "FORBIDDEN": "Action non autorisée pour votre poste.",
    "ALREADY_REGISTERED": "Cette commande a déjà été facturée.",
    "CLIENT_ORDER_NOT_FOUND": "Commande introuvable (peut-être supprimée après 15 jours).",
    "CLIENT_NAME": "Nom du client invalide.",
    "PHONE_INVALID": "Numéro du client invalide.",
    "DAY_CLOSED": "La journée est clôturée : saisie bloquée jusqu'à demain.",
    "NO_LINES": "Saisissez les dimensions d'au moins une image.",
    "QTY_INVALID": "Quantité invalide.",
    "DIMENSIONS": "Saisissez la largeur et la hauteur (en mètres) de chaque image.",
    "MSG_EMPTY": "Le message est vide.",
    "MSG_TOO_LONG": "Message trop long (2000 caractères maximum).",
    "SESSION_CLOSED": "Votre session en ligne a été fermée.",
    "CLIENT_NOT_FOUND": "Client introuvable.",
}


def _err(e: cloud.CloudError) -> services.ServiceError:
    msg = str(e)
    code, _, arg = msg.partition("|")
    code = code.strip()
    if code == "MATERIAL_UNKNOWN":
        return services.ServiceError(f"Support inconnu : {arg}.")
    if code == "PRICE_UNDEFINED":
        return services.ServiceError(f"Le prix de « {arg} » n'est pas défini (Options avancées).")
    if code == "STOCK_EMPTY":
        return services.ServiceError(f"« {arg} » : stock épuisé. Faites d'abord une entrée en stock.")
    if code == "STOCK_LOW":
        return services.ServiceError(f"Stock insuffisant pour « {arg} ».")
    return services.ServiceError(_ERRORS.get(code, msg or "Erreur en ligne."))


def _call(fn: str, payload: dict):
    try:
        return cloud.call(fn, payload)
    except cloud.CloudError as e:      # inclut CloudOffline
        raise _err(e)


# ----------------------------------------------------------- commandes reçues
def received_orders() -> list:
    """Commandes clients, avec le statut réel de la facture liée (si elle existe)."""
    rows = db.fetchall(
        "SELECT co.*, (SELECT COUNT(*) FROM cl_files f WHERE f.client_order_id=co.id) AS nfiles, "
        "o.status AS order_status FROM cl_orders co "
        "LEFT JOIN orders o ON o.invoice_no = co.invoice_no ORDER BY co.created_at DESC")
    for r in rows:
        if r["status"] == "received":
            r["label"] = "Reçue — à facturer"
        elif r["order_status"] == "in_production":
            r["label"] = "En cours de production"
        elif r["order_status"] == "done":
            r["label"] = "Terminée"
        else:
            r["label"] = "Facturée"
    return rows


def pending_count() -> int:
    return db.fetchone("SELECT COUNT(*) AS n FROM cl_orders WHERE status='received'")["n"]


def files_of(client_order_id: str) -> list:
    return db.fetchall("SELECT * FROM cl_files WHERE client_order_id=? ORDER BY file_name",
                       (client_order_id,))


def register_invoice(user: dict, client_order_id: str, lines: list) -> str:
    """Production / directeur : saisit les vraies dimensions -> facture créée en ligne,
    visible par le client. lines : [{material_name, note, qty, width, height}]."""
    if user["role"] not in ("production", "admin"):
        raise services.ServiceError("Seuls la production et le directeur peuvent facturer.")
    res = _call("app_client_order_register", {"p_id": client_order_id, "p_lines": lines})
    order = res["order"]
    co = res["client_order"]
    cloud.apply_orders([order])
    with db.tx() as c:
        c.execute("UPDATE cl_orders SET status='invoiced', invoice_no=?, invoiced_at=?, invoiced_by=? "
                  "WHERE id=?", (co.get("invoice_no"), cloud._ts(co.get("invoiced_at")),
                                 co.get("invoiced_by"), client_order_id))
    services.log_action(user, "CLIENT_ORDER_INVOICED", order["invoice_no"])
    return order["invoice_no"]


def download_file(f: dict, dest_dir: str) -> str:
    """Télécharge le fichier d'origine (format conservé) ; retourne le chemin local."""
    name = "".join(ch for ch in f["file_name"] if ch not in '\\/:*?"<>|') or "image"
    dest = os.path.join(dest_dir, name)
    base, ext = os.path.splitext(dest)
    i = 1
    while os.path.exists(dest):
        dest = f"{base}_{i}{ext}"
        i += 1
    try:
        cloud.download(f["path"], dest)
    except cloud.CloudError as e:
        raise services.ServiceError(str(e))
    return dest


def open_file(f: dict) -> None:
    tmp = tempfile.mkdtemp(prefix="bgraphic_")
    path = download_file(f, tmp)
    os.startfile(path)                     # type: ignore[attr-defined]


# ------------------------------------------------------------------ messagerie
def conversations() -> list:
    """Tous les clients inscrits, triés par dernier message ; avec nombre de non-lus."""
    return db.fetchall(
        "SELECT k.id, k.name, k.phone, "
        "(SELECT MAX(m.created_at) FROM cl_msgs m WHERE m.client_id=k.id) AS last_at, "
        "(SELECT m.body FROM cl_msgs m WHERE m.client_id=k.id ORDER BY m.id DESC LIMIT 1) AS last_body, "
        "(SELECT COUNT(*) FROM cl_msgs m WHERE m.client_id=k.id AND m.sender='client' AND m.seen=0) AS unread "
        "FROM cl_clients k ORDER BY (last_at IS NULL), last_at DESC, k.name")


def messages_of(client_id: str, mark_seen: bool = True) -> list:
    rows = db.fetchall("SELECT * FROM cl_msgs WHERE client_id=? ORDER BY id", (client_id,))
    if mark_seen:
        db.execute("UPDATE cl_msgs SET seen=1 WHERE client_id=? AND seen=0", (client_id,))
    return rows


def unread_messages() -> int:
    return db.fetchone("SELECT COUNT(*) AS n FROM cl_msgs WHERE sender='client' AND seen=0")["n"]


def send_message(user: dict, client_id: str, body: str) -> None:
    if user["role"] not in ("admin", "secretary", "production"):
        raise services.ServiceError("Messagerie non autorisée.")
    body = (body or "").strip()
    if not body:
        raise services.ServiceError("Saisissez un message.")
    m = _call("app_msg_send", {"p_client_id": client_id, "p_body": body})
    db.execute("INSERT OR IGNORE INTO cl_msgs(id,client_id,sender,staff_name,body,created_at,seen,"
               "staff_label) VALUES(?,?,?,?,?,?,1,?)",
               (m["id"], client_id, "staff", m.get("staff_name"), m["body"],
                cloud._ts(m["created_at"]), m.get("staff_label")))
