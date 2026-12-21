"""Logique métier de B-Graphic Studio (aucune dépendance à l'interface)."""
import hashlib
import hmac
import re
import secrets
import socket
import uuid
from datetime import datetime, timedelta, timezone

from . import cloud, config, db


class ServiceError(Exception):
    """Erreur affichable à l'utilisateur."""


# ----------------------------------------------------------------- temps
def today_day() -> str:
    return db.now_utc().strftime("%Y-%m-%d")


def yesterday_day() -> str:
    return (db.now_utc() - timedelta(days=1)).strftime("%Y-%m-%d")


def month_start_day() -> str:
    return db.now_utc().strftime("%Y-%m-01")


def to_local(ts_str: str) -> datetime:
    """Convertit un horodatage UTC stocké en heure locale du système."""
    dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return dt.astimezone()


def fmt_local(ts_str, with_seconds=True) -> str:
    if not ts_str:
        return ""
    fmt = "%d/%m/%Y %H:%M:%S" if with_seconds else "%d/%m/%Y %H:%M"
    return to_local(ts_str).strftime(fmt)


def parse_fr_date(text: str) -> str:
    """« jj/mm/aaaa » -> « aaaa-mm-jj »."""
    try:
        return datetime.strptime((text or "").strip().replace("-", "/").replace(".", "/"),
                                 "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        raise ServiceError("Date invalide : utilisez le format jj/mm/aaaa (ex : 13/12/2026).")


def fmt_fr_day(day: str) -> str:
    return datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y")


def day_offset(days: int) -> str:
    return (db.now_utc() + timedelta(days=days)).strftime("%Y-%m-%d")


def money(n) -> str:
    return f"{int(round(n or 0)):,}".replace(",", " ")


def log_action(user, action, detail=""):
    try:
        db.execute("INSERT INTO audit_log(ts,user_name,action,detail) VALUES(?,?,?,?)",
                   (db.ts(), (user or {}).get("name", "?"), action, detail))
    except Exception:
        pass


# ------------------------------------------------------- mots de passe
def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                               bytes.fromhex(salt), 200_000).hex()


def admin_needs_password(email: str) -> bool:
    row = db.fetchone("SELECT * FROM users WHERE role='admin' AND email=?",
                      ((email or "").strip().lower(),))
    if not row:
        raise ServiceError("Cette adresse e-mail n'est pas autorisée comme directeur.")
    return not row["pw_hash"]


def set_admin_password(email: str, password: str) -> None:
    if len(password or "") < 8:
        raise ServiceError("Le mot de passe doit contenir au moins 8 caractères.")
    email = email.strip().lower()
    if not admin_needs_password(email):
        raise ServiceError("Un mot de passe existe déjà pour ce compte.")
    salt = secrets.token_hex(16)
    db.execute("UPDATE users SET pw_salt=?, pw_hash=? WHERE email=? AND role='admin'",
               (salt, _hash(password, salt), email))


def login_admin(email: str, password: str) -> dict:
    """Le mot de passe est stocké EN LIGNE (Supabase) : s'il y a Internet, c'est lui qui fait
    foi. Hors connexion, le dernier mot de passe connu de cet ordinateur est utilisé."""
    email = (email or "").strip().lower()
    row = db.fetchone("SELECT * FROM users WHERE role='admin' AND email=?", (email,))
    if not row:
        raise ServiceError("Cette adresse e-mail n'est pas autorisée comme directeur.")
    try:
        remote = cloud.admin_login(email, password or "")
    except cloud.CloudRejected as e:
        if e.code == "NOT_ADMIN":
            raise ServiceError("Cette adresse e-mail n'est pas autorisée comme directeur.")
        raise ServiceError("E-mail ou mot de passe incorrect.")
    if remote:
        salt = secrets.token_hex(16)
        db.execute("UPDATE users SET pw_salt=?, pw_hash=? WHERE id=?",
                   (salt, _hash(password, salt), row["id"]))
        if remote.get("setup_done"):           # configuration déjà faite en ligne : on l'adopte
            set_setting("setup_done", "1")
            set_setting("stock_configured", "1")
        return db.fetchone("SELECT * FROM users WHERE id=?", (row["id"],))
    if not row["pw_hash"] or not hmac.compare_digest(_hash(password or "", row["pw_salt"]), row["pw_hash"]):
        raise ServiceError("E-mail ou mot de passe incorrect.")
    return row


def _adopt_remote_user(u: dict) -> dict:
    """Crée / met à jour l'utilisateur local à partir de la réponse du serveur en ligne."""
    now = db.ts()
    row = db.fetchone("SELECT * FROM users WHERE uid=?", (u["id"],))
    if not row:
        row = db.fetchone("SELECT * FROM users WHERE code=? AND role!='admin'", (u["code"],))
    if not row:
        db.execute("INSERT INTO users(role,name,code,created_at,uid,updated_at) "
                   "VALUES(?,?,?,?,?,?)", (u["role"], u["name"], u["code"], now, u["id"], now))
    else:
        db.execute("UPDATE users SET name=?, code=?, uid=?, revoked=0, access_allowed=1 "
                   "WHERE id=?", (u["name"], u["code"], u["id"], row["id"]))
    return db.fetchone("SELECT * FROM users WHERE uid=?", (u["id"],))


