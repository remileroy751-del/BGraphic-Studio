"""Ouverture de WhatsApp avec la facture (PNG) ou le message « impression prête ».

WhatsApp ne permet pas de joindre une image par lien : le logiciel copie donc la
facture PNG dans le presse-papiers, ouvre la discussion du client dans WhatsApp
(application de bureau, sinon WhatsApp Web) puis colle l'image (Ctrl+V) si l'option
« collage automatique » est activée. Il ne reste qu'à appuyer sur Entrée pour envoyer.
"""
import os
import re
import subprocess
import threading
import time
import webbrowser
from urllib.parse import quote

from . import config, services

CREATE_NO_WINDOW = 0x08000000


def wa_number(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    return digits


def copy_image_to_clipboard(path: str) -> None:
    path = os.path.abspath(path).replace("'", "''")
    script = ("Add-Type -AssemblyName System.Windows.Forms;"
              "Add-Type -AssemblyName System.Drawing;"
              f"$img=[System.Drawing.Image]::FromFile('{path}');"
              "[System.Windows.Forms.Clipboard]::SetImage($img);$img.Dispose()")
    try:
        subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script],
                       check=True, timeout=25, creationflags=CREATE_NO_WINDOW)
    except Exception as exc:
        raise services.ServiceError(f"Impossible de copier la facture : {exc}")


def _open_chat(phone: str, text: str = "") -> None:
    number = wa_number(phone)
    suffix = f"&text={quote(text)}" if text else ""
    try:
        os.startfile(f"whatsapp://send?phone={number}{suffix}")   # type: ignore[attr-defined]
    except (AttributeError, OSError):
        q = f"?text={quote(text)}" if text else ""
        webbrowser.open(f"https://wa.me/{number}{q}")


def _press_ctrl_v() -> None:
    try:
        import ctypes
        user32 = ctypes.windll.user32            # type: ignore[attr-defined]
        user32.keybd_event(0x11, 0, 0, 0)         # Ctrl down
        user32.keybd_event(0x56, 0, 0, 0)         # V down
        user32.keybd_event(0x56, 0, 2, 0)         # V up
        user32.keybd_event(0x11, 0, 2, 0)         # Ctrl up
    except Exception:
        pass


def send_invoice(phone: str, png_path: str) -> str:
    """Retourne un message d'information à afficher à l'utilisateur."""
    copy_image_to_clipboard(png_path)
    _open_chat(phone)
    if config.get_option("auto_paste", True):
        threading.Thread(target=lambda: (time.sleep(5), _press_ctrl_v()),
                         daemon=True).start()
        return ("WhatsApp s'ouvre : la facture est collée automatiquement dans la "
                "discussion.\nVérifiez puis appuyez sur Entrée pour l'envoyer.\n\n"
                "(Si rien n'apparaît : cliquez dans la zone de message et faites Ctrl+V.)")
    return ("WhatsApp s'ouvre. La facture est dans le presse-papiers :\n"
            "cliquez dans la zone de message, faites Ctrl+V puis Entrée.")


def send_ready_message(phone: str) -> None:
    _open_chat(phone, config.READY_MESSAGE)
