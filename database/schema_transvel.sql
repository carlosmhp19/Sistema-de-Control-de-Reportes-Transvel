-- Esquema relacional del sistema de control de reportes de Transvel C.A.
-- Requiere PostgreSQL 12 o superior. Aplicar una sola vez sobre una base vacia.
-- No carga usuarios, activos, tickets ni datos de demostracion. Solo inserta
-- catalogos de sistema requeridos para operar; el administrador inicial se
-- crea durante el primer inicio configurado, usando la cedula reservada 28779488.
-- Los archivos binarios se guardan fuera de PostgreSQL; aqui se persisten
-- metadatos y claves de almacenamiento controladas por la aplicacion.

BEGIN;

-- ---------------------------------------------------------------------------
-- Seguridad, cuentas y roles
-- ---------------------------------------------------------------------------

CREATE TABLE roles (
    id              smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo          varchar(30) NOT NULL UNIQUE,
    nombre          varchar(60) NOT NULL UNIQUE,
    descripcion     text,
    creado_en       timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT roles_codigo_mayusculas
        CHECK (codigo = upper(codigo) AND btrim(codigo) <> '')
);

INSERT INTO roles (codigo, nombre, descripcion)
VALUES
    ('ADMINISTRADOR', 'Administrador',
     'Control total, gestion de usuarios y auditoria de correcciones sensibles.'),
    ('USUARIO_NORMAL', 'Usuario normal',
     'Puede registrar solicitudes de soporte y calificar su atencion.')
ON CONFLICT (codigo) DO NOTHING;

CREATE TABLE usuarios (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_usuario          varchar(60) NOT NULL,
    cedula                  varchar(8) NOT NULL,
    contrasena_hash         varchar(255) NOT NULL,
    nombres                 varchar(100) NOT NULL,
    apellidos               varchar(100) NOT NULL,
    correo                  varchar(254),
    departamento            varchar(120),
    oficina                 varchar(120),
    telefono                varchar(30),
    activo                  boolean NOT NULL DEFAULT true,
    intentos_fallidos_login smallint NOT NULL DEFAULT 0,
    bloqueado_hasta          timestamptz,
    ultimo_acceso_en         timestamptz,
    creado_por_usuario_id   bigint REFERENCES usuarios (id) ON DELETE RESTRICT,
    actualizado_por_usuario_id bigint REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_en               timestamptz NOT NULL DEFAULT now(),
    actualizado_en          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT usuarios_nombre_no_vacio
        CHECK (btrim(nombre_usuario) <> ''),
    CONSTRAINT usuarios_cedula_no_vacia
        CHECK (cedula ~ '^[0-9]{8}$'),
    CONSTRAINT usuarios_nombres_no_vacios
        CHECK (btrim(nombres) <> '' AND btrim(apellidos) <> ''),
    CONSTRAINT usuarios_hash_no_vacio
        CHECK (btrim(contrasena_hash) <> ''),
    CONSTRAINT usuarios_intentos_login_no_negativos
        CHECK (intentos_fallidos_login >= 0),
    CONSTRAINT usuarios_fechas_coherentes
        CHECK (actualizado_en >= creado_en)
);

CREATE UNIQUE INDEX usuarios_nombre_usuario_ci_uq
    ON usuarios (lower(nombre_usuario));
CREATE UNIQUE INDEX usuarios_cedula_ci_uq
    ON usuarios (lower(cedula));
CREATE UNIQUE INDEX usuarios_correo_ci_uq
    ON usuarios (lower(correo))
    WHERE correo IS NOT NULL;
CREATE INDEX usuarios_departamento_idx
    ON usuarios (departamento)
    WHERE activo = true;

CREATE TABLE usuarios_roles (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id              bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    rol_id                  smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    asignado_por_usuario_id bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    revocado_por_usuario_id bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    asignado_en             timestamptz NOT NULL DEFAULT now(),
    revocado_en             timestamptz,
    CONSTRAINT usuarios_roles_revocacion_coherente
        CHECK (
            (revocado_en IS NULL AND revocado_por_usuario_id IS NULL)
            OR (revocado_en IS NOT NULL AND revocado_por_usuario_id IS NOT NULL)
        )
);

CREATE UNIQUE INDEX usuarios_roles_activos_uq
    ON usuarios_roles (usuario_id)
    WHERE revocado_en IS NULL;
CREATE INDEX usuarios_roles_rol_idx
    ON usuarios_roles (rol_id, usuario_id);

CREATE TABLE eventos_eliminacion (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entidad             varchar(40) NOT NULL,
    registro_id         bigint NOT NULL,
    accion              varchar(12) NOT NULL,
    motivo              text NOT NULL,
    actor_usuario_id    bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actor_rol_id        smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    ocurrido_en         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT eventos_eliminacion_entidad_valida CHECK (
        entidad IN (
            'USUARIO', 'ACTIVO', 'TICKET', 'TICKET_COMENTARIO', 'CORRECCION',
            'EJECUCION_MANTENIMIENTO', 'PLAN_MANTENIMIENTO', 'NOTA_INTERNA',
            'ARTICULO_CONOCIMIENTO', 'ARCHIVO'
        )
    ),
    CONSTRAINT eventos_eliminacion_accion_valida
        CHECK (accion IN ('ELIMINAR', 'RESTAURAR')),
    CONSTRAINT eventos_eliminacion_id_positivo CHECK (registro_id > 0),
    CONSTRAINT eventos_eliminacion_motivo_no_vacio CHECK (btrim(motivo) <> '')
);
CREATE INDEX eventos_eliminacion_registro_fecha_idx
    ON eventos_eliminacion (entidad, registro_id, ocurrido_en DESC, id DESC);
CREATE INDEX eventos_eliminacion_actor_fecha_idx
    ON eventos_eliminacion (actor_usuario_id, ocurrido_en DESC);

-- ---------------------------------------------------------------------------
-- Inventario de activos y catalogos de tickets
-- ---------------------------------------------------------------------------

CREATE TABLE categorias_activo (
    id              smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo          varchar(40) NOT NULL UNIQUE,
    nombre          varchar(80) NOT NULL UNIQUE,
    descripcion     text,
    activa          boolean NOT NULL DEFAULT true,
    CONSTRAINT categorias_activo_codigo_no_vacio
        CHECK (btrim(codigo) <> '')
);

INSERT INTO categorias_activo (codigo, nombre, descripcion)
VALUES
    ('HARDWARE_PC', 'Hardware / PC', 'Computadoras, portatiles y estaciones de trabajo.'),
    ('PERIFERICOS', 'Perifericos / Impresoras', 'Impresoras, monitores y perifericos.'),
    ('RED', 'Red / Routers / Switches', 'Equipos e infraestructura de red.'),
    ('SEGURIDAD', 'Seguridad / Camaras', 'Camaras, DVR y equipos de seguridad.'),
    ('OTROS', 'Otros activos', 'Activos informaticos no incluidos en otra categoria.')
ON CONFLICT (codigo) DO NOTHING;

CREATE TABLE activos (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo_inventario           varchar(60) NOT NULL UNIQUE,
    categoria_id                smallint NOT NULL
        REFERENCES categorias_activo (id) ON DELETE RESTRICT,
    nombre                      varchar(160) NOT NULL,
    tipo                        varchar(100) NOT NULL,
    fabricante                  varchar(100),
    modelo                      varchar(120),
    numero_serie                varchar(120),
    departamento                varchar(120),
    oficina                     varchar(120),
    usuario_asignado_id         bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    fecha_adquisicion           date,
    proveedor                   varchar(160),
    estado_operativo            varchar(20) NOT NULL DEFAULT 'OPERATIVO',
    descripcion                 text,
    activo                      boolean NOT NULL DEFAULT true,
    creado_por_usuario_id       bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_por_rol_id           smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    actualizado_por_usuario_id  bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actualizado_por_rol_id      smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en                   timestamptz NOT NULL DEFAULT now(),
    actualizado_en              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT activos_codigo_no_vacio
        CHECK (btrim(codigo_inventario) <> ''),
    CONSTRAINT activos_nombre_tipo_no_vacios
        CHECK (btrim(nombre) <> '' AND btrim(tipo) <> ''),
    CONSTRAINT activos_estado_operativo_valido
        CHECK (estado_operativo IN ('OPERATIVO', 'EN_MANTENIMIENTO', 'FUERA_DE_SERVICIO', 'BAJA')),
    CONSTRAINT activos_fechas_coherentes
        CHECK (actualizado_en >= creado_en)
);

CREATE UNIQUE INDEX activos_serial_ci_uq
    ON activos (lower(numero_serie))
    WHERE numero_serie IS NOT NULL;
CREATE INDEX activos_categoria_estado_idx
    ON activos (categoria_id, estado_operativo)
    WHERE activo = true;
CREATE INDEX activos_departamento_idx
    ON activos (departamento)
    WHERE activo = true;
CREATE INDEX activos_usuario_asignado_idx
    ON activos (usuario_asignado_id)
    WHERE usuario_asignado_id IS NOT NULL;

