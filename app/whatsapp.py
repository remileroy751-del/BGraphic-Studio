"""WhatsApp Desktop : ouverture de la discussion + facture PNG collée automatiquement.

Principe (WhatsApp n'autorise pas de pièce jointe par lien) :
 1. la facture PNG est copiée dans le presse-papiers ;
 2. WhatsApp **Desktop** est ouvert sur la discussion du client (whatsapp://send?phone=...) ;
 3. le logiciel attend la fenêtre « WhatsApp », la met au premier plan puis colle
    l'image (Ctrl+V). La facture apparaît dans la discussion, prête à l'envoi :
    il ne reste qu'à appuyer sur Entrée.
Si WhatsApp Desktop n'est pas installé, un message l'indique (pas de navigateur).
"""
import ctypes
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes
from urllib.parse import quote

from . import config, services

CREATE_NO_WINDOW = 0x08000000
_BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
             "vivaldi.exe", "iexplore.exe"}


def wa_number(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    return digits


def is_desktop_installed() -> bool:
    """Le protocole whatsapp:// est enregistré par WhatsApp Desktop."""
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"))
        return True
    except ImportError:
        return True                       # hors Windows : on ne bloque pas
    except OSError:
        return False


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


# ------------------------------------------------------------------ fenêtres
def _exe_name(user32, hwnd) -> str:
    try:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        kernel32 = ctypes.windll.kernel32
        h = kernel32.OpenProcess(0x1000, False, pid.value)   # QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        buf = ctypes.create_unicode_buffer(520)
        size = wintypes.DWORD(520)
        kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
        kernel32.CloseHandle(h)
        return os.path.basename(buf.value).lower()
    except Exception:
        return ""


def _find_whatsapp_window():
    """Fenêtre de WhatsApp Desktop (titre « WhatsApp », hors navigateurs)."""
    user32 = ctypes.windll.user32            # type: ignore[attr-defined]
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value.strip().lower() == "whatsapp" and \
                        _exe_name(user32, hwnd) not in _BROWSERS:
                    found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def _focus(hwnd) -> None:
    user32 = ctypes.windll.user32            # type: ignore[attr-defined]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)            # SW_RESTORE
    user32.keybd_event(0x12, 0, 0, 0)         # touche ALT : autorise le changement de focus
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)


def _ctrl_v() -> None:
    user32 = ctypes.windll.user32            # type: ignore[attr-defined]
    user32.keybd_event(0x11, 0, 0, 0)         # Ctrl
    user32.keybd_event(0x56, 0, 0, 0)         # V
    time.sleep(0.05)
    user32.keybd_event(0x56, 0, 2, 0)
    user32.keybd_event(0x11, 0, 2, 0)


def _paste_when_ready(was_open: bool) -> None:
    """Attend WhatsApp Desktop, le met au premier plan puis colle la facture."""
    try:
        deadline = time.time() + 40
        hwnd = None
        while time.time() < deadline:
            hwnd = _find_whatsapp_window()
            if hwnd:
                break
            time.sleep(0.5)
        if not hwnd:
            return
        time.sleep(2.0 if was_open else 6.0)   # chargement de la discussion
        for _ in range(2):                      # 2 tentatives de mise au premier plan
            _focus(hwnd)
            time.sleep(0.7)
        _ctrl_v()
    except Exception:
        pass


def _launch_chat(phone: str, text: str = "") -> None:
    number = wa_number(phone)
    suffix = f"&text={quote(text)}" if text else ""
    os.startfile(f"whatsapp://send?phone={number}{suffix}")   # type: ignore[attr-defined]


# ---------------------------------------------------------------------- API
def send_invoice(phone: str, png_path: str) -> str:
    """Ouvre WhatsApp Desktop et y charge la facture (image) dans la discussion."""
    copy_image_to_clipboard(png_path)
    was_open = _find_whatsapp_window() is not None
    try:
        _launch_chat(phone)
    except OSError:
        raise services.ServiceError(
            "WhatsApp Desktop n'est pas installé (ou n'est pas associé au lien "
            "whatsapp://).\nInstallez « WhatsApp » depuis le Microsoft Store ou "
            "whatsapp.com, connectez-le à votre téléphone, puis recommencez.")
    threading.Thread(target=_paste_when_ready, args=(was_open,), daemon=True).start()
    return ("WhatsApp Desktop s'ouvre : la facture se charge dans la discussion.\n"
            "Appuyez sur Entrée dans WhatsApp pour l'envoyer.\n"
            "(Si elle n'apparaît pas : cliquez dans la zone de message puis Ctrl+V.)")


def send_ready_message(phone: str) -> None:
    try:
        _launch_chat(phone, config.READY_MESSAGE)
    except OSError:
        import webbrowser
        webbrowser.open(f"https://wa.me/{wa_number(phone)}?text={quote(config.READY_MESSAGE)}")
