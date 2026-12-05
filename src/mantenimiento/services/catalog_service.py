"""Validacion y casos de uso para el directorio de empleados y equipos."""

from mantenimiento.repositories.catalog_repository import (
    CatalogRepository,
    CatalogRow,
)


class CatalogService:
    """Valida datos de empleados y dispositivos antes de persistirlos."""

    def __init__(self, repository: CatalogRepository) -> None:
        self._repository = repository

    def list_employees(self) -> list[CatalogRow]:
        return self._repository.list_employees()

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
        return self._repository.create_employee(
            employee_code=_required_text("employee_code", employee_code),
            first_name=_required_text("first_name", first_name),
            last_name=_required_text("last_name", last_name),
            department=_required_text("department", department),
            email=_optional_text("email", email),
            phone=_optional_text("phone", phone),
        )

    def list_devices(self) -> list[CatalogRow]:
        return self._repository.list_devices()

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
        if assigned_employee_id is not None:
            _require_positive_id("assigned_employee_id", assigned_employee_id)
        return self._repository.create_device(
            inventory_code=_required_text("inventory_code", inventory_code),
            serial=_optional_text("serial", serial),
            device_type=_required_text("device_type", device_type),
            brand=_optional_text("brand", brand),
            model=_optional_text("model", model),
            assigned_employee_id=assigned_employee_id,
        )


def _required_text(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} no puede estar vacio.")
    return value.strip()


def _optional_text(name: str, value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    return value.strip()


def _require_positive_id(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} debe ser un entero positivo.")

