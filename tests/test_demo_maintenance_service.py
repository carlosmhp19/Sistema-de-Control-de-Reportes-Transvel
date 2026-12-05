"""Pruebas del flujo temporal de escritorio sin servidor PostgreSQL."""

import unittest

from mantenimiento.domain.report_status import ReportStatus
from mantenimiento.services.demo_maintenance_service import DemoMaintenanceService
from mantenimiento.ui.desktop import build_service


class DemoMaintenanceServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = DemoMaintenanceService()

    def test_build_service_selects_demo_only_when_requested(self) -> None:
        service = build_service("demo")

        self.assertIsInstance(service, DemoMaintenanceService)

    def test_catalog_report_status_and_serial_filter_flow(self) -> None:
        employee = self.service.create_employee(
            employee_code="EMP-003",
            first_name="Carla",
            last_name="Rojas",
            department="Finanzas",
        )
        device = self.service.create_device(
            inventory_code="EQ-003",
            serial="SN-003",
            device_type="Monitor",
            assigned_employee_id=employee["id"],
        )
        report = self.service.create_report(
            employee_id=employee["id"],
            device_id=device["id"],
            created_by_employee_id=employee["id"],
            description="Revisar imagen intermitente",
        )
        self.service.change_status(
            report["id"],
            status=ReportStatus.EN_REVISION,
            updated_by_employee_id=employee["id"],
        )

        filtered = self.service.list_reports(
            status="EN_REVISION",
            employee_id=employee["id"],
            serial="SN-003",
            limit=100,
        )

        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["id"], report["id"])
        self.assertEqual(
            self.service.status_counts()[ReportStatus.EN_REVISION.value], 1
        )

    def test_duplicate_inventory_code_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "ya existe"):
            self.service.create_device(
                inventory_code="EQ-001",
                serial="SN-NEW",
                device_type="Laptop",
            )


if __name__ == "__main__":
    unittest.main()
