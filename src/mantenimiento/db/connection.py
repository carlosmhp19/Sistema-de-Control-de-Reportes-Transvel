"""Gestion de conexiones y transacciones PostgreSQL."""

from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from mantenimiento.config import DatabaseSettings


class Database:
    """Provee conexiones PostgreSQL con cierre y transaccion controlados."""

    def __init__(self, settings: DatabaseSettings) -> None:
        self._settings = settings

    @classmethod
    def from_env(cls) -> "Database":
        """Construye el adaptador usando la configuracion del entorno."""
        return cls(DatabaseSettings.from_env())

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        """Abre una conexion; confirma o revierte la transaccion y la cierra."""
        with psycopg.connect(
            self._settings.database_url,
            row_factory=dict_row,
            connect_timeout=5,
        ) as connection:
            yield connection

    def check_connection(self) -> bool:
        """Comprueba conectividad ejecutando una consulta inocua."""
        with self.connection() as connection:
            row = connection.execute("SELECT 1 AS disponible").fetchone()
        return row is not None and row["disponible"] == 1

