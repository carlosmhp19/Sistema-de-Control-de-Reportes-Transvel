"""Validacion y casos de uso para reportes de mantenimiento."""

from mantenimiento.domain.report_status import ReportStatus
from mantenimiento.repositories.report_repository import ReportRepository, ReportRow

DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 500


class ReportService:
    """Coordina reglas de entrada y persistencia de reportes."""

    def __init__(self, repository: ReportRepository) -> None:
        self._repository = repository

    def create_report(
        self,
        *,
        employee_id: int,
        device_id: int,
        created_by_employee_id: int,
        description: str,
        assigned_technician_id: int | None = None,
    ) -> ReportRow:
        """Valida datos minimos y crea el reporte en estado Pendiente."""
        _require_positive_id("employee_id", employee_id)
        _require_positive_id("device_id", device_id)
        _require_positive_id("created_by_employee_id", created_by_employee_id)
        if assigned_technician_id is not None:
            _require_positive_id("assigned_technician_id", assigned_technician_id)
        description = _require_text("description", description)

        return self._repository.create(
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
        """Actualiza diagnostico y trabajo realizado, registrando al responsable."""
        _require_positive_id("report_id", report_id)
        _require_positive_id("updated_by_employee_id", updated_by_employee_id)
        return self._repository.update_details(
            report_id,
            updated_by_employee_id=updated_by_employee_id,
            diagnosis=_normalize_optional_text("diagnosis", diagnosis),
            work_performed=_normalize_optional_text(
                "work_performed", work_performed
            ),
        )

    def change_status(
        self,
        report_id: int,
        *,
        status: ReportStatus | str,
        updated_by_employee_id: int,
    ) -> ReportRow:
        """Cambia a un estado conocido; el repositorio activa la bitacora SQL."""
        _require_positive_id("report_id", report_id)
        _require_positive_id("updated_by_employee_id", updated_by_employee_id)
        try:
            normalized_status = ReportStatus(status)
        except ValueError as error:
            allowed = ", ".join(item.value for item in ReportStatus)
            raise ValueError(f"Estado no permitido. Use uno de: {allowed}.") from error

        return self._repository.change_status(
            report_id,
            status=normalized_status,
            updated_by_employee_id=updated_by_employee_id,
        )

    def list_pending(
        self, *, limit: int = DEFAULT_PAGE_SIZE, offset: int = 0
    ) -> list[ReportRow]:
        """Lista pendientes desde los mas antiguos, con paginacion acotada."""
        _validate_pagination(limit, offset)
        return self._repository.list_pending(limit=limit, offset=offset)

    def list_reports(
        self,
        *,
        status: ReportStatus | str | None = None,
        employee_id: int | None = None,
        serial: str | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
    ) -> list[ReportRow]:
        """Filtra reportes por estado, solicitante y serial/codigo de inventario."""
        _validate_limit(limit)
        normalized_status = _normalize_status(status)
        if employee_id is not None:
            _require_positive_id("employee_id", employee_id)
        normalized_serial = _normalize_optional_text("serial", serial)
        return self._repository.list_filtered(
            status=normalized_status,
            employee_id=employee_id,
            serial=normalized_serial,
            limit=limit,
        )

    def status_counts(self) -> dict[str, int]:
        """Devuelve los totales que alimentan el resumen del tablero."""
        return self._repository.status_counts()

    def list_by_employee(
        self,
        employee_id: int,
        *,
        limit: int = DEFAULT_PAGE_SIZE,
        offset: int = 0,
    ) -> list[ReportRow]:
        """Consulta reportes solicitados por un empleado."""
        _require_positive_id("employee_id", employee_id)
        _validate_pagination(limit, offset)
        return self._repository.list_by_employee(
            employee_id, limit=limit, offset=offset
        )

    def list_by_device(
        self,
        device_id: int,
        *,
        limit: int = DEFAULT_PAGE_SIZE,
        offset: int = 0,
    ) -> list[ReportRow]:
        """Consulta reportes asociados a un dispositivo."""
        _require_positive_id("device_id", device_id)
        _validate_pagination(limit, offset)
        return self._repository.list_by_device(device_id, limit=limit, offset=offset)

    def list_status_history(self, report_id: int) -> list[ReportRow]:
        """Consulta la bitacora completa de cambios de estado."""
        _require_positive_id("report_id", report_id)
        return self._repository.list_status_history(report_id)


def _require_positive_id(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} debe ser un entero positivo.")


def _require_text(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} no puede estar vacio.")
    return value.strip()


def _normalize_optional_text(name: str, value: str | None) -> str | None:
    if value is None:
        return None
    return _require_text(name, value)


def _validate_pagination(limit: int, offset: int) -> None:
    _validate_limit(limit)
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset debe ser un entero mayor o igual a cero.")


def _validate_limit(limit: int) -> None:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit debe ser un entero.")
    if limit < 1 or limit > MAX_PAGE_SIZE:
        raise ValueError(f"limit debe estar entre 1 y {MAX_PAGE_SIZE}.")


def _normalize_status(status: ReportStatus | str | None) -> ReportStatus | None:
    if status is None or status == "":
        return None
    try:
        return ReportStatus(status)
    except ValueError as error:
        allowed = ", ".join(item.value for item in ReportStatus)
        raise ValueError(f"Estado no permitido. Use uno de: {allowed}.") from error

