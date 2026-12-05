"""Casos de uso y autorizacion de los modulos operativos adicionales."""

from datetime import date, datetime
from typing import Any

from mantenimiento.domain.auth import ADMIN_ROLE, AuthenticatedUser
from mantenimiento.repositories.operations_repository import (
    OperationRow,
    OperationsRepository,
)

CORRECTION_TYPES = {
    "ERROR_USUARIO",
    "AJUSTE_ADMINISTRATIVO",
    "CORRECCION_SISTEMA",
}
CORRECTION_STATES = {"REGISTRADA", "EN_REVISION", "COMPLETADA", "ANULADA"}
MAINTENANCE_UNITS = {"DIA", "SEMANA", "MES", "ANIO"}
MAINTENANCE_STATES = {"PROGRAMADO", "EN_PROCESO", "COMPLETADO", "CANCELADO"}


class OperationsService:
    """Valida datos y rol antes de persistir operaciones no relacionadas al ticket."""

    def __init__(self, repository: OperationsRepository) -> None:
        self._repository = repository

    def list_asset_history(
        self, *, actor: AuthenticatedUser, asset_id: int
    ) -> list[OperationRow]:
        _require_admin(actor)
        _positive_integer("asset_id", asset_id)
        return self._repository.list_asset_history(asset_id)

    def list_corrections(
        self, *, actor: AuthenticatedUser, include_deleted: bool = False
    ) -> list[OperationRow]:
        _require_admin(actor)
        return self._repository.list_corrections(include_deleted=include_deleted)

    def create_correction(
        self,
        *,
        actor: AuthenticatedUser,
        values: dict[str, Any],
        attachments: list[dict[str, Any]] | None = None,
    ) -> int:
        _require_admin(actor)
        type_code = values.get("type_code")
        if type_code not in CORRECTION_TYPES:
            raise ValueError("Selecciona un tipo de corrección válido.")
        _positive_integer("asset_id", values.get("asset_id"))
        _positive_integer("involved_user_id", values.get("involved_user_id"))
        title = _required_text("title", values.get("title"), maximum=180)
        description = _required_text("description", values.get("description"))
        stage_values: list[str] = []
        for attachment in attachments or []:
            stage = attachment.get("stage", "OTRA")
            if stage not in {"ANTES", "DESPUES", "OTRA"}:
                raise ValueError("La etapa de evidencia no es válida.")
            stage_values.append(stage)
        clean_attachments = [
            {**attachment, "stage": stage}
            for attachment, stage in zip(attachments or [], stage_values)
        ]
        return self._repository.create_correction(
            actor=actor,
            values={
                **values,
                "type_code": type_code,
                "title": title,
                "description": description,
                "action": _optional_text(values.get("action")),
                "result": _optional_text(values.get("result")),
            },
            attachments=clean_attachments,
        )

    def update_correction(
        self,
        *,
        actor: AuthenticatedUser,
        correction_id: int,
        state: str,
        action: str | None,
        result: str | None,
    ) -> None:
        _require_admin(actor)
        _positive_integer("correction_id", correction_id)
        if state not in CORRECTION_STATES:
            raise ValueError("El estado del caso no es válido.")
        self._repository.update_correction(
            actor=actor,
            correction_id=correction_id,
            state=state,
            action=_optional_text(action),
            result=_optional_text(result),
        )

    def list_correction_attachments(
        self, *, actor: AuthenticatedUser, correction_id: int
    ) -> list[OperationRow]:
        _require_admin(actor)
        _positive_integer("correction_id", correction_id)
        return self._repository.list_correction_attachments(correction_id)

    def create_maintenance_plan(
        self, *, actor: AuthenticatedUser, values: dict[str, Any], checklist: list[str]
    ) -> int:
        _require_admin(actor)
        _positive_integer("asset_id", values.get("asset_id"))
        name = _required_text("name", values.get("name"), maximum=160)
        interval = values.get("interval")
        _positive_integer("interval", interval)
        unit = values.get("unit")
        if unit not in MAINTENANCE_UNITS:
            raise ValueError("Selecciona una unidad de frecuencia válida.")
        next_date = values.get("next_date")
        if next_date:
            try:
                date.fromisoformat(next_date)
            except (TypeError, ValueError) as error:
                raise ValueError("La próxima ejecución debe tener formato AAAA-MM-DD.") from error
        clean_checklist = [
            item.strip() for item in checklist if isinstance(item, str) and item.strip()
        ]
        if not clean_checklist:
            raise ValueError("Agrega al menos un punto al checklist.")
        if any(len(item) > 300 for item in clean_checklist):
            raise ValueError("Cada punto del checklist admite hasta 300 caracteres.")
        return self._repository.create_maintenance_plan(
            actor=actor,
            values={
                **values,
                "name": name,
                "description": _optional_text(values.get("description")),
                "next_date": next_date or None,
            },
            checklist=clean_checklist,
        )

    def list_maintenance_plans(
        self, *, actor: AuthenticatedUser
    ) -> list[OperationRow]:
        _require_admin(actor)
        return self._repository.list_maintenance_plans()

    def list_maintenance_executions(
        self, *, actor: AuthenticatedUser
    ) -> list[OperationRow]:
        _require_admin(actor)
        return self._repository.list_maintenance_executions()

    def create_maintenance_execution(
        self, *, actor: AuthenticatedUser, plan_id: int, scheduled_at: str
    ) -> int:
        _require_admin(actor)
        _positive_integer("plan_id", plan_id)
        if not isinstance(scheduled_at, str) or not scheduled_at.strip():
            raise ValueError("Indica la fecha y hora programadas.")
        try:
            datetime.fromisoformat(scheduled_at)
        except ValueError as error:
            raise ValueError("La fecha/hora debe usar formato AAAA-MM-DD HH:MM.") from error
        return self._repository.create_maintenance_execution(
            actor=actor,
            plan_id=plan_id,
            scheduled_at=scheduled_at.replace(" ", "T"),
        )

    def list_checklist(
        self, *, actor: AuthenticatedUser, plan_id: int, execution_id: int | None
    ) -> list[OperationRow]:
        _require_admin(actor)
        _positive_integer("plan_id", plan_id)
        if execution_id is not None:
            _positive_integer("execution_id", execution_id)
        return self._repository.list_checklist(
            plan_id=plan_id, execution_id=execution_id
        )

    def save_checklist_result(
        self,
        *,
        actor: AuthenticatedUser,
        plan_id: int,
        execution_id: int,
        item_id: int,
        completed: bool,
        note: str | None,
    ) -> None:
        _require_admin(actor)
        for name, value in (
            ("plan_id", plan_id),
            ("execution_id", execution_id),
            ("item_id", item_id),
        ):
            _positive_integer(name, value)
        self._repository.save_checklist_result(
            actor=actor,
            plan_id=plan_id,
            execution_id=execution_id,
            item_id=item_id,
            completed=completed,
            note=_optional_text(note),
        )

    def update_maintenance_execution(
        self,
        *,
        actor: AuthenticatedUser,
        execution_id: int,
        state: str,
        notes: str | None,
    ) -> None:
        _require_admin(actor)
        _positive_integer("execution_id", execution_id)
        if state not in MAINTENANCE_STATES:
            raise ValueError("El estado de ejecución no es válido.")
        self._repository.update_maintenance_execution(
            actor=actor,
            execution_id=execution_id,
            state=state,
            notes=_optional_text(notes),
        )

    def list_notes(self, *, actor: AuthenticatedUser) -> list[OperationRow]:
        _require_admin(actor)
        return self._repository.list_notes()

    def create_note(
        self,
        *,
        actor: AuthenticatedUser,
        content: str,
        asset_id: int | None = None,
        ticket_id: int | None = None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> int:
        _require_admin(actor)
        text = _required_text("content", content)
        if asset_id is not None:
            _positive_integer("asset_id", asset_id)
        if ticket_id is not None:
            _positive_integer("ticket_id", ticket_id)
        return self._repository.create_note(
            actor=actor,
            content=text,
            asset_id=asset_id,
            ticket_id=ticket_id,
            attachments=attachments,
        )

    def list_note_attachments(
        self, *, actor: AuthenticatedUser, note_id: int
    ) -> list[OperationRow]:
        _require_admin(actor)
        _positive_integer("note_id", note_id)
        return self._repository.list_note_attachments(note_id)

    def list_articles(self, *, actor: AuthenticatedUser) -> list[OperationRow]:
        return self._repository.list_articles(published_only=actor.role != ADMIN_ROLE)

    def create_article(
        self,
        *,
        actor: AuthenticatedUser,
        title: str,
        summary: str | None,
        content: str,
        category: str | None,
        published: bool,
        attachments: list[dict[str, Any]] | None = None,
    ) -> int:
        _require_admin(actor)
        return self._repository.create_article(
            actor=actor,
            title=_required_text("title", title, maximum=200),
            summary=_optional_text(summary),
            content=_required_text("content", content),
            category=_optional_text(category),
            published=published,
            attachments=attachments,
        )

    def list_article_attachments(
        self, *, actor: AuthenticatedUser, article_id: int
    ) -> list[OperationRow]:
        _positive_integer("article_id", article_id)
        if actor.role not in {ADMIN_ROLE, "USUARIO_NORMAL"}:
            raise PermissionError("El rol no puede consultar esta base de conocimiento.")
        return self._repository.list_article_attachments(
            actor=actor, article_id=article_id
        )

    def monthly_metrics(self, *, actor: AuthenticatedUser) -> list[OperationRow]:
        _require_admin(actor)
        return self._repository.monthly_metrics()

    def recurrent_failures(self, *, actor: AuthenticatedUser) -> list[OperationRow]:
        _require_admin(actor)
        return self._repository.recurrent_failures()

    def asset_health(self, *, actor: AuthenticatedUser) -> list[OperationRow]:
        _require_admin(actor)
        return self._repository.asset_health()

    def record_export(
        self,
        *,
        actor: AuthenticatedUser,
        report_type: str,
        report_format: str,
        file_info: dict[str, Any],
        filters: dict[str, Any],
    ) -> int:
        _require_admin(actor)
        if report_type not in {"TICKETS", "INVENTARIO", "CORRECCIONES", "MANTENIMIENTO", "METRICAS"}:
            raise ValueError("El tipo de reporte no es válido.")
        if report_format not in {"PDF", "CSV", "XLSX"}:
            raise ValueError("El formato de reporte no es válido.")
        return self._repository.record_export(
            actor=actor,
            report_type=report_type,
            report_format=report_format,
            file_info=file_info,
            filters=filters,
        )


def _require_admin(actor: AuthenticatedUser) -> None:
    if actor.role != ADMIN_ROLE:
        raise PermissionError("Esta operación requiere el rol Administrador.")


def _positive_integer(name: str, value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} debe ser un entero positivo.")


def _required_text(name: str, value: Any, *, maximum: int | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} es obligatorio.")
    normalized = value.strip()
    if maximum is not None and len(normalized) > maximum:
        raise ValueError(f"{name} no puede superar {maximum} caracteres.")
    return normalized


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("El valor debe ser texto.")
    normalized = value.strip()
    return normalized or None