def login_staff(code: str) -> dict:
    code = (code or "").strip().upper()
    if not re.fullmatch(r"[SP][A-Z0-9]{4}", code):
        raise ServiceError("Code invalide : 5 caractères commençant par S ou P.")
    remote = None
    try:
        remote = cloud.staff_login(code)     # None si hors ligne / non configuré
    except cloud.CloudRejected as e:
        if e.code == "ACCESS_LOCKED":
            raise ServiceError("Votre accès a été interdit par le directeur.")
        # « code inconnu » n'est fiable que si les codes ont déjà été envoyés en ligne
        if get_setting("cloud_users_synced") == "1":
            raise ServiceError("Code invalide ou révoqué.")
    if remote:
        return _adopt_remote_user(remote["user"])
    row = db.fetchone("SELECT * FROM users WHERE code=? AND revoked=0", (code,))
    if not row:
        raise ServiceError("Code invalide ou révoqué.")
    if not row["access_allowed"]:
        raise ServiceError("Votre accès a été interdit par le directeur.")
    return row


def change_admin_password(user, old, new):
    """Le mot de passe est enregistré en ligne : une connexion Internet est nécessaire."""
    row = db.fetchone("SELECT * FROM users WHERE id=?", (user["id"],))
    if not row["pw_hash"] or not hmac.compare_digest(_hash(old or "", row["pw_salt"]), row["pw_hash"]):
        raise ServiceError("Ancien mot de passe incorrect.")
    if len(new or "") < 8:
        raise ServiceError("Le nouveau mot de passe doit contenir au moins 8 caractères.")
    try:
        cloud.call("app_admin_set_password", {"p_old": old, "p_new": new})
    except cloud.CloudOffline:
        raise ServiceError("Connexion Internet requise : le mot de passe est enregistré en ligne.")
    except cloud.CloudError as e:
        code = str(e).split("|")[0].strip()
        if code == "OFFLINE":
            raise ServiceError("Connexion Internet requise : le mot de passe est enregistré en ligne.")
        if code == "INVALID_CREDENTIALS":
            raise ServiceError("Ancien mot de passe incorrect.")
        if code == "PASSWORD_WEAK":
            raise ServiceError("Le nouveau mot de passe doit contenir au moins 8 caractères.")
        raise ServiceError(f"Changement impossible : {e}")
    salt = secrets.token_hex(16)
    db.execute("UPDATE users SET pw_salt=?, pw_hash=? WHERE id=?", (salt, _hash(new, salt), user["id"]))
    cloud.sync.update_secret(new)


# -------------------------------------------------------------- sessions
def start_session(user) -> int:
    now = db.ts()
    return db.execute(
        "INSERT INTO sessions(user_id,machine,login_at,last_seen) VALUES(?,?,?,?)",
        (user["id"], socket.gethostname(), now, now))


def heartbeat(session_id: int) -> bool:
    """False => la session doit être fermée (révoquée / accès interdit)."""
    row = db.fetchone(
        "SELECT s.force_logout, s.logout_at, u.access_allowed, u.revoked, u.role "
        "FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.id=?", (session_id,))
    if not row or row["force_logout"] or row["logout_at"] or row["revoked"]:
        return False
    if row["role"] != "admin" and not row["access_allowed"]:
        return False
    db.execute("UPDATE sessions SET last_seen=? WHERE id=?", (db.ts(), session_id))
    return True


def end_session(session_id: int) -> None:
    db.execute("UPDATE sessions SET logout_at=? WHERE id=? AND logout_at IS NULL",
               (db.ts(), session_id))


def force_logout_user(admin, user_id: int) -> None:
    now = db.ts()
    with db.tx() as c:
        c.execute("UPDATE users SET access_allowed=0, updated_at=? WHERE id=? AND role!='admin'",
                  (now, user_id))
        c.execute("UPDATE sessions SET force_logout=1, logout_at=? "
                  "WHERE user_id=? AND logout_at IS NULL", (now, user_id))
    log_action(admin, "FORCE_LOGOUT", f"user_id={user_id}")


def allow_user(admin, user_id: int) -> None:
    db.execute("UPDATE users SET access_allowed=1, updated_at=? WHERE id=?", (db.ts(), user_id))
    log_action(admin, "ALLOW_ACCESS", f"user_id={user_id}")


def users_overview() -> list:
    rows = db.fetchall(
        "SELECT u.id,u.name,u.role,u.code,u.access_allowed,"
        " (SELECT MAX(last_seen) FROM sessions s WHERE s.user_id=u.id AND s.logout_at IS NULL) AS last_seen,"
        " (SELECT machine FROM sessions s WHERE s.user_id=u.id AND s.logout_at IS NULL"
        "   ORDER BY last_seen DESC LIMIT 1) AS machine,"
        " (SELECT MAX(login_at) FROM sessions s WHERE s.user_id=u.id AND s.logout_at IS NULL) AS login_at"
        " FROM users u WHERE u.revoked=0 ORDER BY u.role, u.name")
    limit = db.ts(db.now_utc() - timedelta(seconds=config.ONLINE_TIMEOUT))
    for r in rows:
        r["online"] = bool(r["last_seen"] and r["last_seen"] >= limit)
    remote = {x["id"]: x for x in db.fetchall(
        "SELECT id, remote_seen, remote_device FROM users WHERE remote_seen IS NOT NULL")}
    for r in rows:
        x = remote.get(r["id"])
        if x and x["remote_seen"] >= limit and not r["online"]:
            r["online"], r["machine"], r["login_at"] = True, x["remote_device"], x["remote_seen"]
    return rows