CREATE TABLE prioridades_ticket (
    codigo          varchar(15) PRIMARY KEY,
    nombre          varchar(30) NOT NULL UNIQUE,
    nivel           smallint NOT NULL UNIQUE,
    CONSTRAINT prioridades_ticket_nivel_positivo CHECK (nivel > 0),
    CONSTRAINT prioridades_ticket_codigo_no_vacio CHECK (btrim(codigo) <> '')
);

INSERT INTO prioridades_ticket (codigo, nombre, nivel)
VALUES
    ('BAJA', 'Bajo', 1),
    ('MEDIA', 'Medio', 2),
    ('ALTA', 'Alto', 3),
    ('CRITICA', 'Critico', 4)
ON CONFLICT (codigo) DO NOTHING;

CREATE TABLE estados_ticket (
    codigo          varchar(30) PRIMARY KEY,
    nombre          varchar(60) NOT NULL UNIQUE,
    orden           smallint NOT NULL UNIQUE,
    es_final        boolean NOT NULL DEFAULT false,
    CONSTRAINT estados_ticket_codigo_no_vacio CHECK (btrim(codigo) <> ''),
    CONSTRAINT estados_ticket_orden_positivo CHECK (orden > 0)
);

INSERT INTO estados_ticket (codigo, nombre, orden, es_final)
VALUES
    ('ABIERTO', 'Abierto', 1, false),
    ('ASIGNADO', 'Asignado', 2, false),
    ('EN_PROCESO', 'En proceso', 3, false),
    ('ESPERA_REPUESTO', 'En espera de repuesto', 4, false),
    ('ESPERA_TERCEROS', 'En espera de terceros', 5, false),
    ('RESUELTO', 'Resuelto', 6, false),
    ('CERRADO', 'Cerrado con validacion', 7, true)
ON CONFLICT (codigo) DO NOTHING;

CREATE TABLE transiciones_ticket_permitidas (
    estado_origen_codigo   varchar(30) NOT NULL
        REFERENCES estados_ticket (codigo) ON DELETE RESTRICT,
    estado_destino_codigo  varchar(30) NOT NULL
        REFERENCES estados_ticket (codigo) ON DELETE RESTRICT,
    PRIMARY KEY (estado_origen_codigo, estado_destino_codigo),
    CONSTRAINT transiciones_ticket_estados_distintos
        CHECK (estado_origen_codigo <> estado_destino_codigo)
);

INSERT INTO transiciones_ticket_permitidas
    (estado_origen_codigo, estado_destino_codigo)
VALUES
    ('ABIERTO', 'ASIGNADO'),
    ('ABIERTO', 'EN_PROCESO'),
    ('ASIGNADO', 'EN_PROCESO'),
    ('ASIGNADO', 'ESPERA_REPUESTO'),
    ('ASIGNADO', 'ESPERA_TERCEROS'),
    ('ASIGNADO', 'RESUELTO'),
    ('EN_PROCESO', 'ASIGNADO'),
    ('EN_PROCESO', 'ESPERA_REPUESTO'),
    ('EN_PROCESO', 'ESPERA_TERCEROS'),
    ('EN_PROCESO', 'RESUELTO'),
    ('ESPERA_REPUESTO', 'EN_PROCESO'),
    ('ESPERA_REPUESTO', 'ASIGNADO'),
    ('ESPERA_TERCEROS', 'EN_PROCESO'),
    ('ESPERA_TERCEROS', 'ASIGNADO'),
    ('RESUELTO', 'CERRADO'),
    ('RESUELTO', 'EN_PROCESO'),
    ('CERRADO', 'EN_PROCESO')
ON CONFLICT DO NOTHING;

-- ---------------------------------------------------------------------------
-- Tickets, actividad, comentarios y adjuntos
-- ---------------------------------------------------------------------------

CREATE TABLE tickets (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_ticket               varchar(30) NOT NULL UNIQUE,
    titulo                      varchar(180) NOT NULL,
    descripcion_falla           text NOT NULL,
    categoria_falla             varchar(100),
    departamento_afectado       varchar(120),
    activo_id                   bigint
        REFERENCES activos (id) ON DELETE RESTRICT,
    solicitante_id              bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    administrador_asignado_id   bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    prioridad_codigo            varchar(15) NOT NULL DEFAULT 'MEDIA'
        REFERENCES prioridades_ticket (codigo) ON DELETE RESTRICT,
    estado_codigo               varchar(30) NOT NULL DEFAULT 'ABIERTO'
        REFERENCES estados_ticket (codigo) ON DELETE RESTRICT,
    solucion                    text,
    resuelto_en                 timestamptz,
    cerrado_en                  timestamptz,
    cerrado_por_usuario_id      bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    calificacion_usuario        smallint,
    comentario_calificacion     text,
    calificado_por_usuario_id   bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    calificado_en               timestamptz,
    creado_por_usuario_id       bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_por_rol_id           smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    actualizado_por_usuario_id bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actualizado_por_rol_id      smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en                   timestamptz NOT NULL DEFAULT now(),
    actualizado_en              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT tickets_numero_no_vacio CHECK (btrim(numero_ticket) <> ''),
    CONSTRAINT tickets_titulo_no_vacio CHECK (btrim(titulo) <> ''),
    CONSTRAINT tickets_descripcion_no_vacia CHECK (btrim(descripcion_falla) <> ''),
    CONSTRAINT tickets_fechas_coherentes CHECK (actualizado_en >= creado_en),
    CONSTRAINT tickets_resolucion_coherente CHECK (
        (estado_codigo IN ('RESUELTO', 'CERRADO') AND resuelto_en IS NOT NULL)
        OR
        (estado_codigo NOT IN ('RESUELTO', 'CERRADO') AND resuelto_en IS NULL)
    ),
    CONSTRAINT tickets_solucion_resuelto CHECK (
        estado_codigo NOT IN ('RESUELTO', 'CERRADO')
        OR (solucion IS NOT NULL AND btrim(solucion) <> '')
    ),
    CONSTRAINT tickets_cierre_coherente CHECK (
        (estado_codigo = 'CERRADO' AND cerrado_en IS NOT NULL AND cerrado_por_usuario_id IS NOT NULL)
        OR
        (estado_codigo <> 'CERRADO' AND cerrado_en IS NULL AND cerrado_por_usuario_id IS NULL)
    ),
    CONSTRAINT tickets_calificacion_rango
        CHECK (calificacion_usuario IS NULL OR calificacion_usuario BETWEEN 1 AND 5),
    CONSTRAINT tickets_calificacion_coherente CHECK (
        (calificacion_usuario IS NULL AND calificado_por_usuario_id IS NULL AND calificado_en IS NULL)
        OR
        (calificacion_usuario IS NOT NULL AND calificado_por_usuario_id IS NOT NULL
            AND calificado_en IS NOT NULL AND estado_codigo = 'CERRADO')
    )
);

CREATE INDEX tickets_estado_prioridad_fecha_idx
    ON tickets (estado_codigo, prioridad_codigo, creado_en DESC);
CREATE INDEX tickets_activo_fecha_idx
    ON tickets (activo_id, creado_en DESC);
CREATE INDEX tickets_solicitante_fecha_idx
    ON tickets (solicitante_id, creado_en DESC);
CREATE INDEX tickets_administrador_estado_idx
    ON tickets (administrador_asignado_id, estado_codigo)
    WHERE administrador_asignado_id IS NOT NULL;
CREATE INDEX tickets_categoria_fecha_idx
    ON tickets (categoria_falla, creado_en DESC)
    WHERE categoria_falla IS NOT NULL;

CREATE TABLE ticket_eventos (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id                   bigint NOT NULL
        REFERENCES tickets (id) ON DELETE RESTRICT,
    tipo_evento                 varchar(20) NOT NULL,
    estado_anterior_codigo      varchar(30)
        REFERENCES estados_ticket (codigo) ON DELETE RESTRICT,
    estado_nuevo_codigo         varchar(30)
        REFERENCES estados_ticket (codigo) ON DELETE RESTRICT,
    asignado_anterior_id        bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    asignado_nuevo_id           bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    detalle                     text,
    actor_usuario_id            bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actor_rol_id                smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    ocurrido_en                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ticket_eventos_tipo_valido
        CHECK (tipo_evento IN ('ESTADO', 'ASIGNACION', 'SISTEMA')),
    CONSTRAINT ticket_eventos_estado_coherente CHECK (
        (tipo_evento = 'ESTADO' AND estado_nuevo_codigo IS NOT NULL)
        OR tipo_evento <> 'ESTADO'
    ),
    CONSTRAINT ticket_eventos_asignacion_coherente CHECK (
        tipo_evento <> 'ASIGNACION'
        OR asignado_anterior_id IS DISTINCT FROM asignado_nuevo_id
    )
);
CREATE INDEX ticket_eventos_ticket_fecha_idx
    ON ticket_eventos (ticket_id, ocurrido_en, id);

CREATE TABLE ticket_comentarios (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id           bigint NOT NULL
        REFERENCES tickets (id) ON DELETE RESTRICT,
    contenido           text NOT NULL,
    autor_usuario_id    bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    autor_rol_id        smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ticket_comentarios_no_vacios CHECK (btrim(contenido) <> '')
);
CREATE INDEX ticket_comentarios_ticket_fecha_idx
    ON ticket_comentarios (ticket_id, creado_en, id);

