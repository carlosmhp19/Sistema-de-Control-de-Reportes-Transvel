"""Configuracion de ejecucion de la aplicacion."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


def load_environment() -> None:
    """Carga el archivo de configuracion local sin sobrescribir variables del SO."""
    for config_path in _configuration_paths():
        if not config_path.is_file():
            continue
        for raw_line in config_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            name = name.strip()
            value = value.strip()
            if value.startswith(("'", '"')) and value.endswith(("'", '"')):
                value = value[1:-1]
            if name and name not in os.environ:
                os.environ[name] = value
        break


def _configuration_paths() -> list[Path]:
    explicit_path = os.environ.get("APP_CONFIG_FILE")
    if explicit_path:
        return [Path(explicit_path).expanduser()]

    app_data = os.environ.get("APPDATA")
    paths = [Path(app_data) / "TransVel" / ".env"] if app_data else []
    if getattr(sys, "frozen", False):
        paths.append(Path(sys.executable).resolve().parent / ".env")
    else:
        paths.append(Path(__file__).resolve().parents[2] / ".env")
    return paths


@dataclass(frozen=True)
class DatabaseSettings:
    """Parametros requeridos para conectar con PostgreSQL."""

    database_url: str

    @classmethod
    def from_env(cls) -> "DatabaseSettings":
        """Lee y valida DATABASE_URL; no almacena credenciales en el codigo."""
        load_environment()
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            raise RuntimeError(
                "Falta la variable de entorno DATABASE_URL con la URL de PostgreSQL."
            )

        parsed_url = urlsplit(database_url)
        if parsed_url.scheme not in {"postgres", "postgresql"}:
            raise ValueError(
                "DATABASE_URL debe usar el esquema 'postgresql://' o 'postgres://'."
            )
        if not parsed_url.hostname or not parsed_url.path.strip("/"):
            raise ValueError(
                "DATABASE_URL debe incluir el servidor y el nombre de la base de datos."
            )

        return cls(database_url=database_url)

