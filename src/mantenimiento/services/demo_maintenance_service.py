"""Almacenamiento temporal de demostracion; no usa PostgreSQL ni persiste datos."""

from datetime import datetime, timezone
from typing import Any

from mantenimiento.domain.report_status import ReportStatus
from mantenimiento.repositories.report_repository import ReportNotFoundError


class DemoMaintenanceService:
    """Implementa los mismos casos de uso web con datos en memoria."""

    def __init__(self) -> None:
        self._employees: list[dict[str, Any]] = [
            {
                "id": 1,
                "codigo_empleado": "EMP-001",
                "nombres": "Ana",
                "apellidos": "Torres",
                "departamento": "Soporte TI",
            },
            {
                "id": 2,
                "codigo_empleado": "EMP-002",
                "nombres": "Luis",
                "apellidos": "Mendez",
                "departamento": "Administracion",
            },
        ]
        self._devices: list[dict[str, Any]] = [
            {
                "id": 1,
                "codigo_inventario": "EQ-001",
                "numero_serie": "SN-DEMO-001",
                "tipo": "Laptop",
                "marca": "Dell",
                "modelo": "Latitude",
                "empleado_asignado_id": 2,
            },
            {
                "id": 2,
                "codigo_inventario": "EQ-002",
                "numero_serie": "SN-DEMO-002",
                "tipo": "Impresora",
                "marca": "HP",
                "modelo": "LaserJet",
                "empleado_asignado_id": 1,
            },
        ]
        now = datetime.now(timezone.utc)
        self._reports: list[dict[str, Any]] = [
            self._make_report(
                report_id=1,
                employee_id=2,
                device_id=1,
                actor_id=1,
                description="El equipo se apaga durante el uso.",
                status=ReportStatus.PENDIENTE,
                created_at=now,
            ),
            self._make_report(
                report_id=2,
                employee_id=1,
                device_id=2,
                actor_id=1,
                description="Atasco recurrente de papel.",
                status=ReportStatus.REPARADO,
                created_at=now,
            ),
        ]
        self._next_employee_id = 3
        self._next_device_id = 3
        self._next_report_id = 3
        self._history: dict[int, list[dict[str, Any]]] = {
            report["id"]: [
                {
                    "estado_anterior_codigo": None,
                    "estado_nuevo_codigo": report["estado_codigo"],
                    "cambiado_por_empleado_id": report["creado_por_empleado_id"],
                    "cambiado_en": now,
                }
            ]
            for report in self._reports
        }

    def list_employees(self) -> list[dict[str, Any]]:
        return sorted(
            self._employees, key=lambda row: (row["apellidos"], row["nombres"])
        )

    def create_employee(
        self,
        *,
        employee_code: str,
        first_name: str,
        last_name: str,
        department: str,
        email: str | None = None,
        phone: str | None = None,
    ) -> dict[str, Any]:
        values = {
            "codigo_empleado": employee_code,
            "nombres": first_name,
            "apellidos": last_name,
            "departamento": department,
        }
        if any(not value or not value.strip() for value in values.values()):
            raise ValueError("Identificacion, nombres, apellidos y area son obligatorios.")
        if any(
            row["codigo_empleado"].casefold() == employee_code.strip().casefold()
            for row in self._employees
        ):
            raise ValueError("La identificacion de empleado ya existe en modo demo.")

        row = {
            "id": self._next_employee_id,
            "codigo_empleado": employee_code.strip(),
            "nombres": first_name.strip(),
            "apellidos": last_name.strip(),
            "departamento": department.strip(),
            "correo": _clean_optional(email),
            "telefono": _clean_optional(phone),
        }
        self._next_employee_id += 1
        self._employees.append(row)
        return row

    def list_devices(self) -> list[dict[str, Any]]:
        return sorted(self._devices, key=lambda row: row["codigo_inventario"])

    def create_device(
        self,
        *,
        inventory_code: str,
        serial: str | None,
        device_type: str,
        brand: str | None = None,
        model: str | None = None,
        assigned_employee_id: int | None = None,
    ) -> dict[str, Any]:
        if not inventory_code.strip() or not device_type.strip():
            raise ValueError("Codigo de inventario y tipo de equipo son obligatorios.")
        if any(
            row["codigo_inventario"].casefold()
            == inventory_code.strip().casefold()
            for row in self._devices
        ):
            raise ValueError("El codigo de inventario ya existe en modo demo.")
        if serial and any(
            row["numero_serie"]
            and row["numero_serie"].casefold() == serial.strip().casefold()
            for row in self._devices
        ):
            raise ValueError("El numero de serie ya existe en modo demo.")
        if assigned_employee_id is not None and not any(
            row["id"] == assigned_employee_id for row in self._employees
        ):
            raise ValueError("No existe el empleado asignado.")

        row = {
            "id": self._next_device_id,
            "codigo_inventario": inventory_code.strip(),
            "numero_serie": _clean_optional(serial),
            "tipo": device_type.strip(),
            "marca": _clean_optional(brand),
            "modelo": _clean_optional(model),
            "empleado_asignado_id": assigned_employee_id,
        }
        self._next_device_id += 1
        self._devices.append(row)
        return row

    def create_report(
        self,
        *,
        employee_id: int,
        device_id: int,
        created_by_employee_id: int,
        description: str,
        assigned_technician_id: int | None = None,
    ) -> dict[str, Any]:
        if not any(row["id"] == employee_id for row in self._employees):
            raise ValueError("No existe el empleado solicitante.")
        if not any(row["id"] == device_id for row in self._devices):
            raise ValueError("No existe el dispositivo.")
        if not any(row["id"] == created_by_employee_id for row in self._employees):
            raise ValueError("No existe el empleado que registra el reporte.")
        if assigned_technician_id is not None and not any(
            row["id"] == assigned_technician_id for row in self._employees
        ):
            raise ValueError("No existe el tecnico asignado.")
        if not description.strip():
            raise ValueError("La descripcion del problema es obligatoria.")

        now = datetime.now(timezone.utc)
        report = self._make_report(
            report_id=self._next_report_id,
            employee_id=employee_id,
            device_id=device_id,
            actor_id=created_by_employee_id,
            description=description.strip(),
            status=ReportStatus.PENDIENTE,
            created_at=now,
        )
        report["tecnico_asignado_id"] = assigned_technician_id
        self._next_report_id += 1
        self._reports.append(report)
        self._history[report["id"]] = [
            {
                "estado_anterior_codigo": None,
                "estado_nuevo_codigo": ReportStatus.PENDIENTE.value,
                "cambiado_por_empleado_id": created_by_employee_id,
                "cambiado_en": now,
            }
        ]
        return report

    def update_details(
        self,
        report_id: int,
        *,
        updated_by_employee_id: int,
        diagnosis: str | None,
        work_performed: str | None,
    ) -> dict[str, Any]:
        report = self._get_report(report_id)
        report["diagnostico"] = _clean_optional(diagnosis)
        report["trabajo_realizado"] = _clean_optional(work_performed)
        report["actualizado_por_empleado_id"] = updated_by_employee_id
        report["actualizado_en"] = datetime.now(timezone.utc)
        return report

    def change_status(
        self,
        report_id: int,
        *,
        status: ReportStatus | str,
        updated_by_employee_id: int,
    ) -> dict[str, Any]:
        report = self._get_report(report_id)
        try:
            new_status = ReportStatus(status)
        except ValueError as error:
            raise ValueError("Estado no permitido.") from error
        previous_status = report["estado_codigo"]
        report["estado_codigo"] = new_status.value
        report["actualizado_por_empleado_id"] = updated_by_employee_id
        report["actualizado_en"] = datetime.now(timezone.utc)
        if previous_status != new_status.value:
            self._history[report_id].append(
                {
                    "estado_anterior_codigo": previous_status,
                    "estado_nuevo_codigo": new_status.value,
                    "cambiado_por_empleado_id": updated_by_employee_id,
                    "cambiado_en": report["actualizado_en"],
                }
            )
        return report

    def list_reports(
        self,
        *,
        status: ReportStatus | str | None,
        employee_id: int | None,
        serial: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        normalized_status = ReportStatus(status) if status else None
        serial_filter = (serial or "").strip().casefold()
        filtered = []
        for report in self._reports:
            device = next(
                row for row in self._devices if row["id"] == report["dispositivo_id"]
            )
            if normalized_status and report["estado_codigo"] != normalized_status.value:
                continue
            if employee_id is not None and report["empleado_solicitante_id"] != employee_id:
                continue
            if serial_filter and not any(
                serial_value
                and serial_filter in serial_value.casefold()
                for serial_value in (
                    device["numero_serie"],
                    device["codigo_inventario"],
                )
            ):
                continue
            filtered.append(self._with_labels(report, device))
        return sorted(
            filtered,
            key=lambda row: (row["creado_en"], row["id"]),
            reverse=True,
        )[:limit]

    def status_counts(self) -> dict[str, int]:
        counts = {status.value: 0 for status in ReportStatus}
        for report in self._reports:
            counts[report["estado_codigo"]] += 1
        return counts

    def _make_report(
        self,
        *,
        report_id: int,
        employee_id: int,
        device_id: int,
        actor_id: int,
        description: str,
        status: ReportStatus,
        created_at: datetime,
    ) -> dict[str, Any]:
        return {
            "id": report_id,
            "empleado_solicitante_id": employee_id,
            "dispositivo_id": device_id,
            "tecnico_asignado_id": None,
            "creado_por_empleado_id": actor_id,
            "actualizado_por_empleado_id": actor_id,
            "estado_codigo": status.value,
            "descripcion_problema": description,
            "diagnostico": None,
            "trabajo_realizado": None,
            "creado_en": created_at,
            "actualizado_en": created_at,
        }

    def _get_report(self, report_id: int) -> dict[str, Any]:
        for report in self._reports:
            if report["id"] == report_id:
                return report
        raise ReportNotFoundError(f"No existe el reporte {report_id}.")

    def _with_labels(
        self, report: dict[str, Any], device: dict[str, Any]
    ) -> dict[str, Any]:
        employee = next(
            row
            for row in self._employees
            if row["id"] == report["empleado_solicitante_id"]
        )
        return {
            **report,
            "solicitante_codigo": employee["codigo_empleado"],
            "solicitante_nombres": employee["nombres"],
            "solicitante_apellidos": employee["apellidos"],
            "dispositivo_codigo": device["codigo_inventario"],
            "dispositivo_serial": device["numero_serie"],
            "dispositivo_tipo": device["tipo"],
            "dispositivo_marca": device["marca"],
            "dispositivo_modelo": device["modelo"],
        }


def _clean_optional(value: str | None) -> str | None:
    return value.strip() if value and value.strip() else None