-- Tabla comun de metadatos. El binario vive en almacenamiento controlado
-- (carpeta protegida o almacenamiento corporativo), no dentro de PostgreSQL.
CREATE TABLE archivos (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_original         varchar(255) NOT NULL,
    clave_almacenamiento    varchar(500) NOT NULL UNIQUE,
    tipo_mime               varchar(150) NOT NULL,
    tamano_bytes            bigint NOT NULL,
    sha256                  char(64),
    subido_por_usuario_id   bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    subido_por_rol_id       smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    subido_en               timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT archivos_nombre_no_vacio CHECK (btrim(nombre_original) <> ''),
    CONSTRAINT archivos_clave_no_vacia CHECK (btrim(clave_almacenamiento) <> ''),
    CONSTRAINT archivos_tamano_positivo CHECK (tamano_bytes > 0),
    CONSTRAINT archivos_sha256_formato CHECK (
        sha256 IS NULL OR sha256 ~ '^[0-9A-Fa-f]{64}$'
    )
);

CREATE TABLE ticket_archivos (
    ticket_id       bigint NOT NULL
        REFERENCES tickets (id) ON DELETE RESTRICT,
    archivo_id      bigint NOT NULL
        REFERENCES archivos (id) ON DELETE RESTRICT,
    PRIMARY KEY (ticket_id, archivo_id)
);
CREATE INDEX ticket_archivos_archivo_idx ON ticket_archivos (archivo_id);

-- ---------------------------------------------------------------------------
-- Correcciones, errores de usuario e intervenciones fuera de ticket
-- ---------------------------------------------------------------------------

CREATE TABLE tipos_correccion (
    codigo          varchar(30) PRIMARY KEY,
    nombre          varchar(80) NOT NULL UNIQUE,
    CONSTRAINT tipos_correccion_codigo_no_vacio CHECK (btrim(codigo) <> '')
);

INSERT INTO tipos_correccion (codigo, nombre)
VALUES
    ('ERROR_USUARIO', 'Error de usuario'),
    ('AJUSTE_ADMINISTRATIVO', 'Ajuste administrativo'),
    ('CORRECCION_SISTEMA', 'Correccion de sistema')
ON CONFLICT (codigo) DO NOTHING;

CREATE TABLE estados_correccion (
    codigo          varchar(20) PRIMARY KEY,
    nombre          varchar(50) NOT NULL UNIQUE,
    CONSTRAINT estados_correccion_codigo_no_vacio CHECK (btrim(codigo) <> '')
);

INSERT INTO estados_correccion (codigo, nombre)
VALUES
    ('REGISTRADA', 'Registrada'),
    ('EN_REVISION', 'En revision'),
    ('COMPLETADA', 'Completada'),
    ('ANULADA', 'Anulada')
ON CONFLICT (codigo) DO NOTHING;

CREATE TABLE correcciones (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_caso                 varchar(30) NOT NULL UNIQUE,
    tipo_codigo                 varchar(30) NOT NULL
        REFERENCES tipos_correccion (codigo) ON DELETE RESTRICT,
    estado_codigo               varchar(20) NOT NULL DEFAULT 'REGISTRADA'
        REFERENCES estados_correccion (codigo) ON DELETE RESTRICT,
    activo_id                   bigint NOT NULL
        REFERENCES activos (id) ON DELETE RESTRICT,
    usuario_involucrado_id      bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    titulo                      varchar(180) NOT NULL,
    descripcion                 text NOT NULL,
    accion_aplicada             text,
    resultado                   text,
    intervenido_en              timestamptz NOT NULL DEFAULT now(),
    creado_por_usuario_id       bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_por_rol_id           smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    actualizado_por_usuario_id  bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actualizado_por_rol_id      smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en                   timestamptz NOT NULL DEFAULT now(),
    actualizado_en              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT correcciones_numero_no_vacio CHECK (btrim(numero_caso) <> ''),
    CONSTRAINT correcciones_titulo_no_vacio CHECK (btrim(titulo) <> ''),
    CONSTRAINT correcciones_descripcion_no_vacia CHECK (btrim(descripcion) <> ''),
    CONSTRAINT correcciones_fechas_coherentes CHECK (actualizado_en >= creado_en)
);
CREATE INDEX correcciones_activo_fecha_idx
    ON correcciones (activo_id, intervenido_en DESC);
CREATE INDEX correcciones_usuario_fecha_idx
    ON correcciones (usuario_involucrado_id, intervenido_en DESC);
CREATE INDEX correcciones_tipo_estado_idx
    ON correcciones (tipo_codigo, estado_codigo);

CREATE TABLE correccion_eventos (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    correccion_id           bigint NOT NULL
        REFERENCES correcciones (id) ON DELETE RESTRICT,
    estado_anterior_codigo  varchar(20)
        REFERENCES estados_correccion (codigo) ON DELETE RESTRICT,
    estado_nuevo_codigo     varchar(20) NOT NULL
        REFERENCES estados_correccion (codigo) ON DELETE RESTRICT,
    detalle                 text,
    actor_usuario_id        bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actor_rol_id            smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    ocurrido_en             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT correccion_eventos_estados_distintos CHECK (
        estado_anterior_codigo IS NULL
        OR estado_anterior_codigo <> estado_nuevo_codigo
    )
);
CREATE INDEX correccion_eventos_caso_fecha_idx
    ON correccion_eventos (correccion_id, ocurrido_en, id);

CREATE TABLE correccion_archivos (
    correccion_id   bigint NOT NULL
        REFERENCES correcciones (id) ON DELETE RESTRICT,
    archivo_id      bigint NOT NULL
        REFERENCES archivos (id) ON DELETE RESTRICT,
    etapa_evidencia varchar(10) NOT NULL,
    PRIMARY KEY (correccion_id, archivo_id),
    CONSTRAINT correccion_archivos_etapa_valida
        CHECK (etapa_evidencia IN ('ANTES', 'DESPUES', 'OTRA'))
);
CREATE INDEX correccion_archivos_archivo_idx ON correccion_archivos (archivo_id);

-- ---------------------------------------------------------------------------
-- Mantenimiento preventivo y listas de verificacion
-- ---------------------------------------------------------------------------

CREATE TABLE planes_mantenimiento (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre                      varchar(160) NOT NULL,
    descripcion                 text,
    activo_id                   bigint
        REFERENCES activos (id) ON DELETE RESTRICT,
    categoria_activo_id         smallint
        REFERENCES categorias_activo (id) ON DELETE RESTRICT,
    intervalo                   integer NOT NULL,
    unidad_intervalo            varchar(10) NOT NULL,
    proxima_ejecucion           date,
    activo                      boolean NOT NULL DEFAULT true,
    creado_por_usuario_id       bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_por_rol_id           smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    actualizado_por_usuario_id  bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actualizado_por_rol_id      smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en                   timestamptz NOT NULL DEFAULT now(),
    actualizado_en              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT planes_nombre_no_vacio CHECK (btrim(nombre) <> ''),
    CONSTRAINT planes_intervalo_positivo CHECK (intervalo > 0),
    CONSTRAINT planes_unidad_valida
        CHECK (unidad_intervalo IN ('DIA', 'SEMANA', 'MES', 'ANIO')),
    CONSTRAINT planes_objetivo_exclusivo CHECK (
        (activo_id IS NOT NULL AND categoria_activo_id IS NULL)
        OR
        (activo_id IS NULL AND categoria_activo_id IS NOT NULL)
    ),
    CONSTRAINT planes_fechas_coherentes CHECK (actualizado_en >= creado_en)
);
CREATE INDEX planes_activo_proxima_idx
    ON planes_mantenimiento (proxima_ejecucion)
    WHERE activo = true;
CREATE INDEX planes_categoria_activo_idx
    ON planes_mantenimiento (categoria_activo_id)
    WHERE activo = true AND categoria_activo_id IS NOT NULL;

CREATE TABLE plan_checklist_items (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plan_id             bigint NOT NULL
        REFERENCES planes_mantenimiento (id) ON DELETE RESTRICT,
    descripcion         varchar(300) NOT NULL,
    orden               smallint NOT NULL,
    obligatorio         boolean NOT NULL DEFAULT true,
    activo              boolean NOT NULL DEFAULT true,
    CONSTRAINT plan_checklist_descripcion_no_vacia CHECK (btrim(descripcion) <> ''),
    CONSTRAINT plan_checklist_orden_positivo CHECK (orden > 0),
    CONSTRAINT plan_checklist_orden_uq UNIQUE (plan_id, orden),
    CONSTRAINT plan_checklist_plan_id_uq UNIQUE (plan_id, id)
);

