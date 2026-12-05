"""Pantalla inicial de autenticacion y alta controlada del primer administrador."""

import logging
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

import psycopg

from mantenimiento.db.connection import Database
from mantenimiento.domain.auth import (
    ADMIN_ROLE,
    INITIAL_ADMIN_CEDULA,
    NORMAL_ROLE,
    AuthenticatedUser,
)
from mantenimiento.repositories.auth_repository import (
    AuthRepository,
    AuthenticationError,
)
from mantenimiento.services.auth_service import AuthService

NAVY = "#0F2942"
NAVY_LIGHT = "#16324F"
GREEN = "#39A935"
GREEN_DARK = "#00623A"
WHITE = "#FFFFFF"
BACKGROUND = "#F5F7F9"
MUTED = "#65788A"
logger = logging.getLogger(__name__)


def build_auth_service() -> AuthService:
    return AuthService(AuthRepository(Database.from_env()))


class LoginWindow:
    """Login visual; el rol de la opcion se verifica contra PostgreSQL."""

    def __init__(
        self,
        root: tk.Tk,
        *,
        on_authenticated: Callable[[AuthenticatedUser], None],
    ) -> None:
        self.root = root
        self.on_authenticated = on_authenticated
        self.auth_service: AuthService | None = None
        self.database_error: str | None = None
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.role_var = tk.StringVar(value=ADMIN_ROLE)
        self.status_var = tk.StringVar(value="Conectando con la base de datos...")
        self.bootstrap_button: ttk.Button | None = None

        self.root.title("Acceso | TransVel · Departamento de Sistemas")
        self.root.geometry("1040x650")
        self.root.minsize(900, 600)
        self.root.configure(bg=BACKGROUND)
        self._configure_style()
        self._build_layout()
        self.root.after(150, self._check_database)

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background=WHITE)
        style.configure("TLabel", background=WHITE, foreground=NAVY)
        style.configure(
            "LoginTitle.TLabel",
            font=("Segoe UI", 23, "bold"),
            foreground=NAVY,
        )
        style.configure("Subtitle.TLabel", foreground=MUTED, font=("Segoe UI", 10))
        style.configure("TEntry", padding=(10, 9), fieldbackground=WHITE)
        style.configure(
            "Primary.TButton",
            background=GREEN,
            foreground=WHITE,
            padding=(14, 11),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("active", GREEN_DARK), ("disabled", "#A9C9B6")],
        )
        style.configure(
            "Quiet.TButton",
            background=WHITE,
            foreground=NAVY_LIGHT,
            padding=(9, 8),
        )
        style.map("Quiet.TButton", foreground=[("active", GREEN_DARK)])

    def _build_layout(self) -> None:
        shell = tk.Frame(self.root, bg=WHITE)
        shell.pack(fill="both", expand=True, padx=25, pady=25)
        brand = tk.Frame(shell, bg=NAVY, width=390)
        brand.pack(side="left", fill="both")
        brand.pack_propagate(False)

        tk.Frame(brand, bg=GREEN, height=6).pack(fill="x")
        brand_content = tk.Frame(brand, bg=NAVY, padx=34, pady=42)
        brand_content.pack(fill="both", expand=True)
        logo_path = _asset_path("transvel-logo.png")
        self.logo_image: tk.PhotoImage | None = None
        try:
            self.logo_image = tk.PhotoImage(file=str(logo_path))
            if self.logo_image.width() > 460:
                self.logo_image = self.logo_image.subsample(2, 2)
            tk.Label(brand_content, image=self.logo_image, bg=NAVY).pack(
                anchor="w", pady=(8, 34)
            )
        except tk.TclError:
            tk.Label(
                brand_content,
                text="TRANSVEL",
                bg=NAVY,
                fg=GREEN,
                font=("Segoe UI", 26, "bold"),
            ).pack(anchor="w", pady=(8, 34))
        tk.Label(
            brand_content,
            text="SISTEMA DE CONTROL\nDE REPORTES",
            bg=NAVY,
            fg=WHITE,
            justify="left",
            font=("Segoe UI", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            brand_content,
            text="Departamento de Sistemas\nLa Caramuca",
            bg=NAVY,
            fg="#C8D6E1",
            justify="left",
            font=("Segoe UI", 11),
        ).pack(anchor="w", pady=(12, 0))
        tk.Label(
            brand,
            text="TRANSVEL C.A.",
            bg=NAVY,
            fg="#A8BBCB",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=34, pady=(0, 27))

        content = tk.Frame(shell, bg=WHITE, padx=58, pady=44)
        content.pack(side="left", fill="both", expand=True)
        tk.Label(
            content,
            text="Bienvenido",
            bg=WHITE,
            fg=NAVY,
            font=("Segoe UI", 25, "bold"),
        ).pack(anchor="w")
        tk.Label(
            content,
            text="Inicia sesión con tu cuenta institucional.",
            bg=WHITE,
            fg=MUTED,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(5, 28))

        tk.Label(
            content,
            text="TIPO DE ACCESO",
            bg=WHITE,
            fg="#52697C",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 9))
        role_frame = tk.Frame(content, bg=WHITE)
        role_frame.pack(fill="x", pady=(0, 18))
        self._role_card(role_frame, "Administrador", ADMIN_ROLE, "Gestión del sistema")
        self._role_card(role_frame, "Usuario normal", NORMAL_ROLE, "Crear y consultar solicitudes")

        self._field(content, "Nombre de usuario", self.username_var)
        self._field(content, "Contraseña", self.password_var, show="•")
        self.password_entry.bind("<Return>", lambda _event: self._login())

        self.login_button = ttk.Button(
            content,
            text="Ingresar al sistema",
            style="Primary.TButton",
            command=self._login,
        )
        self.login_button.pack(fill="x", pady=(13, 11))
        self.status_label = tk.Label(
            content,
            textvariable=self.status_var,
            bg=WHITE,
            fg=MUTED,
            justify="left",
            wraplength=420,
            font=("Segoe UI", 9),
        )
        self.status_label.pack(anchor="w", pady=(2, 10))

        self.bootstrap_button = ttk.Button(
            content,
            text="Configuración inicial del administrador",
            style="Quiet.TButton",
            command=self._open_initial_admin,
            state="disabled",
        )
        self.bootstrap_button.pack(anchor="w", pady=(4, 0))
        tk.Label(
            content,
            text=f"Cédula inicial reservada: {INITIAL_ADMIN_CEDULA}",
            bg=WHITE,
            fg="#8594A1",
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(7, 0))

    def _role_card(
        self, parent: tk.Frame, label: str, role_code: str, description: str
    ) -> None:
        card = tk.Frame(
            parent,
            bg="#F8FAFC",
            highlightbackground="#DCE4EB",
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        card.pack(side="left", fill="both", expand=True, padx=(0, 8))
        ttk.Radiobutton(
            card,
            text=label,
            value=role_code,
            variable=self.role_var,
        ).pack(anchor="w")
        tk.Label(
            card,
            text=description,
            bg="#F8FAFC",
            fg=MUTED,
            font=("Segoe UI", 8),
        ).pack(anchor="w", padx=(22, 0))

    def _field(
        self,
        parent: tk.Frame,
        label: str,
        variable: tk.StringVar,
        *,
        show: str | None = None,
    ) -> None:
        tk.Label(
            parent,
            text=label,
            bg=WHITE,
            fg="#34495B",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 6))
        entry = ttk.Entry(parent, textvariable=variable, show=show)
        entry.pack(fill="x", pady=(0, 15))
        if show:
            self.password_entry = entry

    def _check_database(self) -> None:
        try:
            self.auth_service = build_auth_service()
            first_run = self.auth_service.is_first_run()
        except (OSError, RuntimeError, ValueError, psycopg.Error) as error:
            self.database_error = str(error)
            self.status_var.set(
                "No se pudo verificar PostgreSQL. Configura DATABASE_URL y ejecuta "
                "el instalador del esquema. Detalle: " + _short_error(error)
            )
            self.status_label.configure(fg="#A94442")
            self.bootstrap_button.configure(state="disabled")
            return
        self.database_error = None
        if first_run:
            self.status_var.set(
                "Base conectada y sin administrador. Crea la cuenta inicial antes de ingresar."
            )
            self.status_label.configure(fg=GREEN_DARK)
            self.bootstrap_button.configure(state="normal")
        else:
            self.status_var.set("Base de datos conectada.")
            self.status_label.configure(fg=GREEN_DARK)
            self.bootstrap_button.configure(state="disabled")

    def _login(self) -> None:
        try:
            auth_service = self.auth_service or build_auth_service()
            if auth_service.is_first_run():
                self.status_var.set("Configura primero la cuenta del administrador inicial.")
                self.status_label.configure(fg="#A94442")
                self.bootstrap_button.configure(state="normal")
                return
            user = auth_service.login(
                username=self.username_var.get(),
                password=self.password_var.get(),
                requested_role=self.role_var.get(),
            )
        except AuthenticationError as error:
            self.status_var.set(str(error))
            self.status_label.configure(fg="#A94442")
            self.password_var.set("")
            self.password_entry.focus_set()
            return
        except ValueError as error:
            self.status_var.set(str(error))
            self.status_label.configure(fg="#A94442")
            return
        except (OSError, RuntimeError, ValueError, psycopg.Error) as error:
            self.status_var.set(
                "No se pudo iniciar sesión. Revisa PostgreSQL y el esquema: "
                + _short_error(error)
            )
            self.status_label.configure(fg="#A94442")
            return
        self.on_authenticated(user)

    def _open_initial_admin(self) -> None:
        try:
            auth_service = self.auth_service or build_auth_service()
            if not auth_service.is_first_run():
                self.bootstrap_button.configure(state="disabled")
                messagebox.showinfo(
                    "Configuración completada",
                    "Ya existe una cuenta de administrador.",
                    parent=self.root,
                )
                return
        except (RuntimeError, ValueError, psycopg.Error) as error:
            messagebox.showerror(
                "No hay conexión",
                "No se pudo consultar la base. Revisa DATABASE_URL y el esquema.\n\n"
                + _short_error(error),
                parent=self.root,
            )
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Alta del administrador inicial")
        dialog.configure(bg=WHITE)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.geometry("440x510")
        dialog.resizable(False, False)
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - 440) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - 510) // 2
        dialog.geometry(f"+{max(x, 0)}+{max(y, 0)}")

        body = tk.Frame(dialog, bg=WHITE, padx=30, pady=25)
        body.pack(fill="both", expand=True)
        tk.Label(
            body,
            text="Crear administrador inicial",
            bg=WHITE,
            fg=NAVY,
            font=("Segoe UI", 17, "bold"),
        ).pack(anchor="w")
        tk.Label(
            body,
            text=f"La cédula reservada {INITIAL_ADMIN_CEDULA} se asignará a esta cuenta.",
            bg=WHITE,
            fg=MUTED,
            wraplength=365,
            justify="left",
        ).pack(anchor="w", pady=(6, 16))
        fields: dict[str, tk.StringVar] = {}
        for key, label in (
            ("username", "Nombre de usuario"),
            ("first_name", "Nombres"),
            ("last_name", "Apellidos"),
            ("password", "Contraseña (mínimo 12 caracteres)"),
            ("confirm", "Confirmar contraseña"),
        ):
            tk.Label(
                body, text=label, bg=WHITE, fg="#34495B", font=("Segoe UI", 9, "bold")
            ).pack(anchor="w", pady=(0, 4))
            variable = tk.StringVar()
            fields[key] = variable
            ttk.Entry(
                body,
                textvariable=variable,
                show="•" if key in {"password", "confirm"} else None,
            ).pack(fill="x", pady=(0, 10))

        def create() -> None:
            if fields["password"].get() != fields["confirm"].get():
                messagebox.showerror(
                    "Contraseñas distintas",
                    "Las contraseñas no coinciden.",
                    parent=dialog,
                )
                return
            try:
                auth_service.create_initial_admin(
                    username=fields["username"].get(),
                    password=fields["password"].get(),
                    first_name=fields["first_name"].get(),
                    last_name=fields["last_name"].get(),
                )
            except AuthenticationError as error:
                messagebox.showerror("No se pudo crear", str(error), parent=dialog)
                return
            except (ValueError, psycopg.Error) as error:
                logger.exception("No se pudo configurar el administrador inicial")
                messagebox.showerror(
                    "No se pudo crear",
                    _short_error(error),
                    parent=dialog,
                )
                return
            dialog.destroy()
            self._check_database()
            messagebox.showinfo(
                "Administrador creado",
                "La cuenta inicial quedó registrada. Ya puedes iniciar sesión.",
                parent=self.root,
            )

        ttk.Button(
            body,
            text="Crear cuenta inicial",
            style="Primary.TButton",
            command=create,
        ).pack(fill="x", pady=(4, 0))


def _asset_path(filename: str):
    from pathlib import Path
    import sys

    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    bundled = root / "src" / "mantenimiento" / "ui" / "assets" / filename
    if bundled.is_file():
        return bundled
    return Path(__file__).resolve().parent / "assets" / filename


def _short_error(error: Exception) -> str:
    text = str(error).strip()
    return text if len(text) <= 220 else text[:217] + "..."

