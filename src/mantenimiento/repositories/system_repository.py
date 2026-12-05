"""Persistencia PostgreSQL para inventario y tickets TransVel."""

import secrets
from typing import Any

from mantenimiento.db.connection import Database
from mantenimiento.domain.auth import AuthenticatedUser
from mantenimiento.domain.ticket import TicketPriority, TicketStatus

SystemRow = dict[str, Any]


class SystemRepository:
    """Consultas del flujo diario; todas las entradas se pasan como parámetros."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def list_categories(self) -> list[SystemRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT id, codigo, nombre
                FROM categorias_activo
                WHERE activa = true
                ORDER BY nombre
                """
            ).fetchall()
        return list(rows)

    def list_assets(self, *, include_deleted: bool = False) -> list[SystemRow]:
        deleted_filter = "" if include_deleted else """
            AND coalesce((
                SELECT e.accion
                FROM eventos_eliminacion AS e
                WHERE e.entidad = 'ACTIVO' AND e.registro_id = a.id
                ORDER BY e.ocurrido_en DESC, e.id DESC
                LIMIT 1
            ), '') <> 'ELIMINAR'
        """
        query = f"""
            SELECT
                a.id,
                a.codigo_inventario,
                a.nombre,
                a.tipo,
                a.fabricante,
                a.modelo,
                a.numero_serie,
                a.departamento,
                a.oficina,
                a.estado_operativo,
                a.categoria_id,
                c.nombre AS categoria,
                a.usuario_asignado_id,
                coalesce(u.nombres || ' ' || u.apellidos, '') AS usuario_asignado,
                a.creado_en,
                coalesce((
                    SELECT e.accion
                    FROM eventos_eliminacion AS e
                    WHERE e.entidad = 'ACTIVO' AND e.registro_id = a.id
                    ORDER BY e.ocurrido_en DESC, e.id DESC
                    LIMIT 1
                ), '') = 'ELIMINAR' AS eliminado
            FROM activos AS a
            JOIN categorias_activo AS c ON c.id = a.categoria_id
            LEFT JOIN usuarios AS u ON u.id = a.usuario_asignado_id
            WHERE a.activo = true
            {deleted_filter}
            ORDER BY a.codigo_inventario
        """
        with self._database.connection() as connection:
            rows = connection.execute(query).fetchall()
        return list(rows)

    def list_users(self) -> list[SystemRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    u.id,
                    u.nombre_usuario,
                    u.cedula,
                    u.nombres,
                    u.apellidos,
                    u.departamento,
                    u.activo,
                    r.codigo AS rol,
                    r.nombre AS rol_nombre,
                    u.creado_en,
                    coalesce((
                        SELECT e.accion
                        FROM eventos_eliminacion AS e
                        WHERE e.entidad = 'USUARIO' AND e.registro_id = u.id
                        ORDER BY e.ocurrido_en DESC, e.id DESC
                        LIMIT 1
                    ), '') = 'ELIMINAR' AS eliminado
                FROM usuarios AS u
                JOIN usuarios_roles AS ur ON ur.usuario_id = u.id
                JOIN roles AS r ON r.id = ur.rol_id
                WHERE ur.revocado_en IS NULL
                ORDER BY r.codigo, u.apellidos, u.nombres
                """
            ).fetchall()
        return list(rows)

    def create_asset(
        self, *, actor: AuthenticatedUser, values: dict[str, Any]
    ) -> int:
        query = """
            INSERT INTO activos (
                codigo_inventario, categoria_id, nombre, tipo, fabricante,
                modelo, numero_serie, departamento, oficina, usuario_asignado_id,
                fecha_adquisicion, proveedor, descripcion,
                creado_por_usuario_id, creado_por_rol_id,
                actualizado_por_usuario_id, actualizado_por_rol_id
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )
            RETURNING id
        """
        with self._database.connection() as connection:
            row = connection.execute(
                query,
                (
                    values["inventory_code"],
                    values["category_id"],
                    values["name"],
                    values["device_type"],
                    values.get("manufacturer"),
                    values.get("model"),
                    values.get("serial"),
                    values.get("department"),
                    values.get("office"),
                    values.get("assigned_user_id"),
                    values.get("acquired_on"),
                    values.get("supplier"),
                    values.get("description"),
                    actor.id,
                    actor.role_id,
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL no devolvió el activo creado.")
        return row["id"]

    def create_ticket(
        self,
        *,
        actor: AuthenticatedUser,
        asset_id: int | None,
        title: str,
        description: str,
        category: str | None,
        priority: TicketPriority,
        requester_id: int | None = None,
        department: str | None = None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> int:
        requester = requester_id if actor.role == "ADMINISTRADOR" and requester_id else actor.id
        ticket_number = f"TV-{secrets.token_hex(5).upper()}"
        with self._database.connection() as connection:
            if department is None:
                requester_department = connection.execute(
                    "SELECT departamento FROM usuarios WHERE id = %s",
                    (requester,),
                ).fetchone()
                if requester_department:
                    department = requester_department["departamento"]
            row = connection.execute(
                """
                INSERT INTO tickets (
                    numero_ticket,
                    titulo,
                    descripcion_falla,
                    categoria_falla,
                    departamento_afectado,
                    activo_id,
                    solicitante_id,
                    prioridad_codigo,
                    estado_codigo,
                    creado_por_usuario_id,
                    creado_por_rol_id,
                    actualizado_por_usuario_id,
                    actualizado_por_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    ticket_number,
                    title,
                    description,
                    category,
                    department,
                    asset_id,
                    requester,
                    priority.value,
                    TicketStatus.ABIERTO.value,
                    actor.id,
                    actor.role_id,
                    actor.id,
                    actor.role_id,
                ),
            ).fetchone()
            if row is None:
                raise RuntimeError("PostgreSQL no devolvió el ticket creado.")
            for attachment in attachments or []:
                stored = connection.execute(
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
                if stored is None:
                    raise RuntimeError("PostgreSQL no devolvió el adjunto creado.")
                connection.execute(
                    """
                    INSERT INTO ticket_archivos (ticket_id, archivo_id)
                    VALUES (%s, %s)
                    """,
                    (row["id"], stored["id"]),
                )
        return row["id"]

    def list_ticket_attachments(
        self, *, actor: AuthenticatedUser, ticket_id: int
    ) -> list[SystemRow]:
        query = """
            SELECT
            f.id,
            f.nombre_original,
            f.clave_almacenamiento,
            f.tipo_mime,
            f.tamano_bytes,
            f.sha256,
            f.subido_en,
            u.nombre_usuario AS autor_usuario,
            u.nombres AS autor_nombres,
            u.apellidos AS autor_apellidos
            FROM ticket_archivos AS ta
            JOIN archivos AS f ON f.id = ta.archivo_id
            JOIN usuarios AS u ON u.id = f.subido_por_usuario_id
            JOIN tickets AS t ON t.id = ta.ticket_id
            WHERE ta.ticket_id = %s
        """
        parameters: list[Any] = [ticket_id]
        if actor.role != "ADMINISTRADOR":
            query += " AND t.solicitante_id = %s"
            parameters.append(actor.id)
        query += " ORDER BY f.subido_en, f.id"
        with self._database.connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return list(rows)

    def list_tickets(
        self,
        *,
        actor: AuthenticatedUser,
        status: str | None = None,
        include_deleted: bool = False,
        limit: int = 500,
    ) -> list[SystemRow]:
        clauses: list[str] = []
        parameters: list[Any] = []
        if actor.role != "ADMINISTRADOR":
            clauses.append("t.solicitante_id = %s")
            parameters.append(actor.id)
            clauses.append(
                """coalesce((
                    SELECT e.accion
                    FROM eventos_eliminacion AS e
                    WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
                    ORDER BY e.ocurrido_en DESC, e.id DESC
                    LIMIT 1
                ), '') <> 'ELIMINAR'"""
            )
        elif not include_deleted:
            clauses.append(
                """coalesce((
                    SELECT e.accion
                    FROM eventos_eliminacion AS e
                    WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
                    ORDER BY e.ocurrido_en DESC, e.id DESC
                    LIMIT 1
                ), '') <> 'ELIMINAR'"""
            )
        if status:
            clauses.append("t.estado_codigo = %s")
            parameters.append(status)
        where_clause = "WHERE " + " AND ".join(clauses) if clauses else ""
        parameters.append(limit)
        query = f"""
            SELECT
                t.id,
                t.numero_ticket,
                t.titulo,
                t.descripcion_falla,
                t.categoria_falla,
                t.departamento_afectado,
                t.activo_id,
                t.solicitante_id,
                t.prioridad_codigo,
                t.estado_codigo,
                t.solucion,
                t.creado_en,
                t.actualizado_en,
                t.resuelto_en,
                t.cerrado_en,
                t.calificacion_usuario,
                t.comentario_calificacion,
                t.administrador_asignado_id,
                coalesce(admin.nombres || ' ' || admin.apellidos, '') AS administrador_asignado,
                u.nombre_usuario AS solicitante_usuario,
                u.cedula AS solicitante_cedula,
                u.nombres AS solicitante_nombres,
                u.apellidos AS solicitante_apellidos,
                a.codigo_inventario,
                a.nombre AS activo_nombre,
                a.numero_serie,
                coalesce((
                    SELECT e.accion
                    FROM eventos_eliminacion AS e
                    WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
                    ORDER BY e.ocurrido_en DESC, e.id DESC
                    LIMIT 1
                ), '') = 'ELIMINAR' AS eliminado
            FROM tickets AS t
            JOIN usuarios AS u ON u.id = t.solicitante_id
            LEFT JOIN activos AS a ON a.id = t.activo_id
            LEFT JOIN usuarios AS admin ON admin.id = t.administrador_asignado_id
            {where_clause}
            ORDER BY
                CASE t.prioridad_codigo
                    WHEN 'CRITICA' THEN 1
                    WHEN 'ALTA' THEN 2
                    WHEN 'MEDIA' THEN 3
                    ELSE 4
                END,
                t.creado_en DESC,
                t.id DESC
            LIMIT %s
        """
        with self._database.connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return list(rows)

    def update_ticket(
        self,
        *,
        actor: AuthenticatedUser,
        ticket_id: int,
        status: TicketStatus,
        solution: str | None,
        assigned_admin_id: int | None,
    ) -> None:
        with self._database.connection() as connection:
            if assigned_admin_id is not None:
                assignee = connection.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM usuarios AS u
                        JOIN usuarios_roles AS ur ON ur.usuario_id = u.id
                        JOIN roles AS r ON r.id = ur.rol_id
                        WHERE u.id = %s AND u.activo = true
                          AND r.codigo = 'ADMINISTRADOR'
                          AND ur.revocado_en IS NULL
                    ) AS permitido
                    """,
                    (assigned_admin_id,),
                ).fetchone()
                if not assignee or not assignee["permitido"]:
                    raise ValueError("El responsable seleccionado no es un administrador activo.")
            connection.execute(
                """
                UPDATE tickets
                SET estado_codigo = %s,
                    solucion = %s,
                    administrador_asignado_id = %s,
                    actualizado_por_usuario_id = %s,
                    actualizado_por_rol_id = %s
                WHERE id = %s
                """,
                (
                    status.value,
                    solution,
                    assigned_admin_id,
                    actor.id,
                    actor.role_id,
                    ticket_id,
                ),
            )

    def rate_ticket(
        self,
        *,
        actor: AuthenticatedUser,
        ticket_id: int,
        rating: int,
        comment: str | None,
    ) -> None:
        with self._database.connection() as connection:
            row = connection.execute(
                """
                UPDATE tickets
                SET calificacion_usuario = %s,
                    comentario_calificacion = %s,
                    calificado_por_usuario_id = %s,
                    actualizado_por_usuario_id = %s,
                    actualizado_por_rol_id = %s
                WHERE id = %s
                  AND solicitante_id = %s
                  AND estado_codigo = 'CERRADO'
                  AND calificacion_usuario IS NULL
                RETURNING id
                """,
                (
                    rating,
                    comment,
                    actor.id,
                    actor.id,
                    actor.role_id,
                    ticket_id,
                    actor.id,
                ),
            ).fetchone()
        if row is None:
            raise PermissionError(
                "Solo puedes calificar una solicitud tuya cerrada y aún no calificada."
            )

    def add_ticket_comment(
        self, *, actor: AuthenticatedUser, ticket_id: int, content: str
    ) -> None:
        with self._database.connection() as connection:
            connection.execute(
                """
                INSERT INTO ticket_comentarios (
                    ticket_id, contenido, autor_usuario_id, autor_rol_id
                )
                VALUES (%s, %s, %s, %s)
                """,
                (ticket_id, content, actor.id, actor.role_id),
            )

    def list_ticket_history(self, ticket_id: int) -> list[SystemRow]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    ev.id,
                    ev.tipo_evento,
                    ev.estado_anterior_codigo,
                    ev.estado_nuevo_codigo,
                    ev.asignado_anterior_id,
                    ev.asignado_nuevo_id,
                    ev.detalle,
                    ev.ocurrido_en,
                    u.nombre_usuario AS actor_usuario,
                    u.nombres AS actor_nombres,
                    u.apellidos AS actor_apellidos,
                    r.nombre AS actor_rol
                FROM ticket_eventos AS ev
                JOIN usuarios AS u ON u.id = ev.actor_usuario_id
                JOIN roles AS r ON r.id = ev.actor_rol_id
                WHERE ev.ticket_id = %s
                ORDER BY ev.ocurrido_en, ev.id
                """,
                (ticket_id,),
            ).fetchall()
        return list(rows)

    def soft_delete(
        self,
        *,
        actor: AuthenticatedUser,
        entity: str,
        record_id: int,
        reason: str,
        restore: bool = False,
    ) -> None:
        action = "RESTAURAR" if restore else "ELIMINAR"
        with self._database.connection() as connection:
            if entity == "TICKET" and actor.role != "ADMINISTRADOR":
                owner = connection.execute(
                    "SELECT solicitante_id FROM tickets WHERE id = %s",
                    (record_id,),
                ).fetchone()
                if owner is None or owner["solicitante_id"] != actor.id:
                    raise PermissionError(
                        "Solo puedes eliminar tus propias solicitudes."
                    )
            if entity == "USUARIO":
                target = connection.execute(
                    """
                    SELECT u.id, r.codigo AS rol
                    FROM usuarios AS u
                    JOIN usuarios_roles AS ur ON ur.usuario_id = u.id
                    JOIN roles AS r ON r.id = ur.rol_id
                    WHERE u.id = %s AND ur.revocado_en IS NULL
                    """,
                    (record_id,),
                ).fetchone()
                if target is None:
                    raise ValueError("No existe la cuenta seleccionada.")
                if not restore and target["rol"] == "ADMINISTRADOR":
                    remaining = connection.execute(
                        """
                        SELECT count(*) AS cantidad
                        FROM usuarios AS u
                        JOIN usuarios_roles AS ur ON ur.usuario_id = u.id
                        JOIN roles AS r ON r.id = ur.rol_id
                        WHERE r.codigo = 'ADMINISTRADOR'
                          AND ur.revocado_en IS NULL
                          AND u.activo = true
                          AND u.id <> %s
                        """,
                        (record_id,),
                    ).fetchone()
                    if remaining and remaining["cantidad"] == 0:
                        raise ValueError(
                            "No se puede desactivar el último administrador activo."
                        )
            connection.execute(
                """
                INSERT INTO eventos_eliminacion (
                    entidad, registro_id, accion, motivo,
                    actor_usuario_id, actor_rol_id
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (entity, record_id, action, reason, actor.id, actor.role_id),
            )
            if entity == "USUARIO":
                connection.execute(
                    "UPDATE usuarios SET activo = %s WHERE id = %s",
                    (restore, record_id),
                )

    def dashboard_metrics(self) -> dict[str, Any]:
        with self._database.connection() as connection:
            counts = connection.execute(
                """
                SELECT
                    count(*) FILTER (WHERE estado_codigo = 'ABIERTO') AS abiertos,
                    count(*) FILTER (WHERE estado_codigo = 'ASIGNADO') AS asignados,
                    count(*) FILTER (WHERE estado_codigo = 'EN_PROCESO') AS en_proceso,
                    count(*) FILTER (
                        WHERE estado_codigo IN ('ESPERA_REPUESTO', 'ESPERA_TERCEROS')
                    ) AS en_espera,
                    count(*) FILTER (WHERE estado_codigo = 'RESUELTO') AS resueltos,
                    count(*) FILTER (WHERE estado_codigo = 'CERRADO') AS cerrados
                FROM vw_tickets_visibles
                """
            ).fetchone()
            assets = connection.execute(
                """
                SELECT count(*) AS activos
                FROM activos AS a
                WHERE a.activo = true
                  AND coalesce((
                      SELECT e.accion
                      FROM eventos_eliminacion AS e
                      WHERE e.entidad = 'ACTIVO' AND e.registro_id = a.id
                      ORDER BY e.ocurrido_en DESC, e.id DESC
                      LIMIT 1
                  ), '') <> 'ELIMINAR'
                """
            ).fetchone()
        return {"tickets": counts or {}, "activos": assets["activos"] if assets else 0}