CREATE TABLE ejecuciones_mantenimiento (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plan_id                     bigint NOT NULL
        REFERENCES planes_mantenimiento (id) ON DELETE RESTRICT,
    activo_id                   bigint NOT NULL
        REFERENCES activos (id) ON DELETE RESTRICT,
    estado_codigo               varchar(20) NOT NULL DEFAULT 'PROGRAMADO',
    programado_para             timestamptz NOT NULL,
    iniciado_en                 timestamptz,
    completado_en               timestamptz,
    notas                       text,
    realizado_por_usuario_id    bigint
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_por_usuario_id       bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_por_rol_id           smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    actualizado_por_usuario_id bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actualizado_por_rol_id      smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en                   timestamptz NOT NULL DEFAULT now(),
    actualizado_en              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ejecuciones_estado_valido
        CHECK (estado_codigo IN ('PROGRAMADO', 'EN_PROCESO', 'COMPLETADO', 'CANCELADO')),
    CONSTRAINT ejecuciones_fechas_coherentes CHECK (
        actualizado_en >= creado_en
        AND (completado_en IS NULL OR (iniciado_en IS NOT NULL AND completado_en >= iniciado_en))
    ),
    CONSTRAINT ejecuciones_completado_coherente CHECK (
        (estado_codigo = 'COMPLETADO' AND completado_en IS NOT NULL
            AND realizado_por_usuario_id IS NOT NULL)
        OR
        (estado_codigo <> 'COMPLETADO' AND completado_en IS NULL)
    ),
    CONSTRAINT ejecuciones_plan_id_uq UNIQUE (plan_id, id)
);
CREATE INDEX ejecuciones_activo_fecha_idx
    ON ejecuciones_mantenimiento (activo_id, programado_para DESC);
CREATE INDEX ejecuciones_estado_fecha_idx
    ON ejecuciones_mantenimiento (estado_codigo, programado_para);
CREATE INDEX ejecuciones_plan_idx
    ON ejecuciones_mantenimiento (plan_id, programado_para);

CREATE TABLE mantenimiento_checklist_resultados (
    plan_id             bigint NOT NULL,
    ejecucion_id        bigint NOT NULL,
    checklist_item_id   bigint NOT NULL,
    cumplido            boolean NOT NULL,
    observacion         text,
    registrado_por_usuario_id bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    registrado_por_rol_id smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    registrado_en       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (ejecucion_id, checklist_item_id),
    CONSTRAINT resultados_ejecucion_plan_fk
        FOREIGN KEY (plan_id, ejecucion_id)
        REFERENCES ejecuciones_mantenimiento (plan_id, id) ON DELETE RESTRICT,
    CONSTRAINT resultados_item_plan_fk
        FOREIGN KEY (plan_id, checklist_item_id)
        REFERENCES plan_checklist_items (plan_id, id) ON DELETE RESTRICT
);
CREATE INDEX mantenimiento_checklist_item_idx
    ON mantenimiento_checklist_resultados (checklist_item_id);

-- ---------------------------------------------------------------------------
-- Notas internas, base de conocimientos y sus adjuntos
-- ---------------------------------------------------------------------------

CREATE TABLE notas_internas (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contenido           text NOT NULL,
    activo_id           bigint
        REFERENCES activos (id) ON DELETE RESTRICT,
    ticket_id           bigint
        REFERENCES tickets (id) ON DELETE RESTRICT,
    autor_usuario_id    bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    autor_rol_id        smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT notas_contenido_no_vacio CHECK (btrim(contenido) <> '')
);
CREATE INDEX notas_activo_fecha_idx
    ON notas_internas (activo_id, creado_en DESC)
    WHERE activo_id IS NOT NULL;
CREATE INDEX notas_ticket_fecha_idx
    ON notas_internas (ticket_id, creado_en DESC)
    WHERE ticket_id IS NOT NULL;

CREATE TABLE articulos_conocimiento (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    titulo                      varchar(200) NOT NULL,
    resumen                     varchar(500),
    contenido                   text NOT NULL,
    categoria                   varchar(100),
    publicado                   boolean NOT NULL DEFAULT false,
    creado_por_usuario_id       bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    creado_por_rol_id           smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    actualizado_por_usuario_id  bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actualizado_por_rol_id      smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    creado_en                   timestamptz NOT NULL DEFAULT now(),
    actualizado_en              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT articulos_titulo_no_vacio CHECK (btrim(titulo) <> ''),
    CONSTRAINT articulos_contenido_no_vacio CHECK (btrim(contenido) <> ''),
    CONSTRAINT articulos_fechas_coherentes CHECK (actualizado_en >= creado_en)
);
CREATE INDEX articulos_publicados_categoria_idx
    ON articulos_conocimiento (categoria, actualizado_en DESC)
    WHERE publicado = true;

CREATE TABLE articulo_archivos (
    articulo_id bigint NOT NULL
        REFERENCES articulos_conocimiento (id) ON DELETE RESTRICT,
    archivo_id  bigint NOT NULL
        REFERENCES archivos (id) ON DELETE RESTRICT,
    PRIMARY KEY (articulo_id, archivo_id)
);
CREATE INDEX articulo_archivos_archivo_idx ON articulo_archivos (archivo_id);

CREATE TABLE nota_archivos (
    nota_id     bigint NOT NULL
        REFERENCES notas_internas (id) ON DELETE RESTRICT,
    archivo_id  bigint NOT NULL
        REFERENCES archivos (id) ON DELETE RESTRICT,
    PRIMARY KEY (nota_id, archivo_id)
);
CREATE INDEX nota_archivos_archivo_idx ON nota_archivos (archivo_id);

-- ---------------------------------------------------------------------------
-- Historia clinica del activo y auditoria de acciones sensibles
-- ---------------------------------------------------------------------------

CREATE TABLE historial_activos (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    activo_id                   bigint NOT NULL
        REFERENCES activos (id) ON DELETE RESTRICT,
    tipo_evento                 varchar(20) NOT NULL,
    ticket_id                   bigint
        REFERENCES tickets (id) ON DELETE RESTRICT,
    correccion_id               bigint
        REFERENCES correcciones (id) ON DELETE RESTRICT,
    ejecucion_mantenimiento_id  bigint
        REFERENCES ejecuciones_mantenimiento (id) ON DELETE RESTRICT,
    resumen                     text NOT NULL,
    actor_usuario_id            bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actor_rol_id                smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    ocurrido_en                 timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT historial_activo_tipo_valido
        CHECK (tipo_evento IN ('TICKET', 'CORRECCION', 'MANTENIMIENTO')),
    CONSTRAINT historial_activo_resumen_no_vacio CHECK (btrim(resumen) <> ''),
    CONSTRAINT historial_activo_origen_exclusivo CHECK (
        (ticket_id IS NOT NULL)::integer
        + (correccion_id IS NOT NULL)::integer
        + (ejecucion_mantenimiento_id IS NOT NULL)::integer = 1
    ),
    CONSTRAINT historial_activo_tipo_origen CHECK (
        (tipo_evento = 'TICKET' AND ticket_id IS NOT NULL
            AND correccion_id IS NULL AND ejecucion_mantenimiento_id IS NULL)
        OR
        (tipo_evento = 'CORRECCION' AND correccion_id IS NOT NULL
            AND ticket_id IS NULL AND ejecucion_mantenimiento_id IS NULL)
        OR
        (tipo_evento = 'MANTENIMIENTO' AND ejecucion_mantenimiento_id IS NOT NULL
            AND ticket_id IS NULL AND correccion_id IS NULL)
    )
);
CREATE INDEX historial_activos_fecha_idx
    ON historial_activos (activo_id, ocurrido_en DESC, id DESC);
CREATE UNIQUE INDEX historial_activos_ticket_uq
    ON historial_activos (ticket_id)
    WHERE ticket_id IS NOT NULL;
CREATE UNIQUE INDEX historial_activos_correccion_uq
    ON historial_activos (correccion_id)
    WHERE correccion_id IS NOT NULL;
CREATE UNIQUE INDEX historial_activos_mantenimiento_uq
    ON historial_activos (ejecucion_mantenimiento_id)
    WHERE ejecucion_mantenimiento_id IS NOT NULL;

CREATE TABLE auditoria_cambios (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entidad             varchar(40) NOT NULL,
    registro_id         bigint NOT NULL,
    accion              varchar(20) NOT NULL,
    motivo              text NOT NULL,
    valores_anteriores  jsonb,
    valores_nuevos      jsonb,
    actor_usuario_id    bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    actor_rol_id        smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    ocurrido_en         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT auditoria_entidad_valida CHECK (
        entidad IN ('USUARIO', 'ACTIVO', 'TICKET', 'CORRECCION', 'PLAN_MANTENIMIENTO')
    ),
    CONSTRAINT auditoria_accion_valida CHECK (
        accion IN ('CREACION', 'ACTUALIZACION', 'ANULACION', 'CORRECCION')
    ),
    CONSTRAINT auditoria_registro_positivo CHECK (registro_id > 0),
    CONSTRAINT auditoria_motivo_no_vacio CHECK (btrim(motivo) <> ''),
    CONSTRAINT auditoria_valores_presentes CHECK (
        valores_anteriores IS NOT NULL OR valores_nuevos IS NOT NULL
    )
);
CREATE INDEX auditoria_entidad_registro_fecha_idx
    ON auditoria_cambios (entidad, registro_id, ocurrido_en DESC);
CREATE INDEX auditoria_actor_fecha_idx
    ON auditoria_cambios (actor_usuario_id, ocurrido_en DESC);

