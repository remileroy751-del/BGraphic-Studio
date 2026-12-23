"""Synchronisation en ligne (Supabase) — fonctionne en arrière-plan, sans bloquer le logiciel.

Le logiciel garde TOUTES les données dans sa base locale (plusieurs mois). Vers Supabase,
seules les 14 derniers jours sont envoyées (commandes, dépenses, clôtures, supports, codes
d'accès). Les actions faites depuis l'application Android (nouvelles commandes, production,
verrouillage d'un utilisateur…) sont récupérées et appliquées ici.
Tout passe par des fonctions RPC protégées (voir supabase_bgraphic.sql).
"""
import hashlib
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from . import config, db


class CloudError(Exception):
    """Réponse d'erreur du serveur (message = code métier, ex : INVALID_CODE)."""


class CloudOffline(CloudError):
    """Réseau indisponible."""


class CloudRejected(Exception):
    """Le serveur a refusé le code d'accès (INVALID_CODE / ACCESS_LOCKED)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _post(fn: str, payload: dict, timeout: int = 20):
    req = urllib.request.Request(
        f"{config.SUPABASE_URL}/rest/v1/rpc/{fn}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"apikey": config.SUPABASE_KEY, "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8") or "null"
            return json.loads(body)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("message", "")
        except Exception:
            msg = f"HTTP {e.code}"
        raise CloudError(msg or f"HTTP {e.code}")
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise CloudOffline(str(e))


def _code(msg: str) -> str:
    return (msg or "").split("|")[0].strip()


def staff_login(code: str):
    """Valide un code d'accès en ligne. None si le serveur n'est pas joignable / configuré."""
    if not config.CLOUD_ENABLED:
        return None
    try:
        return _post("app_login", {"p_code": code, "p_device": socket.gethostname()}, 8)
    except CloudOffline:
        return None
    except CloudError as e:
        if _code(str(e)) in ("INVALID_CODE", "ACCESS_LOCKED"):
            raise CloudRejected(_code(str(e)))
        return None


def admin_login(email: str, password: str):
    """Mot de passe du directeur vérifié EN LIGNE. None si hors connexion / non configuré."""
    if not config.CLOUD_ENABLED:
        return None
    try:
        return _post("app_login_admin", {"p_email": email, "p_password": password,
                                         "p_device": socket.gethostname()}, 8)
    except CloudOffline:
        return None
    except CloudError as e:
        if _code(str(e)) in ("INVALID_CREDENTIALS", "NOT_ADMIN"):
            raise CloudRejected(_code(str(e)))
        return None


def next_invoice():
    """Numéro de facture central (AAAA-NNNN) ; None si hors connexion (numéro local ensuite)."""
    tok = sync.token
    if not config.CLOUD_ENABLED or not tok:
        return None
    try:
        res = _post("app_next_invoice", {"p_token": tok}, 4)
        return res if isinstance(res, str) and res else None
    except CloudError:
        return None


# ------------------------------------------------------------------ outils
def _iso(ts):
    return ts.replace(" ", "T") + "Z" if ts else None


def _ts(iso):
    """ISO 8601 du serveur -> « AAAA-MM-JJ HH:MM:SS » (UTC)."""
    if not iso:
        return None
    dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _hash(obj) -> str:
    return hashlib.md5(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                  default=str).encode("utf-8")).hexdigest()


def _chunks(seq, n=400):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


# ------------------------------------------------------------ envoi (push)
def build_push(role: str):
    """Retourne (payload, pending) : seulement ce qui a changé depuis le dernier envoi."""
    cutoff = db.ts(db.now_utc() - timedelta(days=14))
    cutoff_day = cutoff[:10]
    state = {r["k"]: r["h"] for r in db.fetchall("SELECT k,h FROM cloud_sync_state")}
    pending, push = {}, {}

    # --- commandes + lignes
    orders = db.fetchall("SELECT * FROM orders WHERE created_at >= ?", (cutoff,))
    lines_by = {}
    for chunk in _chunks([o["id"] for o in orders]):
        for ln in db.fetchall(
                "SELECT l.*, m.name AS material_name FROM order_lines l "
                "JOIN materials m ON m.id=l.material_id WHERE l.order_id IN (%s) ORDER BY l.id"
                % ",".join("?" * len(chunk)), chunk):
            lines_by.setdefault(ln["order_id"], []).append(ln)
    out = []
    for o in orders:
        obj = {
            "invoice_no": o["invoice_no"], "client_name": o["client_name"],
            "client_phone": o["client_phone"], "status": o["status"], "day": o["day"],
            "created_at": _iso(o["created_at"]), "created_by_name": o["created_by_name"],
            "started_at": _iso(o["started_at"]), "started_by_name": o["started_by_name"],
            "done_at": _iso(o["done_at"]), "done_by_name": o["done_by_name"],
            "total": o["total"], "stock_deducted": bool(o["stock_deducted"]),
            "client_notified": bool(o["client_notified"]),
            "client_notified_at": _iso(o["client_notified_at"]),
            "lines": [{"line_no": i + 1, "material_name": l["material_name"],
                       "designation": l["designation"], "qty": l["qty"], "width": l["width"],
                       "height": l["height"], "unit_price": l["unit_price"],
                       "line_total": l["line_total"]}
                      for i, l in enumerate(lines_by.get(o["id"], []))]}
        key, h = f"order:{o['invoice_no']}", _hash(obj)
        if state.get(key) != h:
            out.append(obj)
            pending[key] = h
    if out:
        push["orders"] = out

    # --- dépenses
    out = []
    for e in db.fetchall("SELECT * FROM expenses WHERE uid IS NOT NULL AND day >= ?", (cutoff_day,)):
        obj = {"uid": e["uid"], "day": e["day"], "designation": e["designation"],
               "amount": e["amount"], "created_at": _iso(e["created_at"]),
               "created_by_name": e["created_by_name"]}
        key, h = f"exp:{e['uid']}", _hash(obj)
        if state.get(key) != h:
            out.append(obj)
            pending[key] = h
    if out:
        push["expenses"] = out

    # --- clôtures (secrétariat / directeur)
    if role in ("secretary", "admin"):
        out = []
        for c in db.fetchall("SELECT * FROM day_closures WHERE day >= ?", (cutoff_day,)):
            obj = {"day": c["day"], "closed_at": _iso(c["closed_at"]),
                   "closed_by_name": c["closed_by_name"], "total": c["total"],
                   "orders_count": c["orders_count"]}
            key, h = f"close:{c['day']}", _hash(obj)
            if state.get(key) != h:
                out.append(obj)
                pending[key] = h
        if out:
            push["closures"] = out

    # --- supports : définitions (nom, type, unité, prix, largeur) — directeur ; configurés seulement
    if role == "admin":
        out = []
        for m in db.fetchall("SELECT * FROM materials WHERE configured=1"):
            obj = {"name": m["name"], "kind": m["kind"], "unit_label": m["unit_label"] or "",
                   "price": m["price"], "roll_width": m["roll_width"]}
            key, h = f"mat:{m['name']}", _hash(obj)
            if state.get(key) != h:
                obj["updated_at"] = _iso(m["updated_at"] or db.ts())
                out.append(obj)
                pending[key] = h
        if out:
            push["materials"] = out

    # --- mouvements de stock non encore envoyés (entrées, consommation) : jamais perdus hors connexion
    moves = []
    for mv in db.fetchall("SELECT * FROM stock_moves WHERE sent=0 ORDER BY created_at"):
        if role != "admin" and mv["kind"] != "consume":
            continue
        moves.append({"uid": mv["uid"], "material": mv["material"], "delta": mv["delta"],
                      "kind": mv["kind"], "note": mv["note"], "user_name": mv["user_name"],
                      "created_at": _iso(mv["created_at"])})
        pending[f"mv:{mv['uid']}"] = "sent"
    if moves:
        push["movements"] = moves

    # --- codes d'accès + présence (directeur)
    if role == "admin":
        out = []
        for u in db.fetchall("SELECT * FROM users WHERE uid IS NOT NULL AND role!='admin'"):
            obj = {"uid": u["uid"], "role": u["role"], "name": u["name"], "code": u["code"],
                   "access_allowed": bool(u["access_allowed"]), "revoked": bool(u["revoked"])}
            key, h = f"user:{u['uid']}", _hash(obj)
            if state.get(key) != h:
                obj["updated_at"] = _iso(u["updated_at"])
                out.append(obj)
                pending[key] = h
        if out:
            push["users"] = out
        limit = db.ts(db.now_utc() - timedelta(seconds=60))
        pres = [{"uid": r["uid"], "device": r["machine"], "last_seen": _iso(r["ls"])}
                for r in db.fetchall(
                    "SELECT u.uid AS uid, s.machine AS machine, MAX(s.last_seen) AS ls "
                    "FROM sessions s JOIN users u ON u.id=s.user_id "
                    "WHERE s.logout_at IS NULL AND u.uid IS NOT NULL AND s.last_seen>=? "
                    "GROUP BY u.uid, s.machine", (limit,))]
        if pres:
            push["presence"] = pres
    return push, pending


def _mark_sent(pending: dict) -> None:
    if not pending:
        return
    with db.tx() as c:
        for k, h in pending.items():
            if k.startswith("mv:"):
                c.execute("UPDATE stock_moves SET sent=1 WHERE uid=?", (k[3:],))
                continue
            c.execute("INSERT INTO cloud_sync_state(k,h) VALUES(?,?) "
                      "ON CONFLICT(k) DO UPDATE SET h=excluded.h", (k, h))


# ------------------------------------------------------- réception (pull)
_RANK = {"new": 0, "in_production": 1, "done": 2}


def _notify(c, kind, order_id, message, now):
    c.execute("INSERT INTO notifications(target_role,kind,order_id,message,created_at) "
              "VALUES('secretary',?,?,?,?)", (kind, order_id, message, now))


def _deduct_stock(c, order_id: int) -> None:
    for ln in c.execute("SELECT l.*, m.kind, m.roll_width, m.name AS mname FROM order_lines l "
                        "JOIN materials m ON m.id=l.material_id WHERE order_id=?",
                        (order_id,)).fetchall():
        if ln["kind"] == "roll":
            used = (ln["width"] or 0) * (ln["height"] or 0) * ln["qty"] / (ln["roll_width"] or 1)
        else:
            used = ln["qty"]
        c.execute("UPDATE materials SET stock = stock - ? WHERE id=?", (used, ln["material_id"]))
        c.execute("INSERT INTO stock_moves(uid,material,delta,kind,note,user_name,created_at,sent) "
                  "VALUES(?,?,?,?,?,?,?,0)",
                  (str(__import__("uuid").uuid4()), ln["mname"], -used, "consume", "Commande reçue en ligne",
                   "Synchronisation", db.ts()))


def apply_materials(remote: list) -> None:
    """Supports, prix et stock : la base en ligne fait foi (aucun conflit entre ordinateurs)."""
    if not remote:
        return
    with db.tx() as c:
        for m in remote:
            vals = (m["kind"], m.get("unit_label") or "", m["price"], m["roll_width"], m["stock"],
                    _ts(m.get("updated_at")) or db.ts())
            row = c.execute("SELECT id FROM materials WHERE name=?", (m["name"],)).fetchone()
            if row:
                c.execute("UPDATE materials SET kind=?, unit_label=?, price=?, roll_width=?, stock=?, "
                          "configured=1, updated_at=? WHERE id=?", vals + (row["id"],))
            else:
                c.execute("INSERT INTO materials(name,kind,unit_label,price,roll_width,stock,configured,"
                          "updated_at) VALUES(?,?,?,?,?,?,1,?)", (m["name"],) + vals)


def apply_orders(remote: list) -> None:
    from . import services
    now = db.ts()
    for r in remote:
        created = _ts(r["created_at"])
        with db.tx() as c:
            loc = c.execute("SELECT * FROM orders WHERE invoice_no=?",
                            (r["invoice_no"],)).fetchone()
            if loc is None:
                cur = c.execute(
                    "INSERT INTO orders(invoice_no,client_name,client_phone,status,day,created_at,"
                    "created_by_id,created_by_name,started_at,started_by_name,done_at,done_by_name,"
                    "total,stock_deducted,client_notified,client_notified_at) "
                    "VALUES(?,?,?,?,?,?,0,?,?,?,?,?,?,?,?,?)",
                    (r["invoice_no"], r["client_name"], r["client_phone"], r["status"], r["day"],
                     created, r.get("created_by_name") or "?", _ts(r.get("started_at")),
                     r.get("started_by_name"), _ts(r.get("done_at")), r.get("done_by_name"),
                     r.get("total") or 0, 1 if r.get("stock_deducted") else 0,
                     1 if r.get("client_notified") else 0, _ts(r.get("client_notified_at"))))
                oid = cur.lastrowid
                for ln in r.get("lines", []):
                    c.execute("INSERT OR IGNORE INTO materials(name,kind) VALUES(?,?)",
                              (ln["material_name"], "roll" if ln.get("width") else "sheet"))
                    mid = c.execute("SELECT id FROM materials WHERE name=?",
                                    (ln["material_name"],)).fetchone()["id"]
                    c.execute("INSERT INTO order_lines(order_id,material_id,designation,qty,width,"
                              "height,unit_price,line_total) VALUES(?,?,?,?,?,?,?,?)",
                              (oid, mid, ln["designation"], ln["qty"], ln.get("width"),
                               ln.get("height"), ln["unit_price"], ln["line_total"]))
                if r["status"] == "new":
                    _notify(c, "new_order", oid,
                            f"Nouvelle commande {r['invoice_no']} — {r['client_name']} "
                            f"({services.money(r.get('total'))} {config.CURRENCY})", now)
                elif r["status"] == "done" and not r.get("stock_deducted"):
                    _deduct_stock(c, oid)
                    c.execute("UPDATE orders SET stock_deducted=1 WHERE id=?", (oid,))
                continue
            # commande déjà connue : le statut ne peut qu'avancer
            if _RANK[r["status"]] > _RANK[loc["status"]]:
                c.execute("UPDATE orders SET status=?, started_at=COALESCE(started_at,?), "
                          "started_by_name=COALESCE(started_by_name,?), done_at=COALESCE(done_at,?),"
                          " done_by_name=COALESCE(done_by_name,?) WHERE id=?",
                          (r["status"], _ts(r.get("started_at")), r.get("started_by_name"),
                           _ts(r.get("done_at")), r.get("done_by_name"), loc["id"]))
                if r["status"] == "done":
                    if not loc["stock_deducted"] and not r.get("stock_deducted"):
                        _deduct_stock(c, loc["id"])
                    c.execute("UPDATE orders SET stock_deducted=1 WHERE id=?", (loc["id"],))
                    _notify(c, "order_done", loc["id"],
                            f"Impression terminée : {loc['invoice_no']} — {loc['client_name']}", now)
            if r.get("client_notified") and not loc["client_notified"]:
                c.execute("UPDATE orders SET client_notified=1, client_notified_at=? WHERE id=?",
                          (_ts(r.get("client_notified_at")) or now, loc["id"]))
            if r.get("stock_deducted") and not loc["stock_deducted"]:
                c.execute("UPDATE orders SET stock_deducted=1 WHERE id=?", (loc["id"],))


def apply_expenses(remote: list) -> None:
    with db.tx() as c:
        for e in remote:
            c.execute("INSERT OR IGNORE INTO expenses(uid,day,designation,amount,created_at,"
                      "created_by_id,created_by_name) VALUES(?,?,?,?,?,0,?)",
                      (e["uid"], e["day"], e["designation"], e["amount"], _ts(e["created_at"]),
                       e.get("created_by_name") or "?"))


def apply_closures(remote: list) -> None:
    with db.tx() as c:
        for d in remote:
            c.execute("INSERT OR IGNORE INTO day_closures(day,closed_at,closed_by_name,total,"
                      "orders_count) VALUES(?,?,?,?,?)",
                      (d["day"], _ts(d["closed_at"]), d.get("closed_by_name") or "?",
                       d.get("total") or 0, d.get("orders_count") or 0))


def apply_users(remote: list) -> None:
    now = db.ts()
    with db.tx() as c:
        for u in remote:
            if u["role"] not in ("secretary", "production"):
                continue
            loc = c.execute("SELECT * FROM users WHERE uid=?", (u["id"],)).fetchone()
            if loc is None and u.get("code"):
                loc = c.execute("SELECT * FROM users WHERE code=? AND role!='admin'",
                                (u["code"],)).fetchone()
            rts = _ts(u.get("updated_at")) or now
            if loc is None:
                if u["revoked"]:
                    continue
                c.execute("INSERT INTO users(role,name,code,access_allowed,revoked,created_at,uid,"
                          "updated_at) VALUES(?,?,?,?,0,?,?,?)",
                          (u["role"], u["name"], u["code"], 1 if u["access_allowed"] else 0,
                           now, u["id"], rts))
                continue
            if rts > (loc["updated_at"] or ""):
                code = None if u["revoked"] else u["code"]
                c.execute("UPDATE users SET name=?, code=?, access_allowed=?, revoked=?, uid=?, "
                          "updated_at=? WHERE id=?",
                          (u["name"], code, 1 if u["access_allowed"] else 0,
                           1 if u["revoked"] else 0, u["id"], rts, loc["id"]))
                if u["revoked"] or not u["access_allowed"]:
                    c.execute("UPDATE sessions SET force_logout=1, logout_at=? "
                              "WHERE user_id=? AND logout_at IS NULL", (now, loc["id"]))
            c.execute("UPDATE users SET remote_seen=?, remote_device=? WHERE id=?",
                      (_ts(u.get("last_seen")), u.get("last_device"), loc["id"]))


def apply_clients_pull(res: dict) -> None:
    """Clients inscrits, commandes reçues (avec fichiers) et messagerie."""
    now = db.ts()
    recent = db.ts(db.now_utc() - timedelta(hours=24))
    with db.tx() as c:
        for k in res.get("clients") or []:
            c.execute("INSERT INTO cl_clients(id,name,phone,created_at,last_seen) VALUES(?,?,?,?,?) "
                      "ON CONFLICT(id) DO UPDATE SET name=excluded.name, phone=excluded.phone, "
                      "last_seen=excluded.last_seen",
                      (k["id"], k["name"], k["phone"], _ts(k.get("created_at")), _ts(k.get("last_seen"))))
        for co in res.get("client_orders") or []:
            created = _ts(co["created_at"])
            is_new = c.execute("SELECT 1 FROM cl_orders WHERE id=?", (co["id"],)).fetchone() is None
            supports = ", ".join(sorted({f.get("support") or "" for f in co.get("files") or []} - {""}))
            c.execute("INSERT OR REPLACE INTO cl_orders(id,client_id,client_name,client_phone,support,"
                      "note,status,invoice_no,created_at,invoiced_at,invoiced_by) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                      (co["id"], co["client_id"], co["client_name"], co["client_phone"], supports,
                       co.get("note"), co["status"], co.get("invoice_no"), created,
                       _ts(co.get("invoiced_at")), co.get("invoiced_by")))
            for f in co.get("files") or []:
                c.execute("INSERT OR REPLACE INTO cl_files(id,client_order_id,path,file_name,mime,"
                          "size_bytes,support,qty) VALUES(?,?,?,?,?,?,?,?)",
                          (f["id"], co["id"], f["path"], f["file_name"], f.get("mime"),
                           f.get("size_bytes") or 0, f.get("support"), f.get("qty") or 1))
            if is_new and co["status"] == "received" and created >= recent:
                n = len(co.get("files") or [])
                _notify_to(c, "staff", co["id"],
                           f"Nouvelle commande client reçue : {co['client_name']} "
                           f"({n} fichier(s) — {supports})", now)
        names = {r["id"]: r["name"] for r in c.execute("SELECT id,name FROM cl_clients").fetchall()}
        for m in res.get("messages") or []:
            created = _ts(m["created_at"])
            cur = c.execute("INSERT OR IGNORE INTO cl_msgs(id,client_id,sender,staff_name,body,"
                            "created_at,seen,staff_label) VALUES(?,?,?,?,?,?,?,?)",
                            (m["id"], m["client_id"], m["sender"], m.get("staff_name"), m["body"],
                             created, 0 if m["sender"] == "client" else 1, m.get("staff_label")))
            if cur.rowcount and m["sender"] == "client" and created >= recent:
                txt = m["body"] if len(m["body"]) <= 60 else m["body"][:57] + "…"
                for role in ("admin", "secretary", "production"):
                    _notify_to(c, role, None,
                               f"Message de {names.get(m['client_id'], 'un client')} : {txt}", now)


def _notify_to(c, role, order_id, message, now):
    c.execute("INSERT INTO notifications(target_role,kind,order_id,message,created_at) "
              "VALUES(?,?,?,?,?)", (role, "client", order_id, message, now))


def call(fn: str, payload: dict):
    """Appel RPC authentifié avec la session en cours (actions : facture, message…)."""
    tok = sync.token
    if not config.CLOUD_ENABLED or not tok:
        raise CloudError("OFFLINE")
    body = {"p_token": tok}
    body.update(payload)
    return _post(fn, body)


def public_url(path: str) -> str:
    return f"{config.SUPABASE_URL}/storage/v1/object/public/client-uploads/{path}"


def download(path: str, dest: str) -> None:
    req = urllib.request.Request(public_url(path), headers={"apikey": config.SUPABASE_KEY})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
    except (urllib.error.URLError, OSError) as e:
        raise CloudError(f"Téléchargement impossible : {e}")


def apply_pull(res: dict, role: str) -> None:
    apply_orders(res.get("orders") or [])
    apply_expenses(res.get("expenses") or [])
    apply_closures(res.get("closures") or [])
    if role == "admin":
        apply_users(res.get("users") or [])


# ------------------------------------------------------------- boucle
class Sync:
    """Thread de synchronisation : démarre à la connexion d'un utilisateur."""

    def __init__(self):
        self.creds = None
        self.token = None
        self.since = None
        self.since_clients = None
        self.status = "Hors connexion"
        self._lock = threading.Lock()
        self._started = False

    def start(self) -> None:
        if self._started or not config.CLOUD_ENABLED:
            return
        self._started = True
        threading.Thread(target=self._loop, daemon=True, name="cloud-sync").start()

    def set_credentials(self, user: dict, secret: str = None) -> None:
        with self._lock:
            self.creds = {"role": user["role"], "uid": user.get("uid"), "email": user.get("email"),
                          "code": user.get("code"), "secret": secret}
            self.token, self.since, self.since_clients = None, None, None
            self.status = "Connexion en ligne…"

    def clear(self) -> None:
        with self._lock:
            token, self.creds, self.token, self.since = self.token, None, None, None
            self.status = "Hors connexion"
        if token:
            try:
                _post("app_logout", {"p_token": token}, 5)
            except Exception:
                pass

    def _login(self, creds: dict) -> None:
        host = socket.gethostname()
        if creds["role"] == "admin":
            res = _post("app_login_admin", {"p_email": creds["email"],
                                            "p_password": creds["secret"] or "",
                                            "p_device": host})
        else:
            res = _post("app_login", {"p_code": creds["code"], "p_device": host})
        self.token = res["token"]
        self.since = None

    def _loop(self) -> None:
        while True:
            time.sleep(config.CLOUD_POLL_SECONDS)
            creds = self.creds
            if not creds:
                continue
            try:
                self._cycle(creds)
            except CloudOffline:
                self.status = "Hors ligne (synchronisation en attente)"
            except CloudError as e:
                self._handle_error(creds, _code(str(e)), str(e))
            except Exception as e:           # ne jamais faire tomber le logiciel
                self.status = f"Synchronisation : {e}"

    def _handle_error(self, creds: dict, code: str, msg: str) -> None:
        if code == "SESSION_CLOSED":
            self.token = None
            try:
                self._login(creds)            # jeton expiré ? sinon l'accès est vraiment fermé
                return
            except CloudError as e2:
                c2 = _code(str(e2))
                if c2 in ("ACCESS_LOCKED", "INVALID_CODE") and creds.get("uid"):
                    from . import services
                    services.close_sessions_local(creds["uid"])
                    self.status = "Accès fermé par le directeur"
                    self.creds = None
                    return
        if code in ("INVALID_CREDENTIALS", "NOT_ADMIN"):
            self.status = ("Identifiants non reconnus par Supabase "
                           "(utilisez le même mot de passe que dans Authentication > Users)")
            self.creds = None
            return
        self.status = f"Synchronisation : {msg}"

    def _setup_flag(self, creds: dict, res: dict) -> None:
        """Configuration (supports, prix, codes) partagée : en ligne = référence."""
        local = db.fetchone("SELECT value FROM settings WHERE key='setup_done'")
        local_done = bool(local and local["value"] == "1")
        if res.get("setup_done") and not local_done:
            for k in ("setup_done", "stock_configured"):
                db.execute("INSERT INTO settings(key,value) VALUES(?,'1') "
                           "ON CONFLICT(key) DO UPDATE SET value='1'", (k,))
        elif local_done and not res.get("setup_done") and creds["role"] == "admin":
            try:
                _post("app_setup_complete", {"p_token": self.token})
            except CloudError:
                pass                           # fonction absente côté serveur : sans gravité

    def update_secret(self, secret: str) -> None:
        with self._lock:
            if self.creds:
                self.creds["secret"] = secret

    def _cycle(self, creds: dict) -> None:
        if not self.token:
            self._login(creds)
        main_error = None
        try:                                   # données principales (factures, dépenses, matériaux…)
            push, pending = build_push(creds["role"])
            res = _post("app_sync", {"p_token": self.token, "p_since": self.since,
                                     "p_device": socket.gethostname(), "p_push": push or {}})
            _mark_sent(pending)
            apply_materials(res.get("materials") or [])
            self._setup_flag(creds, res)
            if creds["role"] == "admin":
                db.execute("INSERT INTO settings(key,value) VALUES('cloud_users_synced','1') "
                           "ON CONFLICT(key) DO UPDATE SET value='1'")
            apply_pull(res, creds["role"])
            self.since = res["server_time"]
        except CloudOffline:
            raise
        except Exception as e:                 # on continue : les commandes clients ne doivent pas attendre
            main_error = e
        try:                                   # clients, commandes reçues, messagerie
            res2 = _post("app_sync_clients", {"p_token": self.token,
                                              "p_since": self.since_clients})
            apply_clients_pull(res2)
            self.since_clients = res2["server_time"]
        except CloudOffline:
            raise
        except CloudError as e:
            if _code(str(e)) == "SESSION_CLOSED":
                raise
            if main_error is None:
                main_error = e
        if main_error is not None:
            raise main_error
        self.status = "En ligne"


sync = Sync()