# ------------------------------------------------------ configuration
def get_setting(key, default=None):
    row = db.fetchone("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row else default


def set_setting(key, value):
    db.execute("INSERT INTO settings(key,value) VALUES(?,?) "
               "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def setup_done() -> bool:
    return get_setting("setup_done") == "1"


def stock_configured() -> bool:
    return get_setting("stock_configured") == "1"


def list_materials() -> list:
    return db.fetchall("SELECT * FROM materials ORDER BY kind DESC, id")


def _move(c, material: str, delta: float, kind: str, note: str, user_name: str) -> None:
    """Mouvement de stock à synchroniser (identifiant unique : jamais appliqué deux fois en ligne)."""
    c.execute("INSERT INTO stock_moves(uid,material,delta,kind,note,user_name,created_at,sent) "
              "VALUES(?,?,?,?,?,?,?,0)",
              (str(uuid.uuid4()), material, delta, kind, note, user_name, db.ts()))


def save_initial_stock(admin, rows: list) -> None:
    """rows : [{id, stock, price, roll_width}].
    Un stock non saisi vaut 0 : le support ne pourra pas être facturé tant qu'une
    entrée en stock n'a pas été faite (Options avancées)."""
    mats = {m["id"]: m for m in list_materials()}
    with db.tx() as c:
        for r in rows:
            m = mats[r["id"]]
            stock, price = r.get("stock") or 0, r.get("price") or 0
            if stock < 0 or price < 0:
                raise ServiceError(f"Valeur négative pour « {m['name']} ».")
            if stock > 0 and price <= 0:
                raise ServiceError(f"Indiquez le prix de facturation de « {m['name']} » "
                                   "(ou laissez le stock vide).")
            width = r.get("roll_width") or 0
            if m["kind"] == "roll" and width <= 0:
                width = 1.6
            c.execute("UPDATE materials SET stock=?, price=?, roll_width=?, configured=1, updated_at=? "
                      "WHERE id=?", (stock, price, width if m["kind"] == "roll" else 1, db.ts(), r["id"]))
            delta = stock - (m["stock"] or 0)       # seule la différence est enregistrée
            if delta > 1e-9:
                c.execute("INSERT INTO stock_movements(material_id,qty,kind,note,user_name,"
                          "created_at) VALUES(?,?,?,?,?,?)",
                          (r["id"], delta, "initial", "Stock initial", admin["name"], db.ts()))
                _move(c, m["name"], delta, "initial", "Stock initial", admin["name"])
            elif delta < -1e-9:
                _move(c, m["name"], delta, "adjust", "Correction à la configuration", admin["name"])
    set_setting("stock_configured", "1")
    log_action(admin, "STOCK_INIT")


def add_material(admin, name: str, kind: str, unit_label: str, price: float,
                 roll_width: float = 1.6, initial: float = 0) -> int:
    """Nouveau support (directeur) : prix unitaire (au m² ou à l'unité) et quantité initiale."""
    if admin["role"] != "admin":
        raise ServiceError("Seul le directeur peut ajouter un support.")
    name = (name or "").strip()
    if len(name) < 2:
        raise ServiceError("Saisissez le nom du support.")
    if kind not in ("roll", "sheet"):
        raise ServiceError("Type de support invalide.")
    if price <= 0:
        raise ServiceError("Le prix unitaire doit être supérieur à 0.")
    if kind == "roll" and roll_width <= 0:
        raise ServiceError("Largeur de rouleau invalide.")
    if initial < 0:
        raise ServiceError("La quantité initiale ne peut pas être négative.")
    if db.fetchone("SELECT 1 AS x FROM materials WHERE lower(name)=lower(?)", (name,)):
        raise ServiceError("Ce support existe déjà.")
    unit = (unit_label or "").strip() or ("m" if kind == "roll" else "unité")
    with db.tx() as c:
        cur = c.execute("INSERT INTO materials(name,kind,stock,price,roll_width,configured,unit_label,"
                        "updated_at) VALUES(?,?,?,?,?,1,?,?)",
                        (name, kind, initial, price, roll_width if kind == "roll" else 1, unit, db.ts()))
        mid = cur.lastrowid
        if initial > 0:
            c.execute("INSERT INTO stock_movements(material_id,qty,kind,note,user_name,created_at) "
                      "VALUES(?,?,?,?,?,?)", (mid, initial, "initial", "Stock initial", admin["name"], db.ts()))
            _move(c, name, initial, "initial", "Stock initial", admin["name"])
    log_action(admin, "MATERIAL_ADDED", name)
    return mid


def update_price(admin, material_id: int, price: float, roll_width=None) -> None:
    if admin["role"] != "admin":
        raise ServiceError("Seul le directeur peut modifier les prix.")
    if price <= 0:
        raise ServiceError("Le prix unitaire doit être supérieur à 0.")
    with db.tx() as c:
        c.execute("UPDATE materials SET price=?, configured=1, updated_at=? WHERE id=?",
                  (price, db.ts(), material_id))
        if roll_width:
            if roll_width <= 0:
                raise ServiceError("Largeur de rouleau invalide.")
            c.execute("UPDATE materials SET roll_width=? WHERE id=? AND kind='roll'",
                      (roll_width, material_id))
    log_action(admin, "PRICE_UPDATE", f"id={material_id} price={price}")


def add_stock(admin, material_id: int, qty: float, note: str = "") -> None:
    """Entrée en stock (mètres de rouleau ou nombre d'unités)."""
    if admin["role"] != "admin":
        raise ServiceError("Seul le directeur peut faire une entrée en stock.")
    if qty <= 0:
        raise ServiceError("La quantité doit être supérieure à 0.")
    with db.tx() as c:
        m = c.execute("SELECT name FROM materials WHERE id=?", (material_id,)).fetchone()
        c.execute("UPDATE materials SET stock = stock + ?, configured=1 WHERE id=?",
                  (qty, material_id))
        c.execute("INSERT INTO stock_movements(material_id,qty,kind,note,user_name,"
                  "created_at) VALUES(?,?,?,?,?,?)",
                  (material_id, qty, "entry", (note or "").strip(), admin["name"], db.ts()))
        _move(c, m["name"], qty, "entry", (note or "").strip(), admin["name"])
    log_action(admin, "STOCK_ENTRY", f"id={material_id} qty={qty}")


def list_movements(material_id: int, limit: int = 8) -> list:
    return db.fetchall("SELECT * FROM stock_movements WHERE material_id=? "
                       "ORDER BY id DESC LIMIT ?", (material_id, limit))


def consumption(material: dict, qty, width, height) -> float:
    """Stock consommé : mètres de rouleau (surface ÷ largeur du rouleau) ou sheets."""
    if material["kind"] == "roll":
        return (width or 0) * (height or 0) * qty / (material["roll_width"] or 1)
    return qty


def materials_available() -> list:
    """Matières avec le stock réellement disponible (stock − commandes non terminées)."""
    mats = list_materials()
    rows = db.fetchall(
        "SELECT l.material_id AS mid, SUM(CASE WHEN m.kind='roll' "
        "THEN l.width*l.height*l.qty/NULLIF(m.roll_width,0) ELSE l.qty END) AS r "
        "FROM order_lines l JOIN orders o ON o.id=l.order_id "
        "JOIN materials m ON m.id=l.material_id WHERE o.status!='done' "
        "GROUP BY l.material_id")
    reserved = {r["mid"]: r["r"] or 0 for r in rows}
    for m in mats:
        m["available"] = m["stock"] - reserved.get(m["id"], 0)
    return mats


def finish_setup(admin) -> None:
    if not stock_configured():
        raise ServiceError("Le stock initial n'est pas encore configuré.")
    if count_codes("secretary") < 1 or count_codes("production") < 1:
        raise ServiceError("Créez au moins un code Secrétariat et un code Production.")
    set_setting("setup_done", "1")
    log_action(admin, "SETUP_DONE")


# --------------------------------------------------------- codes d'accès
_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_DIGITS = "23456789"
_PREFIX = {"secretary": "S", "production": "P"}


def count_codes(role: str) -> int:
    return db.fetchone("SELECT COUNT(*) AS n FROM users WHERE role=? AND revoked=0",
                       (role,))["n"]


def list_codes(role: str) -> list:
    return db.fetchall("SELECT id,name,code,created_at FROM users "
                       "WHERE role=? AND revoked=0 ORDER BY id", (role,))


def create_code(admin, role: str, first_name: str) -> dict:
    if admin["role"] != "admin":
        raise ServiceError("Seul le directeur peut créer des codes d'accès.")
    first_name = (first_name or "").strip()
    if role not in _PREFIX:
        raise ServiceError("Poste inconnu.")
    if len(first_name) < 2:
        raise ServiceError("Saisissez le prénom de la personne.")
    with db.tx() as c:
        n = c.execute("SELECT COUNT(*) FROM users WHERE role=? AND revoked=0",
                      (role,)).fetchone()[0]
        if n >= config.MAX_CODES_PER_ROLE:
            raise ServiceError(
                f"Limite de {config.MAX_CODES_PER_ROLE} codes atteinte pour ce poste. "
                "Révoquez un code existant pour en générer un nouveau.")
        while True:
            rest = [secrets.choice(_LETTERS + _DIGITS) for _ in range(4)]
            if not any(ch in _DIGITS for ch in rest):
                continue
            code = _PREFIX[role] + "".join(rest)
            if not c.execute("SELECT 1 FROM users WHERE code=?", (code,)).fetchone():
                break
        cur = c.execute("INSERT INTO users(role,name,code,created_at,uid,updated_at) "
                        "VALUES(?,?,?,?,?,?)",
                        (role, first_name, code, db.ts(), str(uuid.uuid4()), db.ts()))
        uid = cur.lastrowid
    log_action(admin, "CODE_CREATED", f"{role} {first_name}")
    return {"id": uid, "name": first_name, "code": code}


def revoke_code(admin, user_id: int) -> None:
    if admin["role"] != "admin":
        raise ServiceError("Seul le directeur peut révoquer un code.")
    now = db.ts()
    with db.tx() as c:
        c.execute("UPDATE users SET revoked=1, access_allowed=0, code=NULL, updated_at=? "
                  "WHERE id=? AND role!='admin'",
                  (now, user_id))
        c.execute("UPDATE sessions SET force_logout=1, logout_at=? "
                  "WHERE user_id=? AND logout_at IS NULL", (now, user_id))
    log_action(admin, "CODE_REVOKED", f"user_id={user_id}")


def reset_code(admin, user_id: int) -> str:
    """Génère un nouveau code pour l'utilisateur (l'ancien devient invalide)."""
    if admin["role"] != "admin":
        raise ServiceError("Seul le directeur peut initialiser un code.")
    now = db.ts()
    with db.tx() as c:
        u = c.execute("SELECT * FROM users WHERE id=? AND revoked=0 AND role!='admin'",
                      (user_id,)).fetchone()
        if not u:
            raise ServiceError("Utilisateur introuvable.")
        while True:
            rest = [secrets.choice(_LETTERS + _DIGITS) for _ in range(4)]
            if not any(ch in _DIGITS for ch in rest):
                continue
            code = _PREFIX[u["role"]] + "".join(rest)
            if not c.execute("SELECT 1 FROM users WHERE code=?", (code,)).fetchone():
                break
        c.execute("UPDATE users SET code=?, updated_at=? WHERE id=?", (code, now, user_id))
        c.execute("UPDATE sessions SET force_logout=1, logout_at=? "
                  "WHERE user_id=? AND logout_at IS NULL", (now, user_id))
    log_action(admin, "CODE_RESET", f"user_id={user_id}")
    return code


# ---------------------------------------------------------------- phone
def normalize_phone(raw: str) -> str:
    s = re.sub(r"[\s\-.()]", "", raw or "")
    if s.startswith("+"):
        s = "00" + s[1:]
    if not s.isdigit() or not s.startswith("00"):
        raise ServiceError("Le numéro WhatsApp doit commencer par l'indicatif pays "
                           f"(ex : {config.DEFAULT_COUNTRY_CODE}90123456).")
    if len(s) < 10 or len(s) > 17:
        raise ServiceError("Numéro WhatsApp invalide : vérifiez l'indicatif et le "
                           "nombre de chiffres.")
    return s


# --------------------------------------------------------------- commandes
def compute_line(material: dict, qty: int, width, height) -> dict:
    if qty < 1:
        raise ServiceError("La quantité doit être au moins 1.")
    if material["kind"] == "roll":
        if not width or not height or width <= 0 or height <= 0:
            raise ServiceError("Saisissez la largeur et la hauteur (en mètres).")
        unit = int(round(width * height * material["price"]))
        label = f"{material['name']} {width:g} x {height:g} m"
    else:
        width = height = None
        unit = int(round(material["price"]))
        label = material["name"]
    return {"material_id": material["id"], "label": label, "qty": qty,
            "width": width, "height": height,
            "unit_price": unit, "line_total": unit * qty}


def create_order(user, client_name: str, phone: str, lines: list) -> int:
    """lines : [{material_id, note, qty, width, height}]"""
    if user["role"] not in ("production", "admin"):
        raise ServiceError("Seuls la production et le directeur peuvent saisir une commande.")
    client_name = (client_name or "").strip()
    if len(client_name) < 2:
        raise ServiceError("Saisissez le nom du client.")
    phone = normalize_phone(phone)
    if not lines:
        raise ServiceError("Ajoutez au moins une ligne à la commande.")
    mats = {m["id"]: m for m in materials_available()}
    now = db.now_utc()
    day = now.strftime("%Y-%m-%d")
    with db.tx() as c:
        if c.execute("SELECT 1 FROM day_closures WHERE day=?", (day,)).fetchone():
            raise ServiceError("La journée est clôturée : aucune nouvelle commande "
                               "ne peut être saisie avant demain (00h GMT).")
        computed, need = [], {}
        for ln in lines:
            m = mats[ln["material_id"]]
            if m["price"] <= 0:
                raise ServiceError(f"Le prix de « {m['name']} » n'est pas défini "
                                   "(Options avancées → Stock et tarifs).")
            cl = compute_line(m, ln["qty"], ln.get("width"), ln.get("height"))
            note = (ln.get("note") or "").strip()
            cl["designation"] = cl["label"] + (f" - {note}" if note else "")
            computed.append(cl)
            need[m["id"]] = need.get(m["id"], 0) + consumption(
                m, ln["qty"], ln.get("width"), ln.get("height"))
        for mid, n in need.items():
            m = mats[mid]
            if m["available"] <= 1e-9:
                raise ServiceError(f"« {m['name']} » : stock épuisé. Faites d'abord une "
                                   "entrée en stock avant de le facturer.")
            if n > m["available"] + 1e-9:
                raise ServiceError(f"Stock insuffisant pour « {m['name']} » : disponible "
                                   f"{m['available']:.2f}, nécessaire {n:.2f}.")
        total = sum(x["line_total"] for x in computed)
        invoice_no = cloud.next_invoice()        # numéro central quand Internet est disponible
        if not invoice_no or c.execute("SELECT 1 FROM orders WHERE invoice_no=?",
                                       (invoice_no,)).fetchone():
            n = c.execute(
                "SELECT COALESCE(MAX(CAST(substr(invoice_no,7) AS INTEGER)),0)+1 "
                "FROM orders WHERE invoice_no LIKE ?", (f"{now.year}-L%",)).fetchone()[0]
            invoice_no = f"{now.year}-L{n:04d}"   # hors connexion : numéro local
        cur = c.execute(
            "INSERT INTO orders(invoice_no,client_name,client_phone,day,created_at,"
            "created_by_id,created_by_name,total) VALUES(?,?,?,?,?,?,?,?)",
            (invoice_no, client_name, phone, day, db.ts(now), user["id"],
             user["name"], total))
        oid = cur.lastrowid
        for x in computed:
            c.execute("INSERT INTO order_lines(order_id,material_id,designation,qty,"
                      "width,height,unit_price,line_total) VALUES(?,?,?,?,?,?,?,?)",
                      (oid, x["material_id"], x["designation"], x["qty"], x["width"],
                       x["height"], x["unit_price"], x["line_total"]))
        c.execute("INSERT INTO notifications(target_role,kind,order_id,message,created_at)"
                  " VALUES('secretary','new_order',?,?,?)",
                  (oid, f"Nouvelle commande {invoice_no} — {client_name} "
                        f"({money(total)} {config.CURRENCY})", db.ts(now)))
    log_action(user, "ORDER_CREATED", invoice_no)
    return oid


def get_order(order_id: int) -> dict:
    o = db.fetchone("SELECT * FROM orders WHERE id=?", (order_id,))
    if not o:
        raise ServiceError("Commande introuvable.")
    o["lines"] = db.fetchall("SELECT * FROM order_lines WHERE order_id=? ORDER BY id",
                             (order_id,))
    return o


def list_orders(scope="today") -> list:
    if scope == "today":
        return db.fetchall("SELECT * FROM orders WHERE day=? ORDER BY id DESC",
                           (today_day(),))
    if scope == "yesterday":
        return db.fetchall("SELECT * FROM orders WHERE day=? ORDER BY id DESC",
                           (yesterday_day(),))
    if scope == "active":
        return db.fetchall("SELECT * FROM orders WHERE status!='done' ORDER BY id DESC")
    return db.fetchall("SELECT * FROM orders ORDER BY id DESC LIMIT 1000")


def orders_signature() -> tuple:
    r = db.fetchone(
        "SELECT COUNT(*) c, COALESCE(MAX(id),0) m, "
        "COALESCE(SUM(CASE status WHEN 'new' THEN 1 WHEN 'in_production' THEN 10 "
        "ELSE 100 END),0) s, COALESCE(SUM(client_notified),0) n FROM orders")
    e = db.fetchone("SELECT COUNT(*) AS c, COALESCE(MAX(id),0) AS m FROM expenses")
    k = db.fetchone("SELECT (SELECT COUNT(*) FROM cl_orders) AS a, "
                    "(SELECT COALESCE(SUM(CASE status WHEN 'received' THEN 1 ELSE 10 END),0) "
                    " FROM cl_orders) AS b, (SELECT COUNT(*) FROM cl_msgs) AS c, "
                    "(SELECT COUNT(*) FROM cl_clients) AS d")
    return (r["c"], r["m"], r["s"], r["n"], e["c"], e["m"], k["a"], k["b"], k["c"], k["d"])


def start_production(user, order_id: int) -> None:
    if user["role"] not in ("production", "admin"):
        raise ServiceError("Seuls la production et le directeur peuvent lancer une commande.")
    with db.tx() as c:
        o = c.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o or o["status"] != "new":
            raise ServiceError("Cette commande a déjà été lancée.")
        c.execute("UPDATE orders SET status='in_production', started_at=?, "
                  "started_by_name=? WHERE id=?", (db.ts(), user["name"], order_id))
    log_action(user, "ORDER_STARTED", str(order_id))


def finish_order(user, order_id: int) -> None:
    """La production et le directeur valident « commande terminée »."""
    if user["role"] not in ("production", "admin"):
        raise ServiceError("Seuls la production et le directeur peuvent valider une commande terminée.")
    with db.tx() as c:
        o = c.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not o or o["status"] == "done":
            raise ServiceError("Cette commande est déjà terminée.")
        if o["status"] != "in_production":
            raise ServiceError("Lancez d'abord la production de cette commande.")
        for ln in c.execute("SELECT l.*, m.kind, m.roll_width, m.name AS mname FROM order_lines l "
                            "JOIN materials m ON m.id=l.material_id WHERE order_id=?",
                            (order_id,)).fetchall():
            if ln["kind"] == "roll":
                used = ln["width"] * ln["height"] * ln["qty"] / (ln["roll_width"] or 1)
            else:
                used = ln["qty"]
            c.execute("UPDATE materials SET stock = stock - ? WHERE id=?",
                      (used, ln["material_id"]))
            _move(c, ln["mname"], -used, "consume", o["invoice_no"], user["name"])
        now = db.ts()
        c.execute("UPDATE orders SET status='done', done_at=?, done_by_name=?, "
                  "stock_deducted=1 WHERE id=?", (now, user["name"], order_id))
        c.execute("INSERT INTO notifications(target_role,kind,order_id,message,created_at)"
                  " VALUES('secretary','order_done',?,?,?)",
                  (order_id, f"Impression terminée : {o['invoice_no']} — "
                             f"{o['client_name']}", now))
    log_action(user, "ORDER_DONE", str(order_id))


def mark_client_notified(user, order_id: int) -> None:
    db.execute("UPDATE orders SET client_notified=1, client_notified_at=? WHERE id=?",
               (db.ts(), order_id))
    log_action(user, "CLIENT_NOTIFIED", str(order_id))


# ----------------------------------------------------------- notifications
def unread_notifications(user) -> list:
    since = max(user["created_at"], db.ts(db.now_utc() - timedelta(days=1)))
    return db.fetchall(
        "SELECT n.* FROM notifications n WHERE n.target_role IN (?, 'staff') "
        "AND n.created_at>=? AND NOT EXISTS (SELECT 1 FROM notification_reads r "
        "WHERE r.notification_id=n.id AND r.user_id=?) ORDER BY n.id",
        (user["role"], since, user["id"]))


def mark_notifications_read(user, ids: list) -> None:
    with db.tx() as c:
        for i in ids:
            c.execute("INSERT OR IGNORE INTO notification_reads VALUES(?,?)",
                      (i, user["id"]))


# ------------------------------------------------------ chiffre d'affaires
def revenue(day_from: str, day_to: str) -> dict:
    r = db.fetchone("SELECT COALESCE(SUM(total),0) AS total, COUNT(*) AS n "
                    "FROM orders WHERE day BETWEEN ? AND ?", (day_from, day_to))
    return {"total": r["total"], "count": r["n"]}


def period_stats(day_from: str, day_to: str) -> dict:
    """CA, commandes, clients distincts, commandes terminées et dépenses de la période."""
    r = db.fetchone(
        "SELECT COALESCE(SUM(total),0) AS total, COUNT(*) AS orders, "
        "COUNT(DISTINCT client_phone) AS clients, "
        "COALESCE(SUM(CASE WHEN status='done' THEN 1 ELSE 0 END),0) AS done "
        "FROM orders WHERE day BETWEEN ? AND ?", (day_from, day_to))
    e = db.fetchone("SELECT COALESCE(SUM(amount),0) AS total, COUNT(*) AS n "
                    "FROM expenses WHERE day BETWEEN ? AND ?", (day_from, day_to))
    r["expenses"], r["expenses_count"] = e["total"], e["n"]
    return r


def day_stats(day: str) -> dict:
    return period_stats(day, day)


def daily_totals(day_from: str, day_to: str) -> list:
    return db.fetchall(
        "SELECT o.day, COALESCE(SUM(o.total),0) AS total, COUNT(*) AS n, "
        "d.closed_by_name, d.closed_at FROM orders o "
        "LEFT JOIN day_closures d ON d.day=o.day "
        "WHERE o.day BETWEEN ? AND ? GROUP BY o.day ORDER BY o.day DESC",
        (day_from, day_to))


# ------------------------------------------------------------------ clients
def list_clients(search: str = "") -> list:
    """Clients = personnes ayant passé commande (créés automatiquement, jamais saisis)."""
    rows = db.fetchall(
        "SELECT o.client_phone AS phone, COUNT(*) AS orders, COALESCE(SUM(o.total),0) AS total, "
        "MAX(o.created_at) AS last_at, "
        "(SELECT o2.client_name FROM orders o2 WHERE o2.client_phone=o.client_phone "
        " ORDER BY o2.id DESC LIMIT 1) AS name "
        "FROM orders o GROUP BY o.client_phone ORDER BY MAX(o.created_at) DESC")
    known = {r["phone"] for r in rows}
    for k in db.fetchall("SELECT * FROM cl_clients ORDER BY created_at DESC"):
        if k["phone"] not in known:       # inscrit sur l'application, pas encore de facture
            rows.append({"phone": k["phone"], "orders": 0, "total": 0,
                         "last_at": k["created_at"], "name": k["name"]})
    q = (search or "").strip().lower()
    if q:
        rows = [r for r in rows if q in (r["name"] or "").lower() or q in r["phone"]]
    return rows


def client_orders(phone: str) -> list:
    return db.fetchall("SELECT * FROM orders WHERE client_phone=? ORDER BY id DESC", (phone,))


def close_sessions_local(uid: str) -> None:
    """Ferme les sessions locales d'un utilisateur dont la session a été fermée en ligne
    (verrouillage, code initialisé ou révoqué par le directeur)."""
    db.execute("UPDATE sessions SET force_logout=1, logout_at=? WHERE logout_at IS NULL "
               "AND user_id IN (SELECT id FROM users WHERE uid=?)", (db.ts(), uid))


# ---------------------------------------------------------------- dépenses
STAFF_HISTORY_DAYS = 7


def min_day_for(user) -> str:
    """Date la plus ancienne autorisée : 7 jours en arrière pour le secrétariat/production."""
    return "0000-01-01" if user["role"] == "admin" else day_offset(-STAFF_HISTORY_DAYS)


def add_expense(user, day: str, designation: str, amount: int) -> int:
    designation = (designation or "").strip()
    if len(designation) < 2:
        raise ServiceError("Saisissez la désignation de la dépense.")
    if amount is None or amount <= 0:
        raise ServiceError("Le montant doit être supérieur à 0.")
    if day > today_day():
        raise ServiceError("La date de la dépense ne peut pas être dans le futur.")
    if day < min_day_for(user):
        raise ServiceError("Vous ne pouvez pas saisir une dépense de plus de "
                           f"{STAFF_HISTORY_DAYS} jours en arrière.")
    if user["role"] != "admin" and is_day_closed(day):
        raise ServiceError("Cette journée est clôturée : seul le directeur peut y ajouter "
                           "une dépense.")
    eid = db.execute("INSERT INTO expenses(day,designation,amount,created_at,created_by_id,"
                     "created_by_name,uid) VALUES(?,?,?,?,?,?,?)",
                     (day, designation, int(amount), db.ts(), user["id"], user["name"],
                      str(uuid.uuid4())))
    log_action(user, "EXPENSE_ADDED", f"{designation} {amount}")
    return eid


def list_expenses(day_from: str, day_to: str, employee: str = None) -> list:
    sql = "SELECT * FROM expenses WHERE day BETWEEN ? AND ?"
    args = [day_from, day_to]
    if employee:
        sql += " AND created_by_name=?"
        args.append(employee)
    return db.fetchall(sql + " ORDER BY day, id", args)


# ---------------------------------------------------------- données de rapports
def validate_period(user, day_from: str, day_to: str) -> None:
    if day_from > day_to:
        raise ServiceError("La date de début doit précéder la date de fin.")
    if day_to > today_day():
        raise ServiceError("La date de fin ne peut pas être dans le futur.")
    if day_from < min_day_for(user):
        raise ServiceError("Vos rapports sont limités aux "
                           f"{STAFF_HISTORY_DAYS} derniers jours (à partir du "
                           f"{fmt_fr_day(min_day_for(user))}).")


def query_orders(day_from, day_to, status=None, employee=None, client=None) -> list:
    sql = "SELECT * FROM orders WHERE day BETWEEN ? AND ?"
    args = [day_from, day_to]
    if status:
        sql += " AND status=?"
        args.append(status)
    if employee:
        sql += " AND created_by_name=?"
        args.append(employee)
    if client and client.strip():
        sql += " AND (client_name LIKE ? OR client_phone LIKE ?)"
        args += [f"%{client.strip()}%"] * 2
    return db.fetchall(sql + " ORDER BY created_at, id", args)


def employee_names() -> list:
    rows = db.fetchall("SELECT created_by_name AS n FROM orders UNION "
                       "SELECT created_by_name FROM expenses UNION "
                       "SELECT name FROM users WHERE revoked=0")
    return sorted({r["n"] for r in rows if r["n"]})


def daily_summary(day_from: str, day_to: str) -> list:
    orders = {r["day"]: r for r in db.fetchall(
        "SELECT day, COUNT(*) AS n, COUNT(DISTINCT client_phone) AS clients, "
        "COALESCE(SUM(total),0) AS total FROM orders WHERE day BETWEEN ? AND ? "
        "GROUP BY day", (day_from, day_to))}
    exps = {r["day"]: r["total"] for r in db.fetchall(
        "SELECT day, COALESCE(SUM(amount),0) AS total FROM expenses "
        "WHERE day BETWEEN ? AND ? GROUP BY day", (day_from, day_to))}
    out = []
    for day in sorted(set(orders) | set(exps)):
        o = orders.get(day, {"n": 0, "clients": 0, "total": 0})
        out.append({"day": day, "orders": o["n"], "clients": o["clients"],
                    "revenue": o["total"], "expenses": exps.get(day, 0),
                    "balance": o["total"] - exps.get(day, 0)})
    return out


# ---------------------------------------------------------------- clôture
def is_day_closed(day: str) -> bool:
    return db.fetchone("SELECT 1 AS x FROM day_closures WHERE day=?", (day,)) is not None


def day_to_close():
    """Jour à clôturer (None si rien à faire) : hier non clôturé, ou aujourd'hui après 18h GMT."""
    y = yesterday_day()
    if revenue(y, y)["count"] and not is_day_closed(y):
        return y
    now = db.now_utc()
    t = today_day()
    if now.hour >= config.CLOSING_HOUR_UTC and not is_day_closed(t):
        return t
    return None


def close_day(user, day: str) -> dict:
    if user["role"] not in ("secretary", "admin"):
        raise ServiceError("Seuls le secrétariat et le directeur peuvent clôturer la journée.")
    if is_day_closed(day):
        raise ServiceError("Cette journée est déjà clôturée.")
    rev = revenue(day, day)
    db.execute("INSERT INTO day_closures(day,closed_at,closed_by_name,total,orders_count)"
               " VALUES(?,?,?,?,?)",
               (day, db.ts(), user["name"], rev["total"], rev["count"]))
    log_action(user, "DAY_CLOSED", day)
    return rev


def pending_orders_count(day: str) -> int:
    return db.fetchone("SELECT COUNT(*) AS n FROM orders WHERE day=? AND status!='done'",
                       (day,))["n"]


# ------------------------------------------------------- mots en français
_UNITS = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
          "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize", "dix-sept",
          "dix-huit", "dix-neuf"]
_TENS = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante"]


def _below100(n: int) -> str:
    if n < 20:
        return _UNITS[n]
    if n < 70:
        t, u = divmod(n, 10)
        if u == 0:
            return _TENS[t]
        return _TENS[t] + (" et un" if u == 1 else "-" + _UNITS[u])
    if n < 80:
        return "soixante et onze" if n == 71 else "soixante-" + _UNITS[n - 60]
    return "quatre-vingts" if n == 80 else "quatre-vingt-" + _UNITS[n - 80]


def _below1000(n: int, final: bool) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        s = "cent" if h == 1 else _UNITS[h] + " cent"
        if h > 1 and r == 0 and final:
            s += "s"
        parts.append(s)
    if r:
        parts.append("quatre-vingt" if (r == 80 and not final) else _below100(r))
    return " ".join(parts)


def number_to_words(n: int) -> str:
    if n == 0:
        return "zéro"
    out = []
    for name, div in (("milliard", 10 ** 9), ("million", 10 ** 6)):
        q, n = divmod(n, div)
        if q:
            out.append(_below1000(q, True) + " " + name + ("s" if q > 1 else ""))
    q, n = divmod(n, 1000)
    if q:
        out.append("mille" if q == 1 else _below1000(q, False) + " mille")
    if n:
        out.append(_below1000(n, True))
    return " ".join(out)
