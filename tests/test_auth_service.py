"""Pruebas de validacion de login y cuentas, sin servidor PostgreSQL."""

import unittest
from unittest.mock import Mock

from mantenimiento.domain.auth import ADMIN_ROLE, INITIAL_ADMIN_CEDULA, AuthenticatedUser
from mantenimiento.repositories.auth_repository import AuthenticationError
from mantenimiento.services.auth_service import AuthService
from mantenimiento.services.passwords import hash_password, verify_password


class PasswordHashTests(unittest.TestCase):
    def test_hash_is_salted_and_verifies_only_correct_password(self) -> None:
        first_hash = hash_password("Correct horse battery staple 92")
        second_hash = hash_password("Correct horse battery staple 92")

        self.assertNotEqual(first_hash, second_hash)
        self.assertTrue(verify_password("Correct horse battery staple 92", first_hash))
        self.assertFalse(verify_password("wrong password", first_hash))

    def test_rejects_malformed_password_hash(self) -> None:
        self.assertFalse(verify_password("anything", "not-a-valid-hash"))


class AuthServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = Mock()
        self.service = AuthService(self.repository)
        self.admin = AuthenticatedUser(
            id=1,
            username="sysadmin",
            cedula=INITIAL_ADMIN_CEDULA,
            first_name="Ingeniero",
            last_name="Sistemas",
            department="Sistemas",
            role=ADMIN_ROLE,
            role_id=1,
        )

    def test_initial_admin_always_uses_reserved_cedula(self) -> None:
        self.service.create_initial_admin(
            username="sysadmin",
            password="SecurePassword2026!",
            first_name="Ingeniero",
            last_name="Sistemas",
        )

        self.repository.create_initial_admin.assert_called_once_with(
            username="sysadmin",
            password="SecurePassword2026!",
            first_name="Ingeniero",
            last_name="Sistemas",
        )

    def test_rejects_non_eight_digit_cedula(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactamente 8 dígitos"):
            self.service.create_user(
                actor=self.admin,
                role="USUARIO_NORMAL",
                username="user.one",
                cedula="1234567",
                password="SecurePassword2026!",
                first_name="Ana",
                last_name="Rojas",
                department="Administración",
            )

        self.repository.create_user.assert_not_called()

    def test_rejects_reserved_cedula_for_new_users(self) -> None:
        with self.assertRaisesRegex(ValueError, "reservada"):
            self.service.create_user(
                actor=self.admin,
                role="ADMINISTRADOR",
                username="other.admin",
                cedula=INITIAL_ADMIN_CEDULA,
                password="SecurePassword2026!",
                first_name="Ana",
                last_name="Rojas",
                department="Sistemas",
            )

    def test_normal_user_cannot_create_accounts(self) -> None:
        normal_user = AuthenticatedUser(
            id=2,
            username="normal.user",
            cedula="12345678",
            first_name="Ana",
            last_name="Rojas",
            department="Finanzas",
            role="USUARIO_NORMAL",
            role_id=2,
        )
        with self.assertRaisesRegex(ValueError, "Solo un administrador"):
            self.service.create_user(
                actor=normal_user,
                role="USUARIO_NORMAL",
                username="another.user",
                cedula="87654321",
                password="SecurePassword2026!",
                first_name="Luis",
                last_name="Pérez",
                department="Finanzas",
            )
        self.repository.create_user.assert_not_called()

    def test_login_rejects_role_not_in_catalog(self) -> None:
        with self.assertRaisesRegex(ValueError, "Administrador o Usuario normal"):
            self.service.login(
                username="sysadmin",
                password="SecurePassword2026!",
                requested_role="TECNICO",
            )


if __name__ == "__main__":
    unittest.main()
