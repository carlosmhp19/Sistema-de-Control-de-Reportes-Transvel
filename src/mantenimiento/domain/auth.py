"""Tipos del contexto de autenticacion."""

from dataclasses import dataclass


ADMIN_ROLE = "ADMINISTRADOR"
NORMAL_ROLE = "USUARIO_NORMAL"
INITIAL_ADMIN_CEDULA = "28779488"


@dataclass(frozen=True)
class AuthenticatedUser:
    """Identidad y rol verificados desde PostgreSQL al iniciar sesion."""

    id: int
    username: str
    cedula: str
    first_name: str
    last_name: str
    department: str | None
    role: str
    role_id: int

