"""B-Graphic Studio — logiciel de gestion d'impression numérique grand format."""
import tkinter as tk
from tkinter import messagebox

from app import cloud, config, db, services
from app.ui import theme
from app.ui.login import LoginFrame
from app.ui.main_window import MainFrame
from app.ui.wizard import WizardFrame


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{config.APP_NAME} — Gestion {config.APP_VERSION}")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1320, sw - 30), min(820, sh - 80)
        self.geometry(f"{w}x{h}+{max((sw - w) // 2, 0)}+{max((sh - h) // 2 - 20, 0)}")
        self.minsize(1180, 660)
        try:
            self.iconbitmap(config.resource_path("assets/icon.ico"))
        except Exception:
            pass
        theme.apply_theme(self)
        self.frame = None
        self.user = None
        self.session_id = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        try:
            db.init_db()
        except Exception as exc:
            messagebox.showerror(
                "Base de données",
                f"Impossible d'ouvrir la base de données :\n{exc}\n\n"
                "Vous pouvez choisir un autre dossier depuis l'écran de connexion.")
        self.show_login()

    def _swap(self, frame):
        if self.frame is not None:
            self.frame.destroy()
        self.frame = frame
        self.frame.pack(fill="both", expand=True)

    def show_login(self, message=None):
        self._swap(LoginFrame(self, self, message))

    def on_login(self, user, secret=None):
        self.user = user
        self.session_id = services.start_session(user)
        cloud.sync.start()
        cloud.sync.set_credentials(user, secret)
        if user["role"] == "admin" and not services.setup_done():
            self._swap(WizardFrame(self, self, user))
        else:
            self.show_main()

    def show_main(self):
        self._swap(MainFrame(self, self, self.user, self.session_id))

    def logout(self, message=None):
        cloud.sync.clear()
        if self.session_id:
            try:
                services.end_session(self.session_id)
            except Exception:
                pass
        self.user, self.session_id = None, None
        self.show_login(message)

    def on_close(self):
        cloud.sync.clear()
        if self.session_id:
            try:
                services.end_session(self.session_id)
            except Exception:
                pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
