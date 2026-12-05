"""Instalador explicito del esquema TransVel en una base PostgreSQL vacia."""

import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from mantenimiento.config import DatabaseSettings


def schema_file() -> Path:
    """Localiza el esquema en el repositorio o en el paquete PyInstaller."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        bundled = Path(bundle_root) / "database" / "schema_transvel.sql"
        if bundled.is_file():
            return bundled
    return Path(__file__).resolve().parents[3] / "database" / "schema_transvel.sql"


def initialize_database() -> None:
    """Aplica el esquema una vez y se niega a sobrescribir una base existente."""
    settings = DatabaseSettings.from_env()
    sql_file = schema_file()
    if not sql_file.is_file():
        raise FileNotFoundError(f"No se encontró el esquema SQL: {sql_file}")
    sql_script = sql_file.read_text(encoding="utf-8")

    with psycopg.connect(
        settings.database_url,
        autocommit=True,
        connect_timeout=5,
        row_factory=dict_row,
    ) as connection:
        existing = connection.execute(
            """
            SELECT
                to_regclass('public.usuarios') AS usuarios,
                to_regclass('public.roles') AS roles,
                to_regclass('public.tickets') AS tickets
            """
        ).fetchone()
        if existing and any(existing.values()):
            raise RuntimeError(
                "La base ya contiene tablas del sistema. No se modificó; "
                "usa una base nueva para instalar el esquema inicial."
            )
        connection.execute(sql_script, prepare=False)
        installed = connection.execute(
            """
            SELECT count(*) AS cantidad
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_type = 'BASE TABLE'
            """
        ).fetchone()
    print(
        f"Esquema TransVel instalado correctamente "
        f"({installed['cantidad']} tablas base)."
    )
    print("No se crearon cuentas, activos ni tickets de demostración.")


def main() -> int:
    try:
        initialize_database()
    except (OSError, RuntimeError, ValueError, psycopg.Error) as error:
        print(f"No se pudo instalar el esquema: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
