"""Pruebas de permisos y reglas de negocio para las solicitudes TransVel."""

import unittest
from unittest.mock import Mock

from mantenimiento.domain.auth import ADMIN_ROLE, NORMAL_ROLE, AuthenticatedUser
from mantenimiento.services.system_service import AuthorizationError, SystemService


class SystemServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = Mock()
        self.service = SystemService(self.repository)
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
            username="user.one",
            cedula="12345678",
            first_name="Ana",
            last_name="Rojas",
            department="Administración",
            role=NORMAL_ROLE,
            role_id=2,
        )

    def test_normal_user_can_create_general_request_without_asset(self) -> None:
        self.service.create_ticket(
            actor=self.normal,
            asset_id=None,
            title="Solicitar instalación de software",
            description="Necesito apoyo con una herramienta aprobada.",
            priority="CRITICA",
            requester_id=1,
        )

        self.repository.create_ticket.assert_called_once_with(
            actor=self.normal,
            asset_id=None,
            title="Solicitar instalación de software",
            description="Necesito apoyo con una herramienta aprobada.",
            category=None,
            priority=unittest.mock.ANY,
            requester_id=2,
            department="Administración",
            attachments=None,
        )
        self.assertEqual(
            self.repository.create_ticket.call_args.kwargs["priority"].value,
            "MEDIA",
        )

    def test_normal_user_cannot_change_ticket_state(self) -> None:
        with self.assertRaises(AuthorizationError):
            self.service.update_ticket(
                actor=self.normal,
                ticket_id=5,
                status="CERRADO",
                solution="Resuelto",
                assigned_admin_id=None,
            )
        self.repository.update_ticket.assert_not_called()

    def test_normal_user_cannot_view_global_ticket_history(self) -> None:
        with self.assertRaises(AuthorizationError):
            self.service.list_ticket_history(actor=self.normal, ticket_id=5)
        self.repository.list_ticket_history.assert_not_called()

    def test_normal_user_can_rate_own_closed_ticket(self) -> None:
        self.service.rate_ticket(
            actor=self.normal,
            ticket_id=5,
            rating=4,
            comment="Buena atención.",
        )

        self.repository.rate_ticket.assert_called_once_with(
            actor=self.normal,
            ticket_id=5,
            rating=4,
            comment="Buena atención.",
        )

    def test_rejects_rating_outside_one_to_five(self) -> None:
        with self.assertRaisesRegex(ValueError, "entre 1 y 5"):
            self.service.rate_ticket(
                actor=self.normal,
                ticket_id=5,
                rating=6,
                comment=None,
            )
        self.repository.rate_ticket.assert_not_called()

    def test_admin_must_enter_solution_before_resolving(self) -> None:
        with self.assertRaisesRegex(ValueError, "solución"):
            self.service.update_ticket(
                actor=self.admin,
                ticket_id=5,
                status="RESUELTO",
                solution=" ",
                assigned_admin_id=None,
            )
        self.repository.update_ticket.assert_not_called()

    def test_normal_user_cannot_delete_assets(self) -> None:
        with self.assertRaises(AuthorizationError):
            self.service.delete_record(
                actor=self.normal,
                entity="ACTIVO",
                record_id=3,
                reason="No corresponde.",
            )
        self.repository.soft_delete.assert_not_called()


if __name__ == "__main__":
    unittest.main()
