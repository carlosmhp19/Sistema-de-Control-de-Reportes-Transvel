-- Esquema inicial para el Sistema de Gestion de Reportes de Mantenimiento.
-- Compatible con PostgreSQL 12 o superior.

BEGIN;

CREATE TABLE empleados (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo_empleado     varchar(30) NOT NULL UNIQUE,
    nombres             varchar(100) NOT NULL,
    apellidos           varchar(100) NOT NULL,
    departamento        varchar(100),
    correo              varchar(254),
    telefono            varchar(30),
    activo              boolean NOT NULL DEFAULT true,
    creado_en           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT empleados_codigo_no_vacio
        CHECK (btrim(codigo_empleado) <> ''),
    CONSTRAINT empleados_nombres_no_vacios
        CHECK (btrim(nombres) <> ''),
    CONSTRAINT empleados_apellidos_no_vacios
        CHECK (btrim(apellidos) <> '')
);

ALTER TABLE empleados
    ADD COLUMN IF NOT EXISTS departamento varchar(100);

CREATE UNIQUE INDEX empleados_correo_unico_ci
    ON empleados (lower(correo))
    WHERE correo IS NOT NULL;

CREATE TABLE dispositivos (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo_inventario       varchar(50) NOT NULL UNIQUE,
    numero_serie            varchar(100) UNIQUE,
    tipo                    varchar(60) NOT NULL,
    marca                   varchar(80),
    modelo                  varchar(100),
    empleado_asignado_id    bigint
        REFERENCES empleados (id) ON DELETE RESTRICT,
    ubicacion               varchar(150),
    activo                  boolean NOT NULL DEFAULT true,
    creado_en               timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT dispositivos_codigo_no_vacio
        CHECK (btrim(codigo_inventario) <> ''),
    CONSTRAINT dispositivos_tipo_no_vacio
        CHECK (btrim(tipo) <> '')
);

CREATE TABLE estados_reporte (
    codigo          varchar(20) PRIMARY KEY,
    nombre          varchar(40) NOT NULL UNIQUE,
    orden           smallint NOT NULL UNIQUE,
    es_final        boolean NOT NULL DEFAULT false,
    CONSTRAINT estados_reporte_codigo_mayusculas
        CHECK (codigo = upper(codigo) AND btrim(codigo) <> ''),
    CONSTRAINT estados_reporte_orden_positivo
        CHECK (orden > 0)
);

INSERT INTO estados_reporte (codigo, nombre, orden, es_final)
VALUES
    ('PENDIENTE',  'Pendiente',  1, false),
    ('EN_REVISION','En revisión',2, false),
    ('REPARADO',   'Reparado',   3, false),
    ('ENTREGADO',  'Entregado', 4, true)
ON CONFLICT (codigo) DO NOTHING;

CREATE TABLE reportes_mantenimiento (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    empleado_solicitante_id     bigint NOT NULL
        REFERENCES empleados (id) ON DELETE RESTRICT,
    dispositivo_id              bigint NOT NULL
        REFERENCES dispositivos (id) ON DELETE RESTRICT,
    tecnico_asignado_id         bigint
        REFERENCES empleados (id) ON DELETE RESTRICT,
    creado_por_empleado_id      bigint NOT NULL
        REFERENCES empleados (id) ON DELETE RESTRICT,
    actualizado_por_empleado_id bigint NOT NULL
        REFERENCES empleados (id) ON DELETE RESTRICT,
    estado_codigo               varchar(20) NOT NULL DEFAULT 'PENDIENTE'
        REFERENCES estados_reporte (codigo) ON DELETE RESTRICT,
    descripcion_problema        text NOT NULL,
    diagnostico                 text,
    trabajo_realizado           text,
    creado_en                   timestamptz NOT NULL DEFAULT now(),
    actualizado_en              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT reportes_problema_no_vacio
        CHECK (btrim(descripcion_problema) <> ''),
    CONSTRAINT reportes_fechas_coherentes
        CHECK (actualizado_en >= creado_en)
);