CREATE TABLE exportaciones_reportes (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tipo_reporte            varchar(30) NOT NULL,
    formato                 varchar(10) NOT NULL,
    filtros_aplicados       jsonb NOT NULL DEFAULT '{}'::jsonb,
    correccion_id           bigint
        REFERENCES correcciones (id) ON DELETE RESTRICT,
    archivo_id              bigint
        REFERENCES archivos (id) ON DELETE RESTRICT,
    generado_por_usuario_id bigint NOT NULL
        REFERENCES usuarios (id) ON DELETE RESTRICT,
    generado_por_rol_id     smallint NOT NULL
        REFERENCES roles (id) ON DELETE RESTRICT,
    generado_en             timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT exportaciones_tipo_valido CHECK (
        tipo_reporte IN ('TICKETS', 'INVENTARIO', 'CORRECCIONES', 'MANTENIMIENTO', 'METRICAS')
    ),
    CONSTRAINT exportaciones_formato_valido CHECK (
        formato IN ('PDF', 'CSV', 'XLSX')
    )
);
CREATE INDEX exportaciones_usuario_fecha_idx
    ON exportaciones_reportes (generado_por_usuario_id, generado_en DESC);

-- ---------------------------------------------------------------------------
-- Vistas de consulta para paneles y reportes. No duplican datos transaccionales.
-- ---------------------------------------------------------------------------

CREATE VIEW vw_metricas_mensuales AS
WITH creados AS (
    SELECT date_trunc('month', t.creado_en)::date AS mes, count(*) AS cantidad
    FROM tickets AS t
    WHERE coalesce((
        SELECT e.accion FROM eventos_eliminacion AS e
        WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
        ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
    ), '') <> 'ELIMINAR'
    GROUP BY date_trunc('month', creado_en)::date
),
resueltos AS (
    SELECT
        date_trunc('month', ev.ocurrido_en)::date AS mes,
        count(*) AS cantidad,
        round(
            (avg(extract(epoch FROM (ev.ocurrido_en - t.creado_en)) / 3600))::numeric,
            2
        ) AS horas_promedio
    FROM ticket_eventos AS ev
    JOIN tickets AS t ON t.id = ev.ticket_id
    WHERE ev.tipo_evento = 'ESTADO'
      AND ev.estado_nuevo_codigo = 'RESUELTO'
      AND coalesce((
          SELECT e.accion FROM eventos_eliminacion AS e
          WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
          ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
      ), '') <> 'ELIMINAR'
    GROUP BY date_trunc('month', ev.ocurrido_en)::date
),
cerrados AS (
    SELECT date_trunc('month', ev.ocurrido_en)::date AS mes, count(*) AS cantidad
    FROM ticket_eventos AS ev
    JOIN tickets AS t ON t.id = ev.ticket_id
    WHERE ev.tipo_evento = 'ESTADO'
      AND ev.estado_nuevo_codigo = 'CERRADO'
      AND coalesce((
          SELECT e.accion FROM eventos_eliminacion AS e
          WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
          ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
      ), '') <> 'ELIMINAR'
    GROUP BY date_trunc('month', ocurrido_en)::date
),
meses AS (
    SELECT mes FROM creados
    UNION
    SELECT mes FROM resueltos
    UNION
    SELECT mes FROM cerrados
)
SELECT
    m.mes,
    coalesce(c.cantidad, 0) AS tickets_creados,
    coalesce(r.cantidad, 0) AS tickets_resueltos,
    coalesce(cl.cantidad, 0) AS tickets_cerrados,
    r.horas_promedio AS horas_promedio_resolucion
FROM meses AS m
LEFT JOIN creados AS c ON c.mes = m.mes
LEFT JOIN resueltos AS r ON r.mes = m.mes
LEFT JOIN cerrados AS cl ON cl.mes = m.mes;

CREATE VIEW vw_tickets_visibles AS
SELECT t.*
FROM tickets AS t
WHERE coalesce(
    (
        SELECT e.accion
        FROM eventos_eliminacion AS e
        WHERE e.entidad = 'TICKET'
          AND e.registro_id = t.id
        ORDER BY e.ocurrido_en DESC, e.id DESC
        LIMIT 1
    ),
    ''
) <> 'ELIMINAR';

CREATE VIEW vw_fallas_recurrentes_departamento AS
SELECT
    coalesce(t.departamento_afectado, a.departamento, 'Sin departamento') AS departamento,
    coalesce(t.categoria_falla, 'Sin categoria') AS categoria_falla,
    lower(btrim(t.titulo)) AS tipo_falla,
    count(*) AS cantidad_tickets,
    min(t.creado_en) AS primera_ocurrencia,
    max(t.creado_en) AS ultima_ocurrencia
FROM tickets AS t
LEFT JOIN activos AS a ON a.id = t.activo_id
WHERE coalesce((
    SELECT e.accion
    FROM eventos_eliminacion AS e
    WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
    ORDER BY e.ocurrido_en DESC, e.id DESC
    LIMIT 1
), '') <> 'ELIMINAR'
GROUP BY
    coalesce(t.departamento_afectado, a.departamento, 'Sin departamento'),
    coalesce(t.categoria_falla, 'Sin categoria'),
    lower(btrim(t.titulo))
HAVING count(*) > 1;

CREATE VIEW vw_carga_trabajo_administrador AS
SELECT
    u.id AS administrador_id,
    u.nombre_usuario,
    u.nombres,
    u.apellidos,
    count(t.id) FILTER (
        WHERE t.estado_codigo NOT IN ('RESUELTO', 'CERRADO')
    ) AS tickets_abiertos,
    count(t.id) FILTER (WHERE t.estado_codigo = 'RESUELTO') AS tickets_resueltos,
    count(t.id) FILTER (WHERE t.estado_codigo = 'CERRADO') AS tickets_cerrados
FROM usuarios AS u
JOIN usuarios_roles AS ur
    ON ur.usuario_id = u.id
   AND ur.revocado_en IS NULL
JOIN roles AS r
    ON r.id = ur.rol_id
   AND r.codigo = 'ADMINISTRADOR'
LEFT JOIN tickets AS t
    ON t.administrador_asignado_id = u.id
   AND coalesce((
       SELECT e.accion FROM eventos_eliminacion AS e
       WHERE e.entidad = 'TICKET' AND e.registro_id = t.id
       ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
   ), '') <> 'ELIMINAR'
WHERE u.activo = true
GROUP BY u.id, u.nombre_usuario, u.nombres, u.apellidos;

CREATE VIEW vw_salud_inventario AS
SELECT
    c.codigo AS categoria_codigo,
    c.nombre AS categoria,
    count(a.id) FILTER (WHERE a.activo = true) AS activos_registrados,
    count(a.id) FILTER (
        WHERE a.activo = true AND a.estado_operativo = 'OPERATIVO'
    ) AS operativos,
    count(a.id) FILTER (
        WHERE a.activo = true AND a.estado_operativo = 'EN_MANTENIMIENTO'
    ) AS en_mantenimiento,
    count(a.id) FILTER (
        WHERE a.activo = true AND a.estado_operativo = 'FUERA_DE_SERVICIO'
    ) AS fuera_de_servicio
FROM categorias_activo AS c
LEFT JOIN activos AS a
    ON a.categoria_id = c.id
   AND coalesce((
       SELECT e.accion FROM eventos_eliminacion AS e
       WHERE e.entidad = 'ACTIVO' AND e.registro_id = a.id
       ORDER BY e.ocurrido_en DESC, e.id DESC LIMIT 1
   ), '') <> 'ELIMINAR'
GROUP BY c.id, c.codigo, c.nombre;

-- ---------------------------------------------------------------------------
-- Triggers: fechas de modificacion, transiciones y bitacoras append-only
-- ---------------------------------------------------------------------------

CREATE FUNCTION establecer_fecha_actualizacion()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.actualizado_en := now();
    RETURN NEW;
END;
$$;

CREATE FUNCTION usuario_tiene_rol_activo(
    p_usuario_id bigint,
    p_rol_id smallint,
    p_codigo_rol varchar
)
RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM usuarios AS u
        JOIN usuarios_roles AS ur ON ur.usuario_id = u.id
        JOIN roles AS r ON r.id = ur.rol_id
        WHERE u.id = p_usuario_id
          AND u.activo = true
          AND ur.rol_id = p_rol_id
          AND ur.revocado_en IS NULL
          AND r.codigo = p_codigo_rol
    );
$$;

CREATE FUNCTION validar_rol_y_cedula_usuario()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    codigo_rol varchar(30);
    cedula_usuario varchar(8);
    otro_administrador boolean;
