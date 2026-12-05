"""Fachada que expone a la interfaz los casos de uso del sistema."""

from mantenimiento.db.connection import Database
from mantenimiento.domain.report_status import ReportStatus
from mantenimiento.repositories.catalog_repository import (
    CatalogRepository,
    CatalogRow,
)
from mantenimiento.repositories.report_repository import ReportRepository, ReportRow
from mantenimiento.services.catalog_service import CatalogService
from mantenimiento.services.report_service import ReportService


class MaintenanceService:
    """Conecta los servicios de catalogo y reportes con PostgreSQL."""

    def __init__(self, database: Database) -> None:
        self._catalog = CatalogService(CatalogRepository(database))
        self._reports = ReportService(ReportRepository(database))

    def list_employees(self) -> list[CatalogRow]:
        return self._catalog.list_employees()

    def create_employee(
        self,
        *,
        employee_code: str,
        first_name: str,
        last_name: str,
        department: str,
        email: str | None = None,
        phone: str | None = None,
    ) -> CatalogRow:
        return self._catalog.create_employee(
            employee_code=employee_code,
            first_name=first_name,
            last_name=last_name,
            department=department,
            email=email,
            phone=phone,
        )

    def list_devices(self) -> list[CatalogRow]:
        return self._catalog.list_devices()

    def create_device(
        self,
        *,
        inventory_code: str,
        serial: str | None,
        device_type: str,
        brand: str | None = None,
        model: str | None = None,
        assigned_employee_id: int | None = None,
    ) -> CatalogRow:
        return self._catalog.create_device(
            inventory_code=inventory_code,
            serial=serial,
            device_type=device_type,
            brand=brand,
            model=model,
            assigned_employee_id=assigned_employee_id,
        )

    def create_report(
        self,
        *,
        employee_id: int,
        device_id: int,
        created_by_employee_id: int,
        description: str,
        assigned_technician_id: int | None = None,
    ) -> ReportRow:
        return self._reports.create_report(
            employee_id=employee_id,
            device_id=device_id,
            created_by_employee_id=created_by_employee_id,
            description=description,
            assigned_technician_id=assigned_technician_id,
        )

    def update_details(
        self,
        report_id: int,
        *,
        updated_by_employee_id: int,
        diagnosis: str | None,
        work_performed: str | None,
    ) -> ReportRow:
        return self._reports.update_details(
            report_id,
            updated_by_employee_id=updated_by_employee_id,
            diagnosis=diagnosis,
            work_performed=work_performed,
        )

    def change_status(
        self,
        report_id: int,
        *,
        status: ReportStatus | str,
        updated_by_employee_id: int,
    ) -> ReportRow:
        return self._reports.change_status(
            report_id,
            status=status,
            updated_by_employee_id=updated_by_employee_id,
        )

    def list_reports(
        self,
        *,
        status: ReportStatus | str | None,
        employee_id: int | None,
        serial: str | None,
        limit: int,
    ) -> list[ReportRow]:
        return self._reports.list_reports(
            status=status,
            employee_id=employee_id,
            serial=serial,
            limit=limit,
        )

    def status_counts(self) -> dict[str, int]:
        return self._reports.status_counts()

