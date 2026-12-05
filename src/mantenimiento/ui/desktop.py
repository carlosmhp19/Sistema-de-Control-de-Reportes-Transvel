"""Punto de entrada de la aplicacion de escritorio TransVel."""

import logging
import tkinter as tk
from tkinter import messagebox

from mantenimiento.db.connection import Database
from mantenimiento.domain.auth import AuthenticatedUser
from mantenimiento.services.demo_maintenance_service import DemoMaintenanceService
from mantenimiento.ui.login_window import LoginWindow
from mantenimiento.ui.main_window import MainWindow


def build_service(mode: str | None = None):
    """Compatibilidad de pruebas del prototipo anterior; nunca se usa al iniciar."""
    if mode != "demo":
        raise ValueError("El sistema TransVel funciona con PostgreSQL, no con modo demo.")
    return DemoMaintenanceService()


def run() -> None:
    """Inicia el login; los paneles se muestran solo tras autenticar en PostgreSQL."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    root = tk.Tk()

    def clear_window() -> None:
        for widget in root.winfo_children():
            widget.destroy()

    def show_login() -> None:
        clear_window()
        LoginWindow(root, on_authenticated=show_main)

    def show_main(user: AuthenticatedUser) -> None:
        try:
            database = Database.from_env()
        except (RuntimeError, ValueError) as error:
            messagebox.showerror("Configuración de PostgreSQL", str(error), parent=root)
            show_login()
            return
        clear_window()
        MainWindow(
            root,
            database=database,
            user=user,
            on_logout=show_login,
        )

    show_login()
    root.mainloop()


if __name__ == "__main__":
    run()
