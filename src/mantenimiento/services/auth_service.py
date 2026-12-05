"""Validacion de alta y autenticacion de usuarios."""

import re

from mantenimiento.domain.auth import (
    ADMIN_ROLE,
    INITIAL_ADMIN_CEDULA,
    NORMAL_ROLE,
    AuthenticatedUser,
)
from mantenimiento.repositories.auth_repository import AuthRepository

_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,60}$")
_CEDULA_PATTERN = re.compile(r"^[0-9]{8}$")
MIN_PASSWORD_LENGTH = 12
MAX_NAME_LENGTH = 100
MAX_DEPARTMENT_LENGTH = 120


class AuthService:
    """Valida reglas de identidad y delega persistencia segura al repositorio."""

    def __init__(self, repository: AuthRepository) -> None:
        self._repository = repository

    def is_first_run(self) -> bool:
        return self._repository.is_first_run()

    def create_initial_admin(
        self, *, username: str, password: str, first_name: str, last_name: str
    ) -> None:
        _validate_username(username)
        _validate_password(password)
        _validate_person_name("first_name", first_name)
        _validate_person_name("last_name", last_name)
        self._repository.create_initial_admin(
            username=username.strip(),
            password=password,
            first_name=first_name.strip(),
            last_name=last_name.strip(),
        )

    def login(
        self, *, username: str, password: str, requested_role: str
    ) -> AuthenticatedUser:
        _validate_username(username)
        if requested_role not in {ADMIN_ROLE, NORMAL_ROLE}:
            raise ValueError("Selecciona Administrador o Usuario normal.")
        if not password:
            raise ValueError("Escribe tu contraseña.")
        return self._repository.authenticate(
            username.strip(), password, requested_role
        )

    def create_user(
        self,
        *,
        actor: AuthenticatedUser,
        role: str,
        username: str,
        cedula: str,
        password: str,
        first_name: str,
        last_name: str,
        department: str,
    ) -> int:
        if actor.role != ADMIN_ROLE:
            raise ValueError("Solo un administrador puede crear cuentas.")
        if role not in {ADMIN_ROLE, NORMAL_ROLE}:
            raise ValueError("El rol solicitado no está permitido.")
        _validate_username(username)
        _validate_cedula(cedula)
        _validate_password(password)
        _validate_person_name("first_name", first_name)
        _validate_person_name("last_name", last_name)
        _validate_person_name(
            "department", department, max_length=MAX_DEPARTMENT_LENGTH
        )
        if cedula.strip() == INITIAL_ADMIN_CEDULA:
            raise ValueError("La cédula 28779488 está reservada al administrador inicial.")
        return self._repository.create_user(
            actor_id=actor.id,
            actor_role=actor.role,
            role=role,
            username=username.strip(),
            cedula=cedula.strip(),
            password=password,
            first_name=first_name.strip(),
            last_name=last_name.strip(),
            department=department.strip(),
        )


def _validate_username(username: str) -> None:
    if not isinstance(username, str) or not _USERNAME_PATTERN.fullmatch(username.strip()):
        raise ValueError(
            "El usuario debe tener entre 3 y 60 caracteres: letras, números, punto, guion o guion bajo."
        )


def _validate_cedula(cedula: str) -> None:
    if not isinstance(cedula, str) or not _CEDULA_PATTERN.fullmatch(cedula.strip()):
        raise ValueError("La cédula debe contener exactamente 8 dígitos.")


def _validate_password(password: str) -> None:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres."
        )
    if len(password) > 128:
        raise ValueError("La contraseña no puede superar 128 caracteres.")


def _validate_person_name(
    field: str, value: str, *, max_length: int = MAX_NAME_LENGTH
) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} es obligatorio.")
    if len(value.strip()) > max_length:
        raise ValueError(f"{field} no puede superar {max_length} caracteres.")