BEGIN
    SELECT codigo INTO codigo_rol
    FROM roles
    WHERE id = NEW.rol_id;

    SELECT cedula INTO cedula_usuario
    FROM usuarios
    WHERE id = NEW.usuario_id;

    IF NEW.revocado_en IS NULL AND codigo_rol = 'USUARIO_NORMAL'
       AND cedula_usuario = '28779488' THEN
        RAISE EXCEPTION 'La cedula 28779488 esta reservada para el administrador inicial.';
    END IF;

    IF codigo_rol = 'ADMINISTRADOR' THEN
        SELECT EXISTS (
            SELECT 1
            FROM usuarios_roles AS ur
            JOIN roles AS r ON r.id = ur.rol_id
            WHERE r.codigo = 'ADMINISTRADOR'
              AND ur.revocado_en IS NULL
              AND ur.usuario_id <> NEW.usuario_id
        ) INTO otro_administrador;

        IF NEW.revocado_en IS NULL
           AND NOT otro_administrador
           AND cedula_usuario <> '28779488' THEN
            RAISE EXCEPTION 'El administrador inicial debe tener cedula 28779488.';
        END IF;

        IF TG_OP = 'UPDATE'
           AND OLD.revocado_en IS NULL
           AND NEW.revocado_en IS NOT NULL
           AND NOT otro_administrador THEN
            RAISE EXCEPTION 'No se puede revocar el ultimo administrador activo.';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER usuarios_roles_validar_cedula_y_admin
BEFORE INSERT OR UPDATE ON usuarios_roles
FOR EACH ROW EXECUTE FUNCTION validar_rol_y_cedula_usuario();

CREATE FUNCTION proteger_cedula_administrador_inicial()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.cedula = '28779488' AND NEW.cedula <> OLD.cedula THEN
        RAISE EXCEPTION 'La cedula reservada del administrador inicial no se puede cambiar.';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER usuarios_cedula_inicial_inmutable
BEFORE UPDATE OF cedula ON usuarios
FOR EACH ROW EXECUTE FUNCTION proteger_cedula_administrador_inicial();

CREATE FUNCTION validar_administrador_inicial_al_confirmar()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.cedula = '28779488'
       AND NOT EXISTS (
           SELECT 1
           FROM usuarios_roles AS ur
           JOIN roles AS r ON r.id = ur.rol_id
           WHERE ur.usuario_id = NEW.id
             AND r.codigo = 'ADMINISTRADOR'
             AND ur.revocado_en IS NULL
       ) THEN
        RAISE EXCEPTION 'La cedula 28779488 solo puede pertenecer al administrador inicial.';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER usuarios_validar_admin_inicial
AFTER INSERT OR UPDATE ON usuarios
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION validar_administrador_inicial_al_confirmar();

CREATE TRIGGER usuarios_actualizar_fecha
BEFORE UPDATE ON usuarios
FOR EACH ROW EXECUTE FUNCTION establecer_fecha_actualizacion();
CREATE TRIGGER activos_actualizar_fecha
BEFORE UPDATE ON activos
FOR EACH ROW EXECUTE FUNCTION establecer_fecha_actualizacion();
CREATE TRIGGER tickets_actualizar_fecha
BEFORE UPDATE ON tickets
FOR EACH ROW EXECUTE FUNCTION establecer_fecha_actualizacion();
CREATE TRIGGER correcciones_actualizar_fecha
BEFORE UPDATE ON correcciones
FOR EACH ROW EXECUTE FUNCTION establecer_fecha_actualizacion();
CREATE TRIGGER planes_actualizar_fecha
BEFORE UPDATE ON planes_mantenimiento
FOR EACH ROW EXECUTE FUNCTION establecer_fecha_actualizacion();
CREATE TRIGGER ejecuciones_actualizar_fecha
BEFORE UPDATE ON ejecuciones_mantenimiento
FOR EACH ROW EXECUTE FUNCTION establecer_fecha_actualizacion();
CREATE TRIGGER articulos_actualizar_fecha
BEFORE UPDATE ON articulos_conocimiento
FOR EACH ROW EXECUTE FUNCTION establecer_fecha_actualizacion();

CREATE FUNCTION validar_transicion_ticket()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    administrador_role_id smallint;
    usuario_normal_role_id smallint;
    departamento_activo varchar(120);
BEGIN
    SELECT id INTO administrador_role_id
    FROM roles
    WHERE codigo = 'ADMINISTRADOR';
    SELECT id INTO usuario_normal_role_id
    FROM roles
    WHERE codigo = 'USUARIO_NORMAL';

    IF TG_OP = 'INSERT' THEN
        IF NEW.estado_codigo <> 'ABIERTO' THEN
            RAISE EXCEPTION 'Un ticket nuevo debe iniciar en estado ABIERTO.';
        END IF;
        IF NEW.calificacion_usuario IS NOT NULL
           OR NEW.calificado_por_usuario_id IS NOT NULL
           OR NEW.calificado_en IS NOT NULL THEN
            RAISE EXCEPTION 'La calificacion se registra despues del cierre.';
        END IF;
        IF NEW.creado_por_usuario_id IS DISTINCT FROM NEW.actualizado_por_usuario_id
           OR NEW.creado_por_rol_id IS DISTINCT FROM NEW.actualizado_por_rol_id
           OR NOT usuario_tiene_rol_activo(
               NEW.creado_por_usuario_id,
               NEW.creado_por_rol_id,
               CASE NEW.creado_por_rol_id
                   WHEN administrador_role_id THEN 'ADMINISTRADOR'
                   WHEN usuario_normal_role_id THEN 'USUARIO_NORMAL'
                   ELSE ''
               END
           ) THEN
            RAISE EXCEPTION 'El creador debe tener el rol indicado activo.';
        END IF;
        IF NEW.creado_por_rol_id = usuario_normal_role_id THEN
            IF NEW.creado_por_usuario_id IS DISTINCT FROM NEW.solicitante_id
               OR NEW.administrador_asignado_id IS NOT NULL
               OR NEW.prioridad_codigo <> 'MEDIA'
               OR NEW.solucion IS NOT NULL THEN
                RAISE EXCEPTION 'El usuario normal solo puede registrar su solicitud inicial.';
            END IF;
        ELSIF NEW.creado_por_rol_id <> administrador_role_id THEN
            RAISE EXCEPTION 'Solo un administrador o usuario normal puede crear tickets.';
        END IF;
        IF NEW.departamento_afectado IS NULL THEN
            SELECT departamento INTO departamento_activo
            FROM activos
            WHERE id = NEW.activo_id;
            NEW.departamento_afectado := departamento_activo;
        END IF;
    ELSE
        IF NEW.actualizado_por_rol_id = administrador_role_id
           AND usuario_tiene_rol_activo(
               NEW.actualizado_por_usuario_id,
               NEW.actualizado_por_rol_id,
               'ADMINISTRADOR'
           ) THEN
            IF NEW.calificacion_usuario IS DISTINCT FROM OLD.calificacion_usuario
               OR NEW.comentario_calificacion IS DISTINCT FROM OLD.comentario_calificacion
               OR NEW.calificado_por_usuario_id IS DISTINCT FROM OLD.calificado_por_usuario_id
               OR NEW.calificado_en IS DISTINCT FROM OLD.calificado_en THEN
                RAISE EXCEPTION 'La calificacion del servicio solo puede registrarla el usuario solicitante.';
            END IF;
        ELSE
            IF NEW.actualizado_por_rol_id <> usuario_normal_role_id
               OR NEW.actualizado_por_usuario_id IS DISTINCT FROM NEW.solicitante_id
               OR NOT usuario_tiene_rol_activo(
                   NEW.actualizado_por_usuario_id,
                   NEW.actualizado_por_rol_id,
                   'USUARIO_NORMAL'
               )
               OR OLD.estado_codigo <> 'CERRADO'
               OR OLD.calificacion_usuario IS NOT NULL
               OR NEW.calificacion_usuario IS NULL
               OR NEW.calificado_por_usuario_id IS DISTINCT FROM NEW.solicitante_id
               OR (
                   to_jsonb(NEW) - ARRAY[
                       'calificacion_usuario',
                       'comentario_calificacion',
                       'calificado_por_usuario_id',
                       'calificado_en',
                       'actualizado_por_usuario_id',
                       'actualizado_por_rol_id',
                       'actualizado_en'
                   ]
               ) IS DISTINCT FROM (
                   to_jsonb(OLD) - ARRAY[
                       'calificacion_usuario',
                       'comentario_calificacion',
                       'calificado_por_usuario_id',
                       'calificado_en',
                       'actualizado_por_usuario_id',
                       'actualizado_por_rol_id',
                       'actualizado_en'
                   ]
               ) THEN
                RAISE EXCEPTION 'El usuario normal solo puede crear solicitudes y calificar sus tickets cerrados.';
            END IF;
            NEW.calificado_en := now();
        END IF;
    END IF;

    IF TG_OP = 'UPDATE' AND NEW.estado_codigo IS DISTINCT FROM OLD.estado_codigo THEN
        IF NOT EXISTS (
            SELECT 1
            FROM transiciones_ticket_permitidas AS tr
            WHERE tr.estado_origen_codigo = OLD.estado_codigo
              AND tr.estado_destino_codigo = NEW.estado_codigo
        ) THEN
            RAISE EXCEPTION 'Transicion de ticket no permitida: % -> %.',
                OLD.estado_codigo, NEW.estado_codigo;
        END IF;
        IF NEW.estado_codigo = 'RESUELTO' THEN
            IF NEW.solucion IS NULL OR btrim(NEW.solucion) = '' THEN
                RAISE EXCEPTION 'Debe registrar una solucion antes de resolver el ticket.';
            END IF;
            NEW.resuelto_en := now();
            NEW.cerrado_en := NULL;
            NEW.cerrado_por_usuario_id := NULL;
        ELSIF NEW.estado_codigo = 'CERRADO' THEN
            IF NEW.actualizado_por_rol_id IS DISTINCT FROM administrador_role_id
               OR NOT usuario_tiene_rol_activo(
                   NEW.actualizado_por_usuario_id,
                   NEW.actualizado_por_rol_id,
                   'ADMINISTRADOR'
               ) THEN
                RAISE EXCEPTION 'Solo un administrador activo puede cerrar el ticket.';
            END IF;
            NEW.cerrado_en := now();
            NEW.cerrado_por_usuario_id := NEW.actualizado_por_usuario_id;
            NEW.resuelto_en := coalesce(OLD.resuelto_en, now());
        ELSE
            NEW.resuelto_en := NULL;
            NEW.cerrado_en := NULL;
            NEW.cerrado_por_usuario_id := NULL;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER tickets_validar_transicion
