"""Casos de uso de inventario y mesa de ayuda con control de roles."""

import re
from datetime import date
from typing import Any

from mantenimiento.domain.auth import ADMIN_ROLE, NORMAL_ROLE, AuthenticatedUser
from mantenimiento.domain.ticket import (
    PRIORITY_LABELS,
    STATUS_LABELS,
    TicketPriority,
    TicketStatus,
)
from mantenimiento.repositories.system_repository import SystemRepository, SystemRow

_INVENTORY_CODE_PATTERN = re.compile(r"^[A-Za-z0-9._/-]{2,60}$")


class AuthorizationError(PermissionError):
    """El rol autenticado no tiene permiso para esta operacion."""


class SystemService:
    """Valida reglas de negocio y autorización antes de ir a PostgreSQL."""

    def __init__(self, repository: SystemRepository) -> None:
        self._repository = repository

    def list_categories(self) -> list[SystemRow]:
        return self._repository.list_categories()

    def list_assets(
        self, *, actor: AuthenticatedUser, include_deleted: bool = False
    ) -> list[SystemRow]:
        if include_deleted:
            _require_admin(actor)
        return self._repository.list_assets(include_deleted=include_deleted)

    def list_users(self, *, actor: AuthenticatedUser) -> list[SystemRow]:
        _require_admin(actor)
        return self._repository.list_users()

    def create_asset(
        self, *, actor: AuthenticatedUser, values: dict[str, Any]
    ) -> int:
        _require_admin(actor)
        inventory_code = values.get("inventory_code", "").strip()
        if not _INVENTORY_CODE_PATTERN.fullmatch(inventory_code):
            raise ValueError("El código de inventario contiene caracteres inválidos.")
        for field in ("name", "device_type"):
            if not isinstance(values.get(field), str) or not values[field].strip():
                raise ValueError(f"{field} es obligatorio.")
        category_id = values.get("category_id")
        _positive_integer("category_id", category_id)
        serial = values.get("serial")
        if serial is not None and len(serial.strip()) > 120:
            raise ValueError("El serial no puede superar 120 caracteres.")
        acquired = values.get("acquired_on")
        if acquired:
            try:
                date.fromisoformat(acquired)
            except ValueError as error:
                raise ValueError("La fecha de adquisición debe ser AAAA-MM-DD.") from error
        clean_values = {
            **values,
            "inventory_code": inventory_code,
            "name": values["name"].strip(),
            "device_type": values["device_type"].strip(),
            "serial": _optional_text(serial),
            "manufacturer": _optional_text(values.get("manufacturer")),
            "model": _optional_text(values.get("model")),
            "department": _optional_text(values.get("department")),
            "office": _optional_text(values.get("office")),
            "supplier": _optional_text(values.get("supplier")),
            "description": _optional_text(values.get("description")),
            "acquired_on": acquired or None,
        }
        return self._repository.create_asset(actor=actor, values=clean_values)

    def create_ticket(
        self,
        *,
        actor: AuthenticatedUser,
        asset_id: int | None,
        title: str,
        description: str,
        category: str | None = None,
        priority: str = "MEDIA",
        requester_id: int | None = None,
        department: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> int:
        if asset_id is not None:
            _positive_integer("asset_id", asset_id)
        if not isinstance(title, str) or not title.strip():
            raise ValueError("El asunto de la solicitud es obligatorio.")
        if len(title.strip()) > 180:
            raise ValueError("El asunto no puede superar 180 caracteres.")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Describe el problema o tarea que solicitas.")
        try:
            normalized_priority = TicketPriority(priority)
        except ValueError as error:
            raise ValueError("Selecciona una prioridad válida.") from error

        if actor.role == NORMAL_ROLE:
            requester_id = actor.id
            normalized_priority = TicketPriority.MEDIA
            department = department or actor.department
        elif actor.role == ADMIN_ROLE:
            if requester_id is not None:
                _positive_integer("requester_id", requester_id)
        else:
            raise AuthorizationError("Rol no autorizado para crear solicitudes.")

        return self._repository.create_ticket(
            actor=actor,
            asset_id=asset_id,
            title=title.strip(),
            description=description.strip(),
            category=_optional_text(category),
            priority=normalized_priority,
            requester_id=requester_id,
            department=_optional_text(department),
            attachments=attachments,
        )

    def list_ticket_attachments(
        self, *, actor: AuthenticatedUser, ticket_id: int
    ) -> list[SystemRow]:
        _positive_integer("ticket_id", ticket_id)
        return self._repository.list_ticket_attachments(
            actor=actor, ticket_id=ticket_id
        )

    def list_tickets(
        self,
        *,
        actor: AuthenticatedUser,
        status: str | None = None,
        include_deleted: bool = False,
    ) -> list[SystemRow]:
        if include_deleted:
            _require_admin(actor)
        if status and status not in STATUS_LABELS:
            raise ValueError("El estado seleccionado no es válido.")
        return self._repository.list_tickets(
            actor=actor, status=status, include_deleted=include_deleted
        )

    def update_ticket(
        self,
        *,
        actor: AuthenticatedUser,
        ticket_id: int,
        status: str,
        solution: str | None,
        assigned_admin_id: int | None,
    ) -> None:
        _require_admin(actor)
        _positive_integer("ticket_id", ticket_id)
        try:
            normalized_status = TicketStatus(status)
        except ValueError as error:
            raise ValueError("El estado seleccionado no es válido.") from error
        normalized_solution = _optional_text(solution)
        if normalized_status in {TicketStatus.RESUELTO, TicketStatus.CERRADO}:
            if normalized_solution is None:
                raise ValueError("Registra la solución antes de resolver o cerrar.")
        if assigned_admin_id is not None:
            _positive_integer("assigned_admin_id", assigned_admin_id)
        self._repository.update_ticket(
            actor=actor,
            ticket_id=ticket_id,
            status=normalized_status,
            solution=normalized_solution,
            assigned_admin_id=assigned_admin_id,
        )

    def rate_ticket(
        self,
        *,
        actor: AuthenticatedUser,
        ticket_id: int,
        rating: int,
        comment: str | None,
    ) -> None:
        if actor.role != NORMAL_ROLE:
            raise AuthorizationError("Solo el usuario solicitante puede calificar.")
        _positive_integer("ticket_id", ticket_id)
        if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
            raise ValueError("La calificación debe ser un número entre 1 y 5.")
        normalized_comment = _optional_text(comment)
        self._repository.rate_ticket(
            actor=actor,
            ticket_id=ticket_id,
            rating=rating,
            comment=normalized_comment,
        )

    def list_ticket_history(
        self, *, actor: AuthenticatedUser, ticket_id: int
    ) -> list[SystemRow]:
        _require_admin(actor)
        _positive_integer("ticket_id", ticket_id)
        return self._repository.list_ticket_history(ticket_id)

    def soft_delete_ticket(
        self, *, actor: AuthenticatedUser, ticket_id: int, reason: str
    ) -> None:
        _positive_integer("ticket_id", ticket_id)
        if actor.role not in {ADMIN_ROLE, NORMAL_ROLE}:
            raise AuthorizationError("Rol no autorizado para eliminar solicitudes.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Indica el motivo de la eliminación.")
        self._repository.soft_delete(
            actor=actor,
            entity="TICKET",
            record_id=ticket_id,
            reason=reason.strip(),
        )

    def delete_record(
        self,
        *,
        actor: AuthenticatedUser,
        entity: str,
        record_id: int,
        reason: str,
        restore: bool = False,
    ) -> None:
        _require_admin(actor)
        _positive_integer("record_id", record_id)
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Indica el motivo de la eliminación.")
        if entity == "USUARIO" and record_id == actor.id and not restore:
            raise ValueError("No puedes desactivar tu propia cuenta.")
        self._repository.soft_delete(
            actor=actor,
            entity=entity,
            record_id=record_id,
            reason=reason.strip(),
            restore=restore,
        )

    def dashboard_metrics(self, *, actor: AuthenticatedUser) -> dict[str, Any]:
        _require_admin(actor)
        return self._repository.dashboard_metrics()


def _require_admin(actor: AuthenticatedUser) -> None:
    if actor.role != ADMIN_ROLE:
        raise AuthorizationError("Esta operación requiere el rol Administrador.")


def _positive_integer(name: str, value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} debe ser un entero positivo.")


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("El valor debe ser texto.")
    normalized = value.strip()
    return normalized or None

