"""Persistencia de correcciones, mantenimiento, notas, conocimiento y analitica."""

import secrets
from typing import Any

from psycopg.types.json import Jsonb

from mantenimiento.db.connection import Database
from mantenimiento.domain.auth import AuthenticatedUser

OperationRow = dict[str, Any]


class OperationsRepository:
    """Agrupa consultas de modulos operativos fuera del flujo diario de tickets."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def list_asset_history(self, asset_id: int) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    h.id, h.tipo_evento, h.resumen, h.ocurrido_en,
                    u.nombre_usuario AS autor_usuario,
                    u.nombres AS autor_nombres,
                    u.apellidos AS autor_apellidos,
                    r.nombre AS autor_rol,
                    h.ticket_id, h.correccion_id, h.ejecucion_mantenimiento_id
                FROM historial_activos AS h
                JOIN usuarios AS u ON u.id = h.actor_usuario_id
                JOIN roles AS r ON r.id = h.actor_rol_id
                WHERE h.activo_id = %s
                ORDER BY h.ocurrido_en DESC, h.id DESC
                """,
                (asset_id,),
            ).fetchall()
        return list(rows)

    def list_corrections(self, *, include_deleted: bool = False) -> list[OperationRow]:
        deleted_filter = "" if include_deleted else """
            AND coalesce((
                SELECT e.accion FROM eventos_eliminacion AS e
                WHERE e.entidad = 'CORRECCION' AND e.registro_id = c.id
                ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
            ), '') <> 'ELIMINAR'
        """
        with self._database.connection() as connection:
            rows = connection.execute(
                f"""
                SELECT
                    c.id, c.numero_caso, c.tipo_codigo, tc.nombre AS tipo_nombre,
                    c.estado_codigo, c.activo_id, a.codigo_inventario, a.nombre AS activo,
                    c.usuario_involucrado_id,
                    u.nombres || ' ' || u.apellidos AS usuario_involucrado,
                    c.titulo, c.descripcion, c.accion_aplicada, c.resultado,
                    c.intervenido_en, c.creado_en,
                    coalesce((
                        SELECT e.accion FROM eventos_eliminacion AS e
                        WHERE e.entidad = 'CORRECCION' AND e.registro_id = c.id
                        ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
                    ), '') = 'ELIMINAR' AS eliminado
                FROM correcciones AS c
                JOIN tipos_correccion AS tc ON tc.codigo = c.tipo_codigo
                JOIN activos AS a ON a.id = c.activo_id
                JOIN usuarios AS u ON u.id = c.usuario_involucrado_id
                WHERE true
                {deleted_filter}
                ORDER BY c.intervenido_en DESC, c.id DESC
                """
            ).fetchall()
        return list(rows)

    def create_correction(
        self,
        *,
        actor: AuthenticatedUser,
        values: dict[str, Any],
        attachments: list[dict[str, Any]] | None = None,
    ) -> int:
        case_number = f"TV-C-{secrets.token_hex(5).upper()}"
        with self._database.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO correcciones (
                    numero_caso, tipo_codigo, activo_id, usuario_involucrado_id,
                    titulo, descripcion, accion_aplicada, resultado,
                    creado_por_usuario_id, creado_por_rol_id,
                    actualizado_por_usuario_id, actualizado_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    case_number,
                    values["type_code"],
                    values["asset_id"],
                    values["involved_user_id"],
                    values["title"],
                    values["description"],
                    values.get("action"),
                    values.get("result"),
                    actor.id,
                    actor.role_id,
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
            if row is None:
                raise RuntimeError("PostgreSQL no devolvió el caso creado.")
            for attachment in attachments or []:
                file_row = connection.execute(
                    """
                    INSERT INTO archivos (
                        nombre_original, clave_almacenamiento, tipo_mime,
                        tamano_bytes, sha256, subido_por_usuario_id, subido_por_rol_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        attachment["original_name"],
                        attachment["storage_key"],
                        attachment["mime_type"],
                        attachment["size_bytes"],
                        attachment["sha256"],
                        actor.id,
                        actor.role_id,
                    ),
                ).fetchone()
                if file_row is None:
                    raise RuntimeError("PostgreSQL no devolvió la evidencia.")
                connection.execute(
                    """
                    INSERT INTO correccion_archivos (
                        correccion_id, archivo_id, etapa_evidencia
                    )
                    VALUES (%s, %s, %s)
                    """,
                    (row["id"], file_row["id"], attachment.get("stage", "OTRA")),
                )
        return row["id"]

    def update_correction(
        self,
        *,
        actor: AuthenticatedUser,
        correction_id: int,
        state: str,
        action: str | None,
        result: str | None,
    ) -> None:
        with self._database.connection() as connection:
            connection.execute(
                """
                UPDATE correcciones
                SET estado_codigo = %s, accion_aplicada = %s, resultado = %s,
                    actualizado_por_usuario_id = %s, actualizado_por_rol_id = %s
                WHERE id = %s
                """,
                (state, action, result, actor.id, actor.role_id, correction_id),
            )

    def list_correction_attachments(self, correction_id: int) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT f.id, f.nombre_original, f.clave_almacenamiento,
                    f.tipo_mime, f.tamano_bytes, ca.etapa_evidencia
                FROM correccion_archivos AS ca
                JOIN archivos AS f ON f.id = ca.archivo_id
                WHERE ca.correccion_id = %s
                ORDER BY ca.etapa_evidencia, f.nombre_original
                """,
                (correction_id,),
            ).fetchall()
        return list(rows)

    def create_maintenance_plan(
        self, *, actor: AuthenticatedUser, values: dict[str, Any], checklist: list[str]
    ) -> int:
        with self._database.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO planes_mantenimiento (
                    nombre, descripcion, activo_id, intervalo, unidad_intervalo,
                    proxima_ejecucion, creado_por_usuario_id, creado_por_rol_id,
                    actualizado_por_usuario_id, actualizado_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    values["name"],
                    values.get("description"),
                    values["asset_id"],
                    values["interval"],
                    values["unit"],
                    values["next_date"],
                    actor.id,
                    actor.role_id,
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
            if row is None:
                raise RuntimeError("PostgreSQL no devolvió el plan de mantenimiento.")
            for position, description in enumerate(checklist, start=1):
                connection.execute(
                    """
                    INSERT INTO plan_checklist_items (plan_id, descripcion, orden)
                    VALUES (%s, %s, %s)
                    """,
                    (row["id"], description, position),
                )
        return row["id"]

    def list_maintenance_plans(self) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    p.id, p.nombre, p.descripcion, p.activo_id,
                    a.codigo_inventario, a.nombre AS activo,
                    p.intervalo, p.unidad_intervalo, p.proxima_ejecucion,
                    p.activo AS vigente,
                    count(DISTINCT i.id) AS checklist_items,
                    coalesce((
                        SELECT e.accion FROM eventos_eliminacion AS e
                        WHERE e.entidad = 'PLAN_MANTENIMIENTO' AND e.registro_id = p.id
                        ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
                    ), '') = 'ELIMINAR' AS eliminado
                FROM planes_mantenimiento AS p
                JOIN activos AS a ON a.id = p.activo_id
                LEFT JOIN plan_checklist_items AS i
                    ON i.plan_id = p.id AND i.activo = true
                GROUP BY p.id, a.codigo_inventario, a.nombre
                ORDER BY p.proxima_ejecucion NULLS LAST, p.id
                """
            ).fetchall()
        return list(rows)

    def list_maintenance_executions(self) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    e.id, e.plan_id, p.nombre AS plan, e.activo_id,
                    a.codigo_inventario, a.nombre AS activo,
                    e.estado_codigo, e.programado_para, e.iniciado_en,
                    e.completado_en, e.notas,
                    coalesce(u.nombres || ' ' || u.apellidos, '') AS realizado_por,
                    coalesce((
                        SELECT ev.accion FROM eventos_eliminacion AS ev
                        WHERE ev.entidad = 'EJECUCION_MANTENIMIENTO'
                          AND ev.registro_id = e.id
                        ORDER BY ev.ocurrido_en DESC, ev.id DESC LIMIT 1
                    ), '') = 'ELIMINAR' AS eliminado
                FROM ejecuciones_mantenimiento AS e
                JOIN planes_mantenimiento AS p ON p.id = e.plan_id
                JOIN activos AS a ON a.id = e.activo_id
                LEFT JOIN usuarios AS u ON u.id = e.realizado_por_usuario_id
                ORDER BY e.programado_para DESC, e.id DESC
                """
            ).fetchall()
        return list(rows)

    def create_maintenance_execution(
        self, *, actor: AuthenticatedUser, plan_id: int, scheduled_at: str
    ) -> int:
        with self._database.connection() as connection:
            plan = connection.execute(
                """
                SELECT activo_id FROM planes_mantenimiento
                WHERE id = %s AND activo = true
                  AND coalesce((
                      SELECT ev.accion FROM eventos_eliminacion AS ev
                      WHERE ev.entidad = 'PLAN_MANTENIMIENTO'
                        AND ev.registro_id = planes_mantenimiento.id
                      ORDER BY ev.ocurrido_en DESC, ev.id DESC LIMIT 1
                  ), '') <> 'ELIMINAR'
                """,
                (plan_id,),
            ).fetchone()
            if plan is None:
                raise ValueError("El plan no existe o está inactivo.")
            row = connection.execute(
                """
                INSERT INTO ejecuciones_mantenimiento (
                    plan_id, activo_id, programado_para,
                    creado_por_usuario_id, creado_por_rol_id,
                    actualizado_por_usuario_id, actualizado_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    plan_id,
                    plan["activo_id"],
                    scheduled_at,
                    actor.id,
                    actor.role_id,
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL no devolvió la ejecución creada.")
        return row["id"]

    def list_checklist(
        self, *, plan_id: int, execution_id: int | None = None
    ) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    i.id, i.descripcion, i.obligatorio,
                    r.cumplido, r.observacion
                FROM plan_checklist_items AS i
                LEFT JOIN mantenimiento_checklist_resultados AS r
                    ON r.checklist_item_id = i.id AND r.plan_id = i.plan_id
                   AND r.ejecucion_id = %s
                WHERE i.plan_id = %s AND i.activo = true
                ORDER BY i.orden, i.id
                """,
                (execution_id, plan_id),
            ).fetchall()
        return list(rows)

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
        with self._database.connection() as connection:
            connection.execute(
                """
                INSERT INTO mantenimiento_checklist_resultados (
                    plan_id, ejecucion_id, checklist_item_id, cumplido,
                    observacion, registrado_por_usuario_id, registrado_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (ejecucion_id, checklist_item_id)
                DO UPDATE SET
                    cumplido = EXCLUDED.cumplido,
                    observacion = EXCLUDED.observacion,
                    registrado_por_usuario_id = EXCLUDED.registrado_por_usuario_id,
                    registrado_por_rol_id = EXCLUDED.registrado_por_rol_id,
                    registrado_en = now()
                """,
                (
                    plan_id,
                    execution_id,
                    item_id,
                    completed,
                    note,
                    actor.id,
                    actor.role_id,
                ),
            )

    def update_maintenance_execution(
        self,
        *,
        actor: AuthenticatedUser,
        execution_id: int,
        state: str,
        notes: str | None,
    ) -> None:
        with self._database.connection() as connection:
            previous = connection.execute(
                """
                SELECT e.estado_codigo
                FROM ejecuciones_mantenimiento AS e
                WHERE e.id = %s
                  AND coalesce((
                      SELECT ev.accion FROM eventos_eliminacion AS ev
                      WHERE ev.entidad = 'EJECUCION_MANTENIMIENTO'
                        AND ev.registro_id = e.id
                      ORDER BY ev.ocurrido_en DESC, ev.id DESC LIMIT 1
                  ), '') <> 'ELIMINAR'
                FOR UPDATE
                """,
                (execution_id,),
            ).fetchone()
            if previous is None:
                raise ValueError("No existe la ejecución de mantenimiento.")
            if state == "COMPLETADO":
                incomplete = connection.execute(
                    """
                    SELECT count(*) AS cantidad
                    FROM plan_checklist_items AS i
                    LEFT JOIN mantenimiento_checklist_resultados AS r
                        ON r.checklist_item_id = i.id
                       AND r.ejecucion_id = %s
                       AND r.cumplido = true
                    JOIN ejecuciones_mantenimiento AS e ON e.id = %s
                    WHERE i.plan_id = e.plan_id AND i.activo = true
                      AND i.obligatorio = true AND r.checklist_item_id IS NULL
                    """,
                    (execution_id, execution_id),
                ).fetchone()
                if incomplete and incomplete["cantidad"]:
                    raise ValueError(
                        "Completa todos los puntos obligatorios del checklist antes de cerrar."
                    )
            connection.execute(
                """
                UPDATE ejecuciones_mantenimiento
                SET estado_codigo = %s,
                    notas = %s,
                    iniciado_en = CASE
                        WHEN %s IN ('EN_PROCESO', 'COMPLETADO')
                        THEN coalesce(iniciado_en, now())
                        ELSE iniciado_en
                    END,
                    completado_en = CASE
                        WHEN %s = 'COMPLETADO' THEN now()
                        ELSE NULL
                    END,
                    realizado_por_usuario_id = CASE
                        WHEN %s = 'COMPLETADO' THEN %s
                        ELSE NULL
                    END,
                    actualizado_por_usuario_id = %s,
                    actualizado_por_rol_id = %s
                WHERE id = %s
                """,
                (
                    state,
                    notes,
                    state,
                    state,
                    state,
                    actor.id,
                    actor.id,
                    actor.role_id,
                    execution_id,
                ),
            )
            if state == "COMPLETADO" and previous["estado_codigo"] != "COMPLETADO":
                connection.execute(
                    """
                    UPDATE planes_mantenimiento AS p
                    SET proxima_ejecucion = (
                        CASE p.unidad_intervalo
                            WHEN 'DIA' THEN
                                greatest(
                                    coalesce(p.proxima_ejecucion, current_date),
                                    current_date
                                )::timestamp
                                + p.intervalo * interval '1 day'
                            WHEN 'SEMANA' THEN
                                greatest(
                                    coalesce(p.proxima_ejecucion, current_date),
                                    current_date
                                )::timestamp
                                + p.intervalo * interval '1 week'
                            WHEN 'MES' THEN
                                greatest(
                                    coalesce(p.proxima_ejecucion, current_date),
                                    current_date
                                )::timestamp
                                + p.intervalo * interval '1 month'
                            WHEN 'ANIO' THEN
                                greatest(
                                    coalesce(p.proxima_ejecucion, current_date),
                                    current_date
                                )::timestamp
                                + p.intervalo * interval '1 year'
                        END
                    )::date
                    FROM ejecuciones_mantenimiento AS e
                    WHERE e.id = %s AND p.id = e.plan_id
                    """,
                    (execution_id,),
                )

    def list_notes(self) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    n.id, n.contenido, n.activo_id, n.ticket_id, n.creado_en,
                    u.nombre_usuario AS autor_usuario,
                    u.nombres AS autor_nombres, u.apellidos AS autor_apellidos,
                    a.codigo_inventario, a.nombre AS activo, t.numero_ticket,
                    coalesce((
                        SELECT e.accion FROM eventos_eliminacion AS e
                        WHERE e.entidad = 'NOTA_INTERNA' AND e.registro_id = n.id
                        ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
                    ), '') = 'ELIMINAR' AS eliminado
                FROM notas_internas AS n
                JOIN usuarios AS u ON u.id = n.autor_usuario_id
                LEFT JOIN activos AS a ON a.id = n.activo_id
                LEFT JOIN tickets AS t ON t.id = n.ticket_id
                ORDER BY n.creado_en DESC, n.id DESC
                LIMIT 500
                """
            ).fetchall()
        return list(rows)

    def create_note(
        self,
        *,
        actor: AuthenticatedUser,
        content: str,
        asset_id: int | None,
        ticket_id: int | None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> int:
        with self._database.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO notas_internas (
                    contenido, activo_id, ticket_id, autor_usuario_id, autor_rol_id
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (content, asset_id, ticket_id, actor.id, actor.role_id),
            ).fetchone()
            if row is None:
                raise RuntimeError("PostgreSQL no devolvió la nota creada.")
            for attachment in attachments or []:
                file_row = connection.execute(
                    """
                    INSERT INTO archivos (
                        nombre_original, clave_almacenamiento, tipo_mime,
                        tamano_bytes, sha256, subido_por_usuario_id, subido_por_rol_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        attachment["original_name"],
                        attachment["storage_key"],
                        attachment["mime_type"],
                        attachment["size_bytes"],
                        attachment["sha256"],
                        actor.id,
                        actor.role_id,
                    ),
                ).fetchone()
                if file_row is None:
                    raise RuntimeError("PostgreSQL no devolvió el adjunto de la nota.")
                connection.execute(
                    "INSERT INTO nota_archivos (nota_id, archivo_id) VALUES (%s, %s)",
                    (row["id"], file_row["id"]),
                )
        return row["id"]

    def list_note_attachments(self, note_id: int) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT f.id, f.nombre_original, f.clave_almacenamiento,
                    f.tipo_mime, f.tamano_bytes
                FROM nota_archivos AS na
                JOIN archivos AS f ON f.id = na.archivo_id
                WHERE na.nota_id = %s
                ORDER BY f.nombre_original
                """,
                (note_id,),
            ).fetchall()
        return list(rows)

    def list_articles(self, *, published_only: bool) -> list[OperationRow]:
        condition = ""
        if published_only:
            condition = """
                WHERE a.publicado = true
                  AND coalesce((
                      SELECT e.accion FROM eventos_eliminacion AS e
                      WHERE e.entidad = 'ARTICULO_CONOCIMIENTO'
                        AND e.registro_id = a.id
                      ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
                  ), '') <> 'ELIMINAR'
            """
        with self._database.connection() as connection:
            rows = connection.execute(
                f"""
                SELECT
                    a.id, a.titulo, a.resumen, a.contenido, a.categoria,
                    a.publicado, a.creado_en, a.actualizado_en,
                    u.nombre_usuario AS autor_usuario,
                    u.nombres AS autor_nombres, u.apellidos AS autor_apellidos,
                    coalesce((
                        SELECT e.accion FROM eventos_eliminacion AS e
                        WHERE e.entidad = 'ARTICULO_CONOCIMIENTO'
                          AND e.registro_id = a.id
                        ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
                    ), '') = 'ELIMINAR' AS eliminado
                FROM articulos_conocimiento AS a
                JOIN usuarios AS u ON u.id = a.creado_por_usuario_id
                {condition}
                ORDER BY a.actualizado_en DESC, a.id DESC
                """
            ).fetchall()
        return list(rows)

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
        with self._database.connection() as connection:
            row = connection.execute(
                """
                INSERT INTO articulos_conocimiento (
                    titulo, resumen, contenido, categoria, publicado,
                    creado_por_usuario_id, creado_por_rol_id,
                    actualizado_por_usuario_id, actualizado_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    title,
                    summary,
                    content,
                    category,
                    published,
                    actor.id,
                    actor.role_id,
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
            if row is None:
                raise RuntimeError("PostgreSQL no devolvió el artículo.")
            for attachment in attachments or []:
                file_row = connection.execute(
                    """
                    INSERT INTO archivos (
                        nombre_original, clave_almacenamiento, tipo_mime,
                        tamano_bytes, sha256, subido_por_usuario_id, subido_por_rol_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        attachment["original_name"],
                        attachment["storage_key"],
                        attachment["mime_type"],
                        attachment["size_bytes"],
                        attachment["sha256"],
                        actor.id,
                        actor.role_id,
                    ),
                ).fetchone()
                if file_row is None:
                    raise RuntimeError("PostgreSQL no devolvió el adjunto del artículo.")
                connection.execute(
                    """
                    INSERT INTO articulo_archivos (articulo_id, archivo_id)
                    VALUES (%s, %s)
                    """,
                    (row["id"], file_row["id"]),
                )
        return row["id"]

    def list_article_attachments(
        self, *, actor: AuthenticatedUser, article_id: int
    ) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT f.id, f.nombre_original, f.clave_almacenamiento,
                    f.tipo_mime, f.tamano_bytes
                FROM articulo_archivos AS aa
                JOIN archivos AS f ON f.id = aa.archivo_id
                JOIN articulos_conocimiento AS a ON a.id = aa.articulo_id
                WHERE aa.articulo_id = %s
                  AND (a.publicado = true OR %s = 'ADMINISTRADOR')
                ORDER BY f.nombre_original
                """,
                (article_id, actor.role),
            ).fetchall()
        return list(rows)

    def monthly_metrics(self) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM vw_metricas_mensuales ORDER BY mes DESC LIMIT 60"
            ).fetchall()
        return list(rows)

    def recurrent_failures(self) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT departamento, categoria_falla, tipo_falla,
                    cantidad_tickets, primera_ocurrencia, ultima_ocurrencia
                FROM vw_fallas_recurrentes_departamento
                ORDER BY cantidad_tickets DESC, departamento
                LIMIT 300
                """
            ).fetchall()
        return list(rows)

    def asset_health(self) -> list[OperationRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM vw_salud_inventario ORDER BY categoria"
            ).fetchall()
        return list(rows)

    def record_export(
        self,
        *,
        actor: AuthenticatedUser,
        report_type: str,
        report_format: str,
        file_info: dict[str, Any],
        filters: dict[str, Any],
    ) -> int:
        with self._database.connection() as connection:
            file_row = connection.execute(
                """
                INSERT INTO archivos (
                    nombre_original, clave_almacenamiento, tipo_mime,
                    tamano_bytes, sha256, subido_por_usuario_id, subido_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    file_info["original_name"],
                    file_info["storage_key"],
                    file_info["mime_type"],
                    file_info["size_bytes"],
                    file_info["sha256"],
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
            if file_row is None:
                raise RuntimeError("PostgreSQL no devolvió el archivo exportado.")
            export_row = connection.execute(
                """
                INSERT INTO exportaciones_reportes (
                    tipo_reporte, formato, filtros_aplicados, correccion_id,
                    archivo_id, generado_por_usuario_id, generado_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    report_type,
                    report_format,
                    Jsonb(filters),
                    filters.get("correction_id"),
                    file_row["id"],
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
        if export_row is None:
            raise RuntimeError("PostgreSQL no devolvió el registro de exportación.")
        return export_row["id"]

