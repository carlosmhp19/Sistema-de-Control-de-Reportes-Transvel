-- Ejecutar solo en una base que ya tenga el esquema anterior sin departamento.
BEGIN;

ALTER TABLE empleados
    ADD COLUMN IF NOT EXISTS departamento varchar(100);

COMMENT ON COLUMN empleados.departamento IS
    'Area o departamento organizacional del empleado.';

COMMIT;