CREATE TABLE historial_estados_reporte (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reporte_id                  bigint NOT NULL
        REFERENCES reportes_mantenimiento (id) ON DELETE RESTRICT,
    estado_anterior_codigo      varchar(20)
        REFERENCES estados_reporte (codigo) ON DELETE RESTRICT,
    estado_nuevo_codigo         varchar(20) NOT NULL
        REFERENCES estados_reporte (codigo) ON DELETE RESTRICT,
    cambiado_por_empleado_id    bigint NOT NULL
        REFERENCES empleados (id) ON DELETE RESTRICT,
    cambiado_en                 timestamptz NOT NULL DEFAULT now(),
    observacion                 text,
    CONSTRAINT historial_estados_distintos
        CHECK (
            estado_anterior_codigo IS NULL
            OR estado_anterior_codigo <> estado_nuevo_codigo
        )
);

-- Índices para las consultas operativas más frecuentes:
-- pendientes, historial por empleado/dispositivo y eventos de cada reporte.
CREATE INDEX reportes_estado_fecha_idx
    ON reportes_mantenimiento (estado_codigo, creado_en DESC);
CREATE INDEX reportes_empleado_fecha_idx
    ON reportes_mantenimiento (empleado_solicitante_id, creado_en DESC);
CREATE INDEX reportes_dispositivo_fecha_idx
    ON reportes_mantenimiento (dispositivo_id, creado_en DESC);
CREATE INDEX reportes_tecnico_fecha_idx
    ON reportes_mantenimiento (tecnico_asignado_id, creado_en DESC)
    WHERE tecnico_asignado_id IS NOT NULL;
CREATE INDEX historial_reporte_fecha_idx
    ON historial_estados_reporte (reporte_id, cambiado_en DESC);

CREATE FUNCTION actualizar_fecha_modificacion_reporte()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.actualizado_en := now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER reportes_actualizar_fecha
BEFORE UPDATE ON reportes_mantenimiento
FOR EACH ROW
EXECUTE FUNCTION actualizar_fecha_modificacion_reporte();

CREATE FUNCTION registrar_cambio_estado_reporte()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO historial_estados_reporte (
            reporte_id,
            estado_anterior_codigo,
            estado_nuevo_codigo,
            cambiado_por_empleado_id
        )
        VALUES (
            NEW.id,
            NULL,
            NEW.estado_codigo,
            NEW.creado_por_empleado_id
        );
    ELSIF OLD.estado_codigo IS DISTINCT FROM NEW.estado_codigo THEN
        INSERT INTO historial_estados_reporte (
            reporte_id,
            estado_anterior_codigo,
            estado_nuevo_codigo,
            cambiado_por_empleado_id
        )
        VALUES (
            NEW.id,
            OLD.estado_codigo,
            NEW.estado_codigo,
            NEW.actualizado_por_empleado_id
        );
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER reportes_registrar_historial_estado
AFTER INSERT OR UPDATE ON reportes_mantenimiento
FOR EACH ROW
EXECUTE FUNCTION registrar_cambio_estado_reporte();

CREATE FUNCTION impedir_modificacion_historial_reporte()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'El historial de estados es de solo insercion.'
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER historial_estados_solo_insercion
BEFORE UPDATE OR DELETE ON historial_estados_reporte
FOR EACH ROW
EXECUTE FUNCTION impedir_modificacion_historial_reporte();

COMMENT ON TABLE empleados IS
    'Personas de la empresa que solicitan mantenimiento o realizan soporte.';
COMMENT ON COLUMN empleados.departamento IS
    'Area o departamento organizacional del empleado.';
COMMENT ON TABLE dispositivos IS
    'Inventario de equipos informaticos que pueden asociarse a reportes.';
COMMENT ON TABLE estados_reporte IS
    'Catalogo controlado de estados permitidos para un reporte.';
COMMENT ON TABLE reportes_mantenimiento IS
    'Registro principal: solicitante, equipo, trabajo, responsables y estado actual.';
COMMENT ON TABLE historial_estados_reporte IS
    'Bitacora de solo insercion con cada estado inicial y cada cambio de estado.';
COMMENT ON COLUMN reportes_mantenimiento.actualizado_por_empleado_id IS
    'El acceso a datos debe actualizar este campo con el empleado que realiza cada modificacion.';
COMMENT ON COLUMN historial_estados_reporte.estado_anterior_codigo IS
    'NULL unicamente en el evento inicial creado automaticamente para el reporte.';

COMMIT;