BEFORE INSERT OR UPDATE ON tickets
FOR EACH ROW EXECUTE FUNCTION validar_transicion_ticket();

CREATE FUNCTION registrar_eventos_ticket()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO ticket_eventos (
            ticket_id, tipo_evento, estado_anterior_codigo, estado_nuevo_codigo,
            detalle, actor_usuario_id, actor_rol_id
        )
        VALUES (
            NEW.id, 'ESTADO', NULL, NEW.estado_codigo,
            'Creacion del ticket', NEW.creado_por_usuario_id, NEW.creado_por_rol_id
        );
    ELSE
        IF NEW.estado_codigo IS DISTINCT FROM OLD.estado_codigo THEN
            INSERT INTO ticket_eventos (
                ticket_id, tipo_evento, estado_anterior_codigo, estado_nuevo_codigo,
                detalle, actor_usuario_id, actor_rol_id
            )
            VALUES (
                NEW.id, 'ESTADO', OLD.estado_codigo, NEW.estado_codigo,
                'Cambio de estado', NEW.actualizado_por_usuario_id,
                NEW.actualizado_por_rol_id
            );
        END IF;
        IF NEW.administrador_asignado_id IS DISTINCT FROM OLD.administrador_asignado_id THEN
            INSERT INTO ticket_eventos (
                ticket_id, tipo_evento, asignado_anterior_id, asignado_nuevo_id,
                detalle, actor_usuario_id, actor_rol_id
            )
            VALUES (
                NEW.id, 'ASIGNACION', OLD.administrador_asignado_id,
                NEW.administrador_asignado_id, 'Cambio de asignacion',
                NEW.actualizado_por_usuario_id, NEW.actualizado_por_rol_id
            );
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER tickets_registrar_eventos
AFTER INSERT OR UPDATE ON tickets
FOR EACH ROW EXECUTE FUNCTION registrar_eventos_ticket();

CREATE FUNCTION registrar_evento_correccion()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO correccion_eventos (
            correccion_id, estado_anterior_codigo, estado_nuevo_codigo,
            detalle, actor_usuario_id, actor_rol_id
        )
        VALUES (
            NEW.id, NULL, NEW.estado_codigo, 'Registro del caso',
            NEW.creado_por_usuario_id, NEW.creado_por_rol_id
        );
    ELSIF NEW.estado_codigo IS DISTINCT FROM OLD.estado_codigo THEN
        INSERT INTO correccion_eventos (
            correccion_id, estado_anterior_codigo, estado_nuevo_codigo,
            detalle, actor_usuario_id, actor_rol_id
        )
        VALUES (
            NEW.id, OLD.estado_codigo, NEW.estado_codigo, 'Cambio de estado',
            NEW.actualizado_por_usuario_id, NEW.actualizado_por_rol_id
        );
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER correcciones_registrar_eventos
AFTER INSERT OR UPDATE ON correcciones
FOR EACH ROW EXECUTE FUNCTION registrar_evento_correccion();

CREATE FUNCTION impedir_edicion_bitacora()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'La bitacora es de solo insercion; registre un nuevo evento.';
END;
$$;

CREATE TRIGGER ticket_eventos_solo_insercion
BEFORE UPDATE OR DELETE ON ticket_eventos
FOR EACH ROW EXECUTE FUNCTION impedir_edicion_bitacora();
CREATE TRIGGER ticket_comentarios_solo_insercion
BEFORE UPDATE OR DELETE ON ticket_comentarios
FOR EACH ROW EXECUTE FUNCTION impedir_edicion_bitacora();
CREATE TRIGGER correccion_eventos_solo_insercion
BEFORE UPDATE OR DELETE ON correccion_eventos
FOR EACH ROW EXECUTE FUNCTION impedir_edicion_bitacora();
CREATE TRIGGER historial_activos_solo_insercion
BEFORE UPDATE OR DELETE ON historial_activos
FOR EACH ROW EXECUTE FUNCTION impedir_edicion_bitacora();
CREATE TRIGGER auditoria_cambios_solo_insercion
BEFORE UPDATE OR DELETE ON auditoria_cambios
FOR EACH ROW EXECUTE FUNCTION impedir_edicion_bitacora();
CREATE TRIGGER eventos_eliminacion_solo_insercion
BEFORE UPDATE OR DELETE ON eventos_eliminacion
FOR EACH ROW EXECUTE FUNCTION impedir_edicion_bitacora();

CREATE FUNCTION validar_auditoria_administrador()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    administrador_role_id smallint;
BEGIN
    SELECT id INTO administrador_role_id
    FROM roles
    WHERE codigo = 'ADMINISTRADOR';

    IF NEW.actor_rol_id IS DISTINCT FROM administrador_role_id
       OR NOT usuario_tiene_rol_activo(
           NEW.actor_usuario_id,
           NEW.actor_rol_id,
           'ADMINISTRADOR'
       ) THEN
        RAISE EXCEPTION 'La auditoria de cambios sensibles requiere un administrador activo.';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER auditoria_cambios_solo_administrador
BEFORE INSERT ON auditoria_cambios
FOR EACH ROW EXECUTE FUNCTION validar_auditoria_administrador();

CREATE FUNCTION validar_evento_eliminacion()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    actor_es_administrador boolean;
    actor_es_usuario_normal boolean;
    es_propietario_ticket boolean := false;
    registro_existe boolean := false;
    ultima_accion varchar(12);
BEGIN
    actor_es_administrador := usuario_tiene_rol_activo(
        NEW.actor_usuario_id, NEW.actor_rol_id, 'ADMINISTRADOR'
    );
    actor_es_usuario_normal := usuario_tiene_rol_activo(
        NEW.actor_usuario_id, NEW.actor_rol_id, 'USUARIO_NORMAL'
    );

    IF NOT actor_es_administrador AND NOT actor_es_usuario_normal THEN
        RAISE EXCEPTION 'El usuario no tiene un rol activo para eliminar registros.';
    END IF;

    CASE NEW.entidad
        WHEN 'USUARIO' THEN
            SELECT EXISTS (SELECT 1 FROM usuarios WHERE id = NEW.registro_id)
            INTO registro_existe;
        WHEN 'ACTIVO' THEN
            SELECT EXISTS (SELECT 1 FROM activos WHERE id = NEW.registro_id)
            INTO registro_existe;
        WHEN 'TICKET' THEN
            SELECT EXISTS (SELECT 1 FROM tickets WHERE id = NEW.registro_id)
            INTO registro_existe;
            SELECT EXISTS (
                SELECT 1 FROM tickets
                WHERE id = NEW.registro_id
                  AND solicitante_id = NEW.actor_usuario_id
            ) INTO es_propietario_ticket;
        WHEN 'TICKET_COMENTARIO' THEN
            SELECT EXISTS (
                SELECT 1 FROM ticket_comentarios WHERE id = NEW.registro_id
            ) INTO registro_existe;
        WHEN 'CORRECCION' THEN
            SELECT EXISTS (SELECT 1 FROM correcciones WHERE id = NEW.registro_id)
            INTO registro_existe;
        WHEN 'EJECUCION_MANTENIMIENTO' THEN
            SELECT EXISTS (
                SELECT 1 FROM ejecuciones_mantenimiento WHERE id = NEW.registro_id
            ) INTO registro_existe;
        WHEN 'PLAN_MANTENIMIENTO' THEN
            SELECT EXISTS (
                SELECT 1 FROM planes_mantenimiento WHERE id = NEW.registro_id
            ) INTO registro_existe;
        WHEN 'NOTA_INTERNA' THEN
            SELECT EXISTS (SELECT 1 FROM notas_internas WHERE id = NEW.registro_id)
            INTO registro_existe;
        WHEN 'ARTICULO_CONOCIMIENTO' THEN
            SELECT EXISTS (
                SELECT 1 FROM articulos_conocimiento WHERE id = NEW.registro_id
            ) INTO registro_existe;
        WHEN 'ARCHIVO' THEN
            SELECT EXISTS (SELECT 1 FROM archivos WHERE id = NEW.registro_id)
            INTO registro_existe;
    END CASE;

    IF NOT registro_existe THEN
        RAISE EXCEPTION 'No existe el registro indicado para eliminacion.';
    END IF;
    IF actor_es_usuario_normal AND (
        NEW.accion <> 'ELIMINAR'
        OR NEW.entidad <> 'TICKET'
        OR NOT es_propietario_ticket
    ) THEN
        RAISE EXCEPTION 'El usuario normal solo puede eliminar su propia solicitud.';
    END IF;

    SELECT accion INTO ultima_accion
    FROM eventos_eliminacion
    WHERE entidad = NEW.entidad
      AND registro_id = NEW.registro_id
    ORDER BY ocurrido_en DESC, id DESC
    LIMIT 1;

    IF NEW.accion = 'ELIMINAR' AND ultima_accion = 'ELIMINAR' THEN
        RAISE EXCEPTION 'El registro ya esta eliminado.';
    END IF;
    IF NEW.accion = 'RESTAURAR' AND ultima_accion IS DISTINCT FROM 'ELIMINAR' THEN
        RAISE EXCEPTION 'Solo se puede restaurar un registro eliminado.';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER eventos_eliminacion_validar_permisos
