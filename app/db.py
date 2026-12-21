"""Accès à la base SQLite (locale ou dans un dossier réseau partagé)."""
import contextlib
import hashlib
import sqlite3
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL CHECK (role IN ('admin','secretary','production')),
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    code TEXT UNIQUE,
    pw_salt TEXT,
    pw_hash TEXT,
    revoked INTEGER NOT NULL DEFAULT 0,
    access_allowed INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    machine TEXT,
    login_at TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    logout_at TEXT,
    force_logout INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('roll','sheet')),
    stock REAL NOT NULL DEFAULT 0,
    price REAL NOT NULL DEFAULT 0,
    roll_width REAL NOT NULL DEFAULT 1.6,
    configured INTEGER NOT NULL DEFAULT 0,
    unit_label TEXT NOT NULL DEFAULT '',
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS stock_moves (
    uid TEXT PRIMARY KEY, material TEXT NOT NULL, delta REAL NOT NULL, kind TEXT NOT NULL,
    note TEXT, user_name TEXT, created_at TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT NOT NULL UNIQUE,
    client_name TEXT NOT NULL,
    client_phone TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','in_production','done')),
    day TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by_id INTEGER NOT NULL,
    created_by_name TEXT NOT NULL,
    started_at TEXT, started_by_name TEXT,
    done_at TEXT, done_by_name TEXT,
    total INTEGER NOT NULL DEFAULT 0,
    stock_deducted INTEGER NOT NULL DEFAULT 0,
    client_notified INTEGER NOT NULL DEFAULT 0,
    client_notified_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_orders_day ON orders(day);

CREATE TABLE IF NOT EXISTS order_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    material_id INTEGER NOT NULL REFERENCES materials(id),
    designation TEXT NOT NULL,
    qty INTEGER NOT NULL,
    width REAL, height REAL,
    unit_price INTEGER NOT NULL,
    line_total INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_role TEXT NOT NULL,
    kind TEXT NOT NULL,
    order_id INTEGER,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notification_reads (
    notification_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (notification_id, user_id)
);

CREATE TABLE IF NOT EXISTS day_closures (
    day TEXT PRIMARY KEY,
    closed_at TEXT NOT NULL,
    closed_by_name TEXT NOT NULL,
    total INTEGER NOT NULL,
    orders_count INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    qty REAL NOT NULL,
    kind TEXT NOT NULL,
    note TEXT,
    user_name TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    designation TEXT NOT NULL,
    amount INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    created_by_id INTEGER NOT NULL,
    created_by_name TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_expenses_day ON expenses(day);

CREATE TABLE IF NOT EXISTS cl_clients (
    id TEXT PRIMARY KEY, name TEXT, phone TEXT, created_at TEXT, last_seen TEXT
);
CREATE TABLE IF NOT EXISTS cl_orders (
    id TEXT PRIMARY KEY, client_id TEXT, client_name TEXT, client_phone TEXT,
    support TEXT, note TEXT, status TEXT, invoice_no TEXT, created_at TEXT,
    invoiced_at TEXT, invoiced_by TEXT
);
CREATE TABLE IF NOT EXISTS cl_files (
    id TEXT PRIMARY KEY, client_order_id TEXT, path TEXT, file_name TEXT, mime TEXT,
    size_bytes INTEGER, support TEXT, qty INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS cl_msgs (
    id INTEGER PRIMARY KEY, client_id TEXT, sender TEXT, staff_name TEXT, body TEXT,
    created_at TEXT, seen INTEGER NOT NULL DEFAULT 0, staff_label TEXT
);

CREATE TABLE IF NOT EXISTS cloud_sync_state (
    k TEXT PRIMARY KEY,
    h TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    user_name TEXT,
    action TEXT NOT NULL,
    detail TEXT
);
"""

MATERIALS_DEFAULT = [
    ("Bâche", "roll"), ("Vinyle", "roll"), ("Papier photo", "roll"),
    ("Canvas", "roll"), ("One way", "roll"), ("Transparent", "roll"),
    ("Backlit", "roll"), ("PVC roll up", "roll"),
    ("DTF film A4", "sheet"), ("DTF film A3", "sheet"), ("DTF film A2", "sheet"),
    ("DTF UV film A4", "sheet"), ("DTF UV film A3", "sheet"),
    ("DTF UV film A2", "sheet"),
]


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def ts(dt: datetime = None) -> str:
    return (dt or now_utc()).strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.db_path(), timeout=20, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


@contextlib.contextmanager
def tx(immediate: bool = True):
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def fetchall(sql: str, args=()) -> list:
    conn = connect()
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def fetchone(sql: str, args=()):
    conn = connect()
    try:
        row = conn.execute(sql, args).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def execute(sql: str, args=()) -> int:
    with tx() as c:
        return c.execute(sql, args).lastrowid


def _ensure_column(conn, table: str, col: str, decl: str) -> None:
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                               bytes.fromhex(salt), 200_000).hex()


def _migrate(conn) -> None:
    """Colonnes ajoutées pour la synchronisation en ligne (bases déjà installées)."""
    import secrets
    import uuid
    _ensure_column(conn, "materials", "unit_label", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "materials", "updated_at", "TEXT")
    _ensure_column(conn, "cl_files", "support", "TEXT")
    _ensure_column(conn, "cl_files", "qty", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "cl_msgs", "staff_label", "TEXT")
    for col in ("uid", "updated_at", "remote_seen", "remote_device"):
        _ensure_column(conn, "users", col, "TEXT")
    _ensure_column(conn, "expenses", "uid", "TEXT")
    conn.execute("UPDATE users SET updated_at=created_at WHERE updated_at IS NULL")
    for r in conn.execute("SELECT id FROM users WHERE uid IS NULL AND role!='admin'").fetchall():
        conn.execute("UPDATE users SET uid=? WHERE id=?", (str(uuid.uuid4()), r["id"]))
    for r in conn.execute("SELECT id FROM expenses WHERE uid IS NULL").fetchall():
        conn.execute("UPDATE expenses SET uid=? WHERE id=?", (str(uuid.uuid4()), r["id"]))
    # un seul directeur ; mot de passe initial par défaut (modifiable, stocké en ligne)
    emails = [e.lower() for e in config.ADMIN_EMAILS]
    ph = ",".join("?" * len(emails))
    conn.execute(f"DELETE FROM sessions WHERE user_id IN (SELECT id FROM users "
                 f"WHERE role='admin' AND lower(email) NOT IN ({ph}))", emails)
    conn.execute(f"DELETE FROM users WHERE role='admin' AND lower(email) NOT IN ({ph})", emails)
    for r in conn.execute("SELECT id FROM users WHERE role='admin' AND pw_hash IS NULL").fetchall():
        salt = secrets.token_hex(16)
        conn.execute("UPDATE users SET pw_salt=?, pw_hash=? WHERE id=?",
                     (salt, hash_password(config.DEFAULT_ADMIN_PASSWORD, salt), r["id"]))
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_uid ON users(uid)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_expenses_uid ON expenses(uid)")


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        now = ts()
        for email in config.ADMIN_EMAILS:
            name = email.split("@")[0].replace(".", " ").title()
            conn.execute(
                "INSERT OR IGNORE INTO users(role,name,email,created_at) "
                "VALUES('admin',?,?,?)", (name, email.lower(), now))
        for name, kind in MATERIALS_DEFAULT:
            conn.execute(
                "INSERT OR IGNORE INTO materials(name,kind) VALUES(?,?)",
                (name, kind))
        _migrate(conn)
    finally:
        conn.close()
