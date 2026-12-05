"""Pruebas unitarias para la configuracion de base de datos."""

import os
import unittest
from unittest.mock import patch

from mantenimiento.config import DatabaseSettings


class DatabaseSettingsTests(unittest.TestCase):
    def test_reads_postgresql_url_from_environment(self) -> None:
        url = "postgresql://user:password@localhost:5432/mantenimiento"
        with patch.dict(os.environ, {"DATABASE_URL": url}):
            settings = DatabaseSettings.from_env()

        self.assertEqual(settings.database_url, url)

    def test_rejects_missing_url(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "DATABASE_URL"):
                DatabaseSettings.from_env()

    def test_rejects_url_without_database_name(self) -> None:
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "postgresql://user:password@localhost"},
        ):
            with self.assertRaisesRegex(ValueError, "nombre de la base de datos"):
                DatabaseSettings.from_env()

    def test_rejects_non_postgresql_scheme(self) -> None:
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "mysql://user:password@localhost/mantenimiento"},
        ):
            with self.assertRaisesRegex(ValueError, "postgresql"):
                DatabaseSettings.from_env()


if __name__ == "__main__":
    unittest.main()
