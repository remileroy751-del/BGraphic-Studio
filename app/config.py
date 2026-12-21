"""Constantes et configuration locale de B-Graphic Studio."""
import json
import os
import sys

APP_NAME = "B-Graphic Studio"
APP_FOLDER = "BGraphicStudio"
APP_VERSION = "1.5.0"

COMPANY_LINES = [
    "Commerce général - Graphic Design",
    "Imprimerie - Sérigraphie",
    "Tél: (228) 98 05 05 40",
    "Lomé-TOGO",
]

CURRENCY = "FCFA"
DEFAULT_COUNTRY_CODE = "00228"      # indicatif par défaut (Togo)
CLOSING_HOUR_UTC = 18               # clôture de journée : 18h GMT
MAX_CODES_PER_ROLE = 3              # 3 codes secrétariat + 3 codes production
POLL_SECONDS = 3                    # fréquence de rafraîchissement / notifications
ONLINE_TIMEOUT = 40                 # secondes sans signal => considéré hors ligne

# Administrateurs (directeurs). Le mot de passe est créé à la 1re connexion
# puis stocké (haché) dans la base de données de l'ordinateur.
ADMIN_EMAIL = "ekue07@gmail.com"
ADMIN_EMAILS = [ADMIN_EMAIL]
# Mot de passe initial du directeur (modifiable ensuite dans Options avancées → Options ;
# il est alors enregistré en ligne sur Supabase).
DEFAULT_ADMIN_PASSWORD = "Jesuistyros007"

# ---- Synchronisation en ligne (Supabase) : voir supabase_bgraphic.sql
CLOUD_ENABLED = True
SUPABASE_URL = "https://ckbzofyxuqjjqprfatvo.supabase.co"
SUPABASE_KEY = "sb_publishable_8ijdg1ATt-rkkKu7f5TXFQ_CTVIOybF"
CLOUD_POLL_SECONDS = 4

READY_MESSAGE = ("Votre impression est prête, merci de passer la récupérer. "
                 "B-Graphic Studio")


def resource_path(rel: str) -> str:
    """Chemin d'une ressource (fonctionne aussi une fois compilé avec PyInstaller)."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def local_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_FOLDER)
    os.makedirs(path, exist_ok=True)
    return path


CONFIG_FILE = os.path.join(local_dir(), "config.json")


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def set_option(key, value) -> None:
    cfg = load_config()
    cfg[key] = value
    save_config(cfg)


def get_option(key, default=None):
    return load_config().get(key, default)


def data_dir() -> str:
    """Dossier de la base de données (peut être un dossier réseau partagé)."""
    path = get_option("data_dir") or local_dir()
    os.makedirs(path, exist_ok=True)
    return path


def db_path() -> str:
    return os.path.join(data_dir(), "bgraphic.db")


def invoices_dir() -> str:
    path = os.path.join(local_dir(), "factures")
    os.makedirs(path, exist_ok=True)
    return path
