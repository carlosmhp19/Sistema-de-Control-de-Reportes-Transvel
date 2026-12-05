"""Persistencia de autenticacion, usuarios y asignaciones de rol."""

from datetime import datetime
from typing import Any

from mantenimiento.db.connection import Database
from mantenimiento.domain.auth import (
    ADMIN_ROLE,
    INITIAL_ADMIN_CEDULA,
    AuthenticatedUser,
)
from mantenimiento.services.passwords import hash_password, verify_password

MAX_LOGIN_ATTEMPTS = 5
LOCK_MINUTES = 15
_DUMMY_HASH = hash_password("invalid-login-timing-placeholder")


class AuthenticationError(ValueError):
    """Credenciales, rol solicitado o estado de cuenta no validos."""


class AuthRepository:
    """Ejecuta consultas parametrizadas de login y ciclo de vida de cuentas."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def is_first_run(self) -> bool:
        """Indica si no hay ninguna cuenta de administrador activa."""
        with self._database.connection() as connection:
            row = connection.execute(
                """
                SELECT NOT EXISTS (
                    SELECT 1
                    FROM usuarios_roles AS ur
                    JOIN usuarios AS u ON u.id = ur.usuario_id
                    JOIN roles AS r ON r.id = ur.rol_id
                    WHERE r.codigo = %s
                      AND ur.revocado_en IS NULL
                      AND u.activo = true
                ) AS requiere_configuracion
                """,
                (ADMIN_ROLE,),
            ).fetchone()
        return bool(row and row["requiere_configuracion"])

    def create_initial_admin(
        self, *, username: str, password: str, first_name: str, last_name: str
    ) -> None:
        """Crea el primer administrador reservado, en una sola transaccion."""
        password_hash = hash_password(password)
        with self._database.connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (28779488,))
            admin_exists = connection.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM usuarios_roles AS ur
                    JOIN roles AS r ON r.id = ur.rol_id
                    WHERE r.codigo = %s AND ur.revocado_en IS NULL
                ) AS existe
                """,
                (ADMIN_ROLE,),
            ).fetchone()
            if admin_exists and admin_exists["existe"]:
                raise AuthenticationError(
                    "El administrador inicial ya fue configurado."
                )
            duplicate = connection.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM usuarios
                    WHERE lower(nombre_usuario) = lower(%s) OR cedula = %s
                ) AS existe
                """,
                (username, INITIAL_ADMIN_CEDULA),
            ).fetchone()
            if duplicate and duplicate["existe"]:
                raise AuthenticationError(
                    "El usuario o la cédula reservada ya está registrada."
                )
            user = connection.execute(
                """
                INSERT INTO usuarios (
                    nombre_usuario,
                    cedula,
                    contrasena_hash,
                    nombres,
                    apellidos
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    username,
                    INITIAL_ADMIN_CEDULA,
                    password_hash,
                    first_name,
                    last_name,
                ),
            ).fetchone()
            if user is None:
                raise RuntimeError("PostgreSQL no devolvió el administrador creado.")
            role = connection.execute(
                "SELECT id FROM roles WHERE codigo = %s",
                (ADMIN_ROLE,),
            ).fetchone()
            if role is None:
                raise RuntimeError(
                    "No existe el catálogo de roles. Instala schema_transvel.sql."
                )
            connection.execute(
                """
                INSERT INTO usuarios_roles (usuario_id, rol_id)
                VALUES (%s, %s)
                """,
                (user["id"], role["id"]),
            )

    def authenticate(
        self, username: str, password: str, requested_role: str
    ) -> AuthenticatedUser:
        """Verifica contrasena, rol activo, cuenta y bloqueo en PostgreSQL."""
        success: AuthenticatedUser | None = None
        failure_message: str | None = None
        with self._database.connection() as connection:
            row = connection.execute(
                """
                SELECT
                    u.id,
                    u.nombre_usuario,
                    u.cedula,
                    u.contrasena_hash,
                    u.nombres,
                    u.apellidos,
                    u.departamento,
                    u.activo,
                    u.intentos_fallidos_login,
                    u.bloqueado_hasta,
                    r.codigo AS rol_codigo,
                    r.id AS rol_id
                FROM usuarios AS u
                JOIN usuarios_roles AS ur ON ur.usuario_id = u.id
                JOIN roles AS r ON r.id = ur.rol_id
                WHERE lower(u.nombre_usuario) = lower(%s)
                  AND r.codigo = %s
                  AND ur.revocado_en IS NULL
                LIMIT 1
                """,
                (username, requested_role),
            ).fetchone()

            if row is None:
                verify_password(password, _DUMMY_HASH)
                failure_message = "Usuario, contraseña o tipo de cuenta incorrectos."
            elif not row["activo"]:
                verify_password(password, row["contrasena_hash"])
                failure_message = "La cuenta está inactiva."
            elif _is_locked(row["bloqueado_hasta"]):
                verify_password(password, row["contrasena_hash"])
                failure_message = "La cuenta está temporalmente bloqueada."
            elif not verify_password(password, row["contrasena_hash"]):
                attempts = row["intentos_fallidos_login"] + 1
                connection.execute(
                    """
                    UPDATE usuarios
                    SET intentos_fallidos_login = %s,
                        bloqueado_hasta = CASE
                            WHEN %s >= %s THEN now() + (%s * interval '1 minute')
                            ELSE NULL
                        END
                    WHERE id = %s
                    """,
                    (
                        attempts,
                        attempts,
                        MAX_LOGIN_ATTEMPTS,
                        LOCK_MINUTES,
                        row["id"],
                    ),
                )
                failure_message = "Usuario, contraseña o tipo de cuenta incorrectos."
            else:
                connection.execute(
                    """
                    UPDATE usuarios
                    SET intentos_fallidos_login = 0,
                        bloqueado_hasta = NULL,
                        ultimo_acceso_en = now()
                    WHERE id = %s
                    """,
                    (row["id"],),
                )
                success = AuthenticatedUser(
                    id=row["id"],
                    username=row["nombre_usuario"],
                    cedula=row["cedula"],
                    first_name=row["nombres"],
                    last_name=row["apellidos"],
                    department=row["departamento"],
                    role=row["rol_codigo"],
                    role_id=row["rol_id"],
                )

        if success is None:
            raise AuthenticationError(
                failure_message or "No se pudo autenticar la cuenta."
            )
        return success

    def create_user(
        self,
        *,
        actor_id: int,
        actor_role: str,
        role: str,
        username: str,
        cedula: str,
        password: str,
        first_name: str,
        last_name: str,
        department: str,
    ) -> int:
        """Crea una cuenta; solo una cuenta admin activa puede usar este metodo."""
        if actor_role != ADMIN_ROLE:
            raise AuthenticationError(
                "Solo un administrador puede crear cuentas de usuario."
            )
        password_hash = hash_password(password)
        with self._database.connection() as connection:
            actor = connection.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM usuarios_roles AS ur
                    JOIN roles AS r ON r.id = ur.rol_id
                    JOIN usuarios AS u ON u.id = ur.usuario_id
                    WHERE ur.usuario_id = %s
                      AND r.codigo = %s
                      AND ur.revocado_en IS NULL
                      AND u.activo = true
                ) AS autorizado
                """,
                (actor_id, ADMIN_ROLE),
            ).fetchone()
            if not actor or not actor["autorizado"]:
                raise AuthenticationError("La sesión de administrador ya no es válida.")
            role_row = connection.execute(
                "SELECT id FROM roles WHERE codigo = %s",
                (role,),
            ).fetchone()
            if role_row is None:
                raise ValueError("El rol indicado no está disponible.")
            user = connection.execute(
                """
                INSERT INTO usuarios (
                    nombre_usuario,
                    cedula,
                    contrasena_hash,
                    nombres,
                    apellidos,
                    departamento,
                    creado_por_usuario_id,
                    actualizado_por_usuario_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    username,
                    cedula,
                    password_hash,
                    first_name,
                    last_name,
                    department,
                    actor_id,
                    actor_id,
                ),
            ).fetchone()
            if user is None:
                raise RuntimeError("PostgreSQL no devolvió el usuario creado.")
            connection.execute(
                """
                INSERT INTO usuarios_roles (
                    usuario_id, rol_id, asignado_por_usuario_id
                )
                VALUES (%s, %s, %s)
                """,
                (user["id"], role_row["id"], actor_id),
            )
        return user["id"]


def _is_locked(until: datetime | None) -> bool:
    if until is None:
        return False
    from datetime import timezone

    return until > datetime.now(timezone.utc)

