-- Esquema base: configuración, acceso, empresa y catálogos.
-- Los montos se guardan como enteros en centavos (RF-11).
-- Las tablas de cortes, faltantes, gastos, reportes, etc. llegan en migraciones
-- siguientes, junto con su módulo.

CREATE TABLE configuracion_sistema (
    clave               TEXT PRIMARY KEY,
    valor               TEXT NOT NULL,
    descripcion         TEXT,
    fecha_actualizacion TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- RF-01 / RF-02: un solo usuario local (el contador).
CREATE TABLE usuario_local (
    id                      INTEGER PRIMARY KEY CHECK (id = 1),
    nombre                  TEXT NOT NULL CHECK (trim(nombre) <> ''),
    correo                  TEXT,
    telefono                TEXT,
    hash_contrasena         TEXT NOT NULL,
    hash_clave_recuperacion TEXT NOT NULL,
    ultimo_acceso           TEXT
);

-- RF-04: una sola empresa.
CREATE TABLE empresa (
    id_empresa     INTEGER PRIMARY KEY CHECK (id_empresa = 1),
    nombre         TEXT NOT NULL CHECK (trim(nombre) <> ''),
    rfc            TEXT CHECK (rfc IS NULL OR length(rfc) IN (12, 13)),
    domicilio      TEXT,
    logotipo       BLOB,
    fecha_creacion TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- RF-05
CREATE TABLE sucursal (
    id_sucursal INTEGER PRIMARY KEY,
    id_empresa  INTEGER NOT NULL DEFAULT 1 REFERENCES empresa (id_empresa),
    nombre      TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (trim(nombre) <> ''),
    direccion   TEXT,
    activa      INTEGER NOT NULL DEFAULT 1 CHECK (activa IN (0, 1))
);

-- RF-06
CREATE TABLE turno (
    id_turno     INTEGER PRIMARY KEY,
    id_sucursal  INTEGER NOT NULL REFERENCES sucursal (id_sucursal),
    nombre_turno TEXT NOT NULL COLLATE NOCASE CHECK (trim(nombre_turno) <> ''),
    activo       INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    UNIQUE (id_sucursal, nombre_turno)
);

-- RF-07
CREATE TABLE cajero (
    id_cajero   INTEGER PRIMARY KEY,
    id_sucursal INTEGER NOT NULL REFERENCES sucursal (id_sucursal),
    nombre      TEXT NOT NULL CHECK (trim(nombre) <> ''),
    activo      INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1))
);

-- ERS 3.3.2: bitácora inmutable de eventos críticos.
CREATE TABLE bitacora (
    id         INTEGER PRIMARY KEY,
    fecha_hora TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    accion     TEXT NOT NULL,
    detalles   TEXT
);

CREATE TRIGGER bitacora_sin_cambios BEFORE UPDATE ON bitacora
BEGIN
    SELECT RAISE(ABORT, 'La bitácora no se puede modificar');
END;

CREATE TRIGGER bitacora_sin_borrar BEFORE DELETE ON bitacora
BEGIN
    SELECT RAISE(ABORT, 'La bitácora no se puede borrar');
END;

-- RF-34
CREATE TABLE historial_respaldos (
    id     INTEGER PRIMARY KEY,
    fecha  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ruta   TEXT NOT NULL,
    tipo   TEXT NOT NULL CHECK (tipo IN ('AUTOMATICO', 'MANUAL', 'PREVIO')),
    tamano INTEGER
);

-- Valores por defecto de RF-35.
INSERT INTO configuracion_sistema (clave, valor, descripcion) VALUES
    ('umbral_faltante_centavos', '100', 'Diferencia mínima que genera un faltante (RF-19)'),
    ('respaldos_a_conservar', '30', 'Respaldos automáticos que se guardan (RF-34)'),
    ('minutos_inactividad', '15', 'Minutos sin uso antes de pedir la contraseña'),
    ('contexto_activo', 'EMPRESA', 'Último contexto de la barra lateral (RF-08)');