BEFORE INSERT ON eventos_eliminacion
FOR EACH ROW EXECUTE FUNCTION validar_evento_eliminacion();

CREATE FUNCTION validar_ejecucion_plan_activo()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    plan_asset_id bigint;
    plan_category_id smallint;
    actual_category_id smallint;
BEGIN
    SELECT pm.activo_id, pm.categoria_activo_id
    INTO plan_asset_id, plan_category_id
    FROM planes_mantenimiento AS pm
    WHERE pm.id = NEW.plan_id
      AND pm.activo = true;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'El plan de mantenimiento no existe o esta inactivo.';
    END IF;

    SELECT categoria_id INTO actual_category_id
    FROM activos
    WHERE id = NEW.activo_id
      AND activo = true;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'El activo no existe o esta inactivo.';
    END IF;

    IF plan_asset_id IS NOT NULL AND plan_asset_id <> NEW.activo_id THEN
        RAISE EXCEPTION 'El activo no corresponde al plan individual seleccionado.';
    END IF;
    IF plan_category_id IS NOT NULL AND plan_category_id <> actual_category_id THEN
        RAISE EXCEPTION 'La categoria del activo no corresponde al plan seleccionado.';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER ejecuciones_validar_plan_activo
BEFORE INSERT OR UPDATE OF plan_id, activo_id ON ejecuciones_mantenimiento
FOR EACH ROW EXECUTE FUNCTION validar_ejecucion_plan_activo();

CREATE FUNCTION validar_resultado_checklist()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    execution_plan_id bigint;
BEGIN
    SELECT plan_id INTO execution_plan_id
    FROM ejecuciones_mantenimiento
    WHERE id = NEW.ejecucion_id;

    IF execution_plan_id IS DISTINCT FROM NEW.plan_id THEN
        RAISE EXCEPTION 'El plan del resultado no coincide con la ejecucion.';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER resultados_validar_plan_checklist
BEFORE INSERT OR UPDATE ON mantenimiento_checklist_resultados
FOR EACH ROW EXECUTE FUNCTION validar_resultado_checklist();

CREATE FUNCTION validar_origen_historial_activo()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    origen_activo_id bigint;
BEGIN
    IF NEW.ticket_id IS NOT NULL THEN
        SELECT activo_id INTO origen_activo_id
        FROM tickets
        WHERE id = NEW.ticket_id;
    ELSIF NEW.correccion_id IS NOT NULL THEN
        SELECT activo_id INTO origen_activo_id
        FROM correcciones
        WHERE id = NEW.correccion_id;
    ELSE
        SELECT activo_id INTO origen_activo_id
        FROM ejecuciones_mantenimiento
        WHERE id = NEW.ejecucion_mantenimiento_id;
    END IF;

    IF origen_activo_id IS DISTINCT FROM NEW.activo_id THEN
        RAISE EXCEPTION 'El activo no coincide con el origen del evento de historial.';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER historial_activos_validar_origen
BEFORE INSERT ON historial_activos
FOR EACH ROW EXECUTE FUNCTION validar_origen_historial_activo();

CREATE FUNCTION registrar_historial_correccion_activo()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO historial_activos (
            activo_id, tipo_evento, correccion_id, resumen,
            actor_usuario_id, actor_rol_id, ocurrido_en
        )
        VALUES (
            NEW.activo_id, 'CORRECCION', NEW.id, NEW.titulo,
            NEW.creado_por_usuario_id, NEW.creado_por_rol_id, NEW.intervenido_en
        );
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER correcciones_historial_activo
AFTER INSERT ON correcciones
FOR EACH ROW EXECUTE FUNCTION registrar_historial_correccion_activo();

CREATE FUNCTION registrar_historial_ticket_activo()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.activo_id IS NOT NULL THEN
        INSERT INTO historial_activos (
            activo_id, tipo_evento, ticket_id, resumen,
            actor_usuario_id, actor_rol_id, ocurrido_en
        )
        VALUES (
            NEW.activo_id, 'TICKET', NEW.id, NEW.titulo,
            NEW.creado_por_usuario_id, NEW.creado_por_rol_id, NEW.creado_en
        );
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER tickets_historial_activo
AFTER INSERT ON tickets
FOR EACH ROW EXECUTE FUNCTION registrar_historial_ticket_activo();

CREATE FUNCTION registrar_historial_mantenimiento_completado()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.estado_codigo = 'COMPLETADO' THEN
        IF TG_OP = 'UPDATE' THEN
            IF OLD.estado_codigo = 'COMPLETADO' THEN
                RETURN NEW;
            END IF;
        END IF;
        INSERT INTO historial_activos (
            activo_id, tipo_evento, ejecucion_mantenimiento_id, resumen,
            actor_usuario_id, actor_rol_id, ocurrido_en
        )
        VALUES (
            NEW.activo_id, 'MANTENIMIENTO', NEW.id,
            coalesce(NEW.notas, 'Mantenimiento preventivo completado'),
            coalesce(NEW.realizado_por_usuario_id, NEW.actualizado_por_usuario_id),
            NEW.actualizado_por_rol_id,
            coalesce(NEW.completado_en, now())
        );
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER ejecuciones_historial_activo
AFTER INSERT OR UPDATE ON ejecuciones_mantenimiento
FOR EACH ROW EXECUTE FUNCTION registrar_historial_mantenimiento_completado();

-- Comentarios de esquema para documentar relaciones semanticas importantes.
COMMENT ON TABLE usuarios IS
    'Cuentas de personas; cedula identifica al miembro y contrasena_hash guarda un hash seguro, nunca texto plano.';
COMMENT ON COLUMN usuarios.cedula IS
    'Identificacion numerica exacta de 8 digitos; 28779488 se reserva para el administrador inicial.';
COMMENT ON COLUMN usuarios.nombre_usuario IS
    'Identificador de acceso; se autentica junto con la contraseña, nunca se sustituye por el rol elegido en pantalla.';
COMMENT ON COLUMN usuarios.intentos_fallidos_login IS
    'Contador para bloqueo temporal gestionado por el caso de uso de autenticacion.';
COMMENT ON COLUMN usuarios.bloqueado_hasta IS
    'Fin del bloqueo temporal tras intentos fallidos de autenticacion.';
COMMENT ON TABLE usuarios_roles IS
    'Asignacion temporal de roles; revocar no elimina el historial de permisos.';
COMMENT ON TABLE activos IS
    'Inventario con ficha tecnica, ubicacion, usuario responsable y auditoria de cambios.';
COMMENT ON TABLE tickets IS
    'Incidentes con activo opcional, solicitante, prioridad, estado y responsables.';
COMMENT ON TABLE ticket_eventos IS
    'Bitacora append-only de estados y asignaciones, con autor, rol y fecha.';
COMMENT ON TABLE archivos IS
    'Metadatos y referencia de almacenamiento; no contiene el binario adjunto.';
COMMENT ON TABLE correcciones IS
    'Casos directos de intervencion asociados obligatoriamente a activo y usuario involucrado.';
COMMENT ON TABLE historial_activos IS
    'Linea cronologica de tickets, correcciones y mantenimientos de cada activo.';
COMMENT ON TABLE auditoria_cambios IS
    'Auditoria inmutable para correcciones sensibles; la aplicacion restringe su uso a administradores.';
COMMENT ON TABLE eventos_eliminacion IS
    'Registro append-only de eliminaciones logicas/restauraciones, sin borrar datos ni historial.';
COMMENT ON VIEW vw_tickets_visibles IS
    'Tickets no eliminados logicamente; la tabla tickets conserva el historial completo.';
COMMENT ON TABLE exportaciones_reportes IS
    'Registro de exportaciones PDF/CSV/XLSX con filtros, archivo resultante y autor.';
COMMENT ON VIEW vw_metricas_mensuales IS
    'Agregados mensuales de tickets creados, resueltos, cerrados y tiempo de resolucion.';
COMMENT ON VIEW vw_fallas_recurrentes_departamento IS
    'Reincidencia agrupada por departamento y tipo/categoria de falla.';
COMMENT ON VIEW vw_carga_trabajo_administrador IS
    'Carga de tickets por administrador responsable y estado.';
COMMENT ON VIEW vw_salud_inventario IS
    'Conteo de activos operativos, en mantenimiento y fuera de servicio por categoria.';

COMMIT;
