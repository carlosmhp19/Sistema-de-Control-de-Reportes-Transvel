"""Consultas PostgreSQL para los reportes de mantenimiento."""

from typing import Any

from mantenimiento.db.connection import Database
from mantenimiento.domain.report_status import ReportStatus

ReportRow = dict[str, Any]


class ReportNotFoundError(LookupError):
    """Se lanza cuando una operacion requiere un reporte que no existe."""


class ReportRepository:
    """Implementa persistencia de reportes usando consultas parametrizadas."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def create(
        self,
        *,
        employee_id: int,
        device_id: int,
        created_by_employee_id: int,
        description: str,
        assigned_technician_id: int | None = None,
    ) -> ReportRow:
        """Crea un reporte; PostgreSQL registra automaticamente su estado inicial."""
        query = """
            INSERT INTO reportes_mantenimiento (
                empleado_solicitante_id,
                dispositivo_id,
                tecnico_asignado_id,
                creado_por_empleado_id,
                actualizado_por_empleado_id,
                descripcion_problema
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING *
        """
        with self._database.connection() as connection:
            row = connection.execute(
                query,
                (
                    employee_id,
                    device_id,
                    assigned_technician_id,
                    created_by_employee_id,
                    created_by_employee_id,
                    description,
                ),
            ).fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL no devolvio el reporte recien creado.")
        return row

    def update_details(
        self,
        report_id: int,
        *,
        updated_by_employee_id: int,
        diagnosis: str | None,
        work_performed: str | None,
    ) -> ReportRow:
        """Actualiza diagnostico y trabajo; conserva auditoria de modificacion."""
        query = """
            UPDATE reportes_mantenimiento
            SET diagnostico = %s,
                trabajo_realizado = %s,
                actualizado_por_empleado_id = %s
            WHERE id = %s
            RETURNING *
        """
        with self._database.connection() as connection:
            row = connection.execute(
                query,
                (
                    diagnosis,
                    work_performed,
                    updated_by_employee_id,
                    report_id,
                ),
            ).fetchone()
        if row is None:
            raise ReportNotFoundError(f"No existe el reporte {report_id}.")
        return row

    def change_status(
        self,
        report_id: int,
        *,
        status: ReportStatus,
        updated_by_employee_id: int,
    ) -> ReportRow:
        """Cambia estado; el trigger SQL registra la transicion en la bitacora."""
        query = """
            UPDATE reportes_mantenimiento
            SET estado_codigo = %s,
                actualizado_por_empleado_id = %s
            WHERE id = %s
            RETURNING *
        """
        with self._database.connection() as connection:
            row = connection.execute(
                query,
                (status.value, updated_by_employee_id, report_id),
            ).fetchone()
        if row is None:
            raise ReportNotFoundError(f"No existe el reporte {report_id}.")
        return row

    def list_pending(self, *, limit: int, offset: int) -> list[ReportRow]:
        """Devuelve reportes pendientes con datos de solicitante y dispositivo."""
        query = """
            SELECT
                r.*,
                e.codigo_empleado AS solicitante_codigo,
                e.nombres AS solicitante_nombres,
                e.apellidos AS solicitante_apellidos,
                d.codigo_inventario AS dispositivo_codigo,
                d.tipo AS dispositivo_tipo,
                d.marca AS dispositivo_marca,
                d.modelo AS dispositivo_modelo
            FROM reportes_mantenimiento AS r
            JOIN empleados AS e ON e.id = r.empleado_solicitante_id
            JOIN dispositivos AS d ON d.id = r.dispositivo_id
            WHERE r.estado_codigo = %s
            ORDER BY r.creado_en ASC, r.id ASC
            LIMIT %s OFFSET %s
        """
        with self._database.connection() as connection:
            rows = connection.execute(
                query,
                (ReportStatus.PENDIENTE.value, limit, offset),
            ).fetchall()
        return list(rows)

    def list_filtered(
        self,
        *,
        status: ReportStatus | None,
        employee_id: int | None,
        serial: str | None,
        limit: int,
    ) -> list[ReportRow]:
        """Lista reportes con filtros opcionales de estado, empleado y equipo."""
        conditions: list[str] = []
        parameters: list[Any] = []
        if status is not None:
            conditions.append("r.estado_codigo = %s")
            parameters.append(status.value)
        if employee_id is not None:
            conditions.append("r.empleado_solicitante_id = %s")
            parameters.append(employee_id)
        if serial:
            conditions.append(
                "(d.numero_serie ILIKE %s OR d.codigo_inventario ILIKE %s)"
            )
            search_term = f"%{serial}%"
            parameters.extend((search_term, search_term))

        where_clause = (
            "WHERE " + " AND ".join(conditions) if conditions else ""
        )
        query = f"""
            SELECT
                r.*,
                e.codigo_empleado AS solicitante_codigo,
                e.nombres AS solicitante_nombres,
                e.apellidos AS solicitante_apellidos,
                d.codigo_inventario AS dispositivo_codigo,
                d.numero_serie AS dispositivo_serial,
                d.tipo AS dispositivo_tipo,
                d.marca AS dispositivo_marca,
                d.modelo AS dispositivo_modelo
            FROM reportes_mantenimiento AS r
            JOIN empleados AS e ON e.id = r.empleado_solicitante_id
            JOIN dispositivos AS d ON d.id = r.dispositivo_id
            {where_clause}
            ORDER BY r.creado_en DESC, r.id DESC
            LIMIT %s
        """
        parameters.append(limit)
        with self._database.connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return list(rows)

    def status_counts(self) -> dict[str, int]:
        """Cuenta reportes por estado para las tarjetas resumen del tablero."""
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT estado_codigo, count(*) AS cantidad
                FROM reportes_mantenimiento
                GROUP BY estado_codigo
                """
            ).fetchall()
        return {row["estado_codigo"]: row["cantidad"] for row in rows}

    def list_by_employee(
        self, employee_id: int, *, limit: int, offset: int
    ) -> list[ReportRow]:
        """Devuelve el historial de solicitudes de un empleado."""
        query = """
            SELECT *
            FROM reportes_mantenimiento
            WHERE empleado_solicitante_id = %s
            ORDER BY creado_en DESC, id DESC
            LIMIT %s OFFSET %s
        """
        with self._database.connection() as connection:
            rows = connection.execute(
                query, (employee_id, limit, offset)
            ).fetchall()
        return list(rows)

    def list_by_device(
        self, device_id: int, *, limit: int, offset: int
    ) -> list[ReportRow]:
        """Devuelve el historial de mantenimiento de un dispositivo."""
        query = """
            SELECT *
            FROM reportes_mantenimiento
            WHERE dispositivo_id = %s
            ORDER BY creado_en DESC, id DESC
            LIMIT %s OFFSET %s
        """
        with self._database.connection() as connection:
            rows = connection.execute(
                query, (device_id, limit, offset)
            ).fetchall()
        return list(rows)

    def list_status_history(self, report_id: int) -> list[ReportRow]:
        """Devuelve transiciones auditadas y el nombre de quien las hizo."""
        query = """
            SELECT
                h.id,
                h.reporte_id,
                h.estado_anterior_codigo,
                h.estado_nuevo_codigo,
                h.cambiado_por_empleado_id,
                h.cambiado_en,
                h.observacion,
                e.nombres AS actor_nombres,
                e.apellidos AS actor_apellidos
            FROM historial_estados_reporte AS h
            JOIN empleados AS e ON e.id = h.cambiado_por_empleado_id
            WHERE h.reporte_id = %s
            ORDER BY h.cambiado_en ASC, h.id ASC
        """
        with self._database.connection() as connection:
            report_exists = connection.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM reportes_mantenimiento
                    WHERE id = %s
                ) AS existe
                """,
                (report_id,),
            ).fetchone()
            if report_exists is None or not report_exists["existe"]:
                raise ReportNotFoundError(f"No existe el reporte {report_id}.")
            rows = connection.execute(query, (report_id,)).fetchall()
        return list(rows)

