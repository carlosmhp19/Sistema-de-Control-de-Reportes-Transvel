"""Consultas PostgreSQL para empleados y dispositivos."""

from typing import Any

from mantenimiento.db.connection import Database

CatalogRow = dict[str, Any]


class CatalogRepository:
    """Persiste y consulta los catalogos usados por la interfaz."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def list_employees(self) -> list[CatalogRow]:
        """Lista empleados activos para seleccion en formularios."""
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT id, codigo_empleado, nombres, apellidos, departamento
                FROM empleados
                WHERE activo = true
                ORDER BY apellidos, nombres
                """
            ).fetchall()
        return list(rows)

    def create_employee(
        self,
        *,
        employee_code: str,
        first_name: str,
        last_name: str,
        department: str,
        email: str | None,
        phone: str | None,
    ) -> CatalogRow:
        """Registra un empleado y devuelve la fila creada."""
        with self._database.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO empleados (
                    codigo_empleado,
                    nombres,
                    apellidos,
                    departamento,
                    correo,
                    telefono
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, codigo_empleado, nombres, apellidos, departamento
                """,
                (employee_code, first_name, last_name, department, email, phone),
            ).fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL no devolvio el empleado creado.")
        return row

    def list_devices(self) -> list[CatalogRow]:
        """Lista dispositivos activos con el codigo de su empleado asignado."""
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    d.id,
                    d.codigo_inventario,
                    d.numero_serie,
                    d.tipo,
                    d.marca,
                    d.modelo,
                    d.empleado_asignado_id,
                    e.codigo_empleado AS empleado_codigo
                FROM dispositivos AS d
                LEFT JOIN empleados AS e ON e.id = d.empleado_asignado_id
                WHERE d.activo = true
                ORDER BY d.codigo_inventario
                """
            ).fetchall()
        return list(rows)

    def create_device(
        self,
        *,
        inventory_code: str,
        serial: str | None,
        device_type: str,
        brand: str | None,
        model: str | None,
        assigned_employee_id: int | None,
    ) -> CatalogRow:
        """Registra un dispositivo del inventario."""
        with self._database.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO dispositivos (
                    codigo_inventario,
                    numero_serie,
                    tipo,
                    marca,
                    modelo,
                    empleado_asignado_id
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING
                    id,
                    codigo_inventario,
                    numero_serie,
                    tipo,
                    marca,
                    modelo,
                    empleado_asignado_id
                """,
                (
                    inventory_code,
                    serial,
                    device_type,
                    brand,
                    model,
                    assigned_employee_id,
                ),
            ).fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL no devolvio el dispositivo creado.")
        return row

