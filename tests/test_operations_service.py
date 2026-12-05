"""Pruebas de permisos y reglas para operaciones adicionales."""

import unittest
from unittest.mock import Mock

from mantenimiento.domain.auth import ADMIN_ROLE, NORMAL_ROLE, AuthenticatedUser
from mantenimiento.services.operations_service import OperationsService


class OperationsServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = Mock()
        self.service = OperationsService(self.repository)
        self.admin = AuthenticatedUser(
            id=1,
            username="sysadmin",
            cedula="28779488",
            first_name="Admin",
            last_name="TransVel",
            department="Sistemas",
            role=ADMIN_ROLE,
            role_id=1,
        )
        self.normal = AuthenticatedUser(
            id=2,
            username="normal.user",
            cedula="12345678",
            first_name="Ana",
            last_name="Rojas",
            department="Administración",
            role=NORMAL_ROLE,
            role_id=2,
        )

    def test_normal_user_cannot_create_correction(self) -> None:
        with self.assertRaisesRegex(PermissionError, "Administrador"):
            self.service.create_correction(
                actor=self.normal,
                values={
                    "type_code": "ERROR_USUARIO",
                    "asset_id": 1,
                    "involved_user_id": 2,
                    "title": "Caso",
                    "description": "Detalle",
                },
            )
        self.repository.create_correction.assert_not_called()

    def test_plan_requires_a_nonempty_checklist(self) -> None:
        with self.assertRaisesRegex(ValueError, "checklist"):
            self.service.create_maintenance_plan(
                actor=self.admin,
                values={
                    "name": "Limpieza",
                    "asset_id": 1,
                    "interval": 1,
                    "unit": "MES",
                    "next_date": "",
                },
                checklist=[" ", ""],
            )
        self.repository.create_maintenance_plan.assert_not_called()

    def test_regular_user_sees_only_published_articles(self) -> None:
        self.service.list_articles(actor=self.normal)

        self.repository.list_articles.assert_called_once_with(published_only=True)

    def test_admin_can_view_drafts(self) -> None:
        self.service.list_articles(actor=self.admin)

        self.repository.list_articles.assert_called_once_with(published_only=False)


if __name__ == "__main__":
    unittest.main()
