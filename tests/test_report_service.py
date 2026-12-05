"""Pruebas unitarias de validacion en los casos de uso de reportes."""

import unittest
from unittest.mock import Mock

from mantenimiento.domain.report_status import ReportStatus
from mantenimiento.services.report_service import ReportService


class ReportServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = Mock()
        self.service = ReportService(self.repository)

    def test_create_trims_description_and_delegates_to_repository(self) -> None:
        self.repository.create.return_value = {"id": 7}

        report = self.service.create_report(
            employee_id=1,
            device_id=2,
            created_by_employee_id=3,
            description="  No enciende  ",
        )

        self.assertEqual(report, {"id": 7})
        self.repository.create.assert_called_once_with(
            employee_id=1,
            device_id=2,
            created_by_employee_id=3,
            description="No enciende",
            assigned_technician_id=None,
        )

    def test_rejects_empty_description_before_database_access(self) -> None:
        with self.assertRaisesRegex(ValueError, "description"):
            self.service.create_report(
                employee_id=1,
                device_id=2,
                created_by_employee_id=3,
                description="  ",
            )

        self.repository.create.assert_not_called()

    def test_rejects_unknown_status_before_database_access(self) -> None:
        with self.assertRaisesRegex(ValueError, "Estado no permitido"):
            self.service.change_status(
                7,
                status="CANCELADO",
                updated_by_employee_id=3,
            )

        self.repository.change_status.assert_not_called()

    def test_converts_valid_status_to_domain_enum(self) -> None:
        self.repository.change_status.return_value = {"id": 7}

        self.service.change_status(
            7,
            status="REPARADO",
            updated_by_employee_id=3,
        )

        self.repository.change_status.assert_called_once_with(
            7,
            status=ReportStatus.REPARADO,
            updated_by_employee_id=3,
        )

    def test_rejects_pagination_outside_supported_range(self) -> None:
        with self.assertRaisesRegex(ValueError, "limit debe estar"):
            self.service.list_pending(limit=501)
        self.repository.list_pending.assert_not_called()

    def test_rejects_non_positive_employee_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "entero positivo"):
            self.service.list_by_employee(0)
        self.repository.list_by_employee.assert_not_called()


if __name__ == "__main__":
    unittest.main()
