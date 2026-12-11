-- Cortes diarios, faltantes, gastos y ventas históricas.
-- Ajustado a los libros de Excel reales (ver docs/migracion-excel.md):
--   * el cobro no electrónico es "Tarjeta" (terminal), no transferencia;
--   * existe "Vale Dif" en algunas sucursales;
--   * el Centro de Distribución (CD) no cuadra caja como las sucursales.
-- Todos los montos en centavos.

-- Clave corta (ej. "100" para el CD) y tipo de sucursal.
ALTER TABLE sucursal ADD COLUMN clave TEXT;
ALTER TABLE sucursal ADD COLUMN tipo TEXT NOT NULL DEFAULT 'SUCURSAL'
    CHECK (tipo IN ('SUCURSAL', 'CENTRO_DISTRIBUCION'));

-- RF-10 a RF-14: un corte por sucursal, turno y fecha.
CREATE TABLE registro_diario (
    id_registro         INTEGER PRIMARY KEY,
    id_sucursal         INTEGER NOT NULL REFERENCES sucursal (id_sucursal),
    id_turno            INTEGER NOT NULL REFERENCES turno (id_turno),
    fecha               TEXT NOT NULL,              -- AAAA-MM-DD
    id_cajero           INTEGER REFERENCES cajero (id_cajero),  -- vacío en datos migrados
    total_ventas        INTEGER NOT NULL DEFAULT 0 CHECK (total_ventas >= 0),
    total_efectivo      INTEGER NOT NULL DEFAULT 0 CHECK (total_efectivo >= 0),
    total_tarjeta       INTEGER NOT NULL DEFAULT 0 CHECK (total_tarjeta >= 0),
    total_transferencia INTEGER NOT NULL DEFAULT 0 CHECK (total_transferencia >= 0),
    vale_diferencia     INTEGER NOT NULL DEFAULT 0,  -- puede ser negativo
    salida_adicional    INTEGER NOT NULL DEFAULT 0,  -- salidas, gastos o caducados; puede ser negativo
    concepto_salida     TEXT,
    diferencia_corte    INTEGER GENERATED ALWAYS AS (
        total_efectivo + total_tarjeta + total_transferencia
        + vale_diferencia + salida_adicional - total_ventas
    ) STORED,
    origen              TEXT NOT NULL DEFAULT 'CAPTURA' CHECK (origen IN ('CAPTURA', 'MIGRACION', 'IMPORTACION')),
    archivado           INTEGER NOT NULL DEFAULT 0 CHECK (archivado IN (0, 1)),
    fecha_registro      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (id_sucursal, id_turno, fecha)
);
CREATE INDEX ix_registro_fecha ON registro_diario (fecha);
CREATE INDEX ix_registro_cajero ON registro_diario (id_cajero);

-- RF-19, RF-24 a RF-27
CREATE TABLE faltantes_caja (
    id_faltante  INTEGER PRIMARY KEY,
    id_registro  INTEGER NOT NULL UNIQUE REFERENCES registro_diario (id_registro) ON DELETE CASCADE,
    importe      INTEGER NOT NULL,  -- copia de la diferencia al detectarse
    estado       TEXT NOT NULL DEFAULT 'POR_ATENDER' CHECK (estado IN ('POR_ATENDER', 'ATENDIDO')),
    nota         TEXT,
    fecha_estado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- RF-22 / RF-28: datos del mes por sucursal para el estado de resultados.
-- Entrevista: utilidad = ventas - costo de mercancía (inventario) - gastos de operación.
-- Las ventas no se guardan aquí: salen de registro_diario (o de venta_mensual_historica).
CREATE TABLE resultado_mensual (
    id               INTEGER PRIMARY KEY,
    anio             INTEGER NOT NULL,
    mes              INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    id_sucursal      INTEGER NOT NULL REFERENCES sucursal (id_sucursal),
    costo_mercancia  INTEGER NOT NULL DEFAULT 0 CHECK (costo_mercancia >= 0),
    gastos_operacion INTEGER NOT NULL DEFAULT 0 CHECK (gastos_operacion >= 0),
    confirmado       INTEGER NOT NULL DEFAULT 0 CHECK (confirmado IN (0, 1)),
    UNIQUE (anio, mes, id_sucursal)
);

-- Meses que solo existen como total en el concentrado anual (sin cortes diarios).
-- El concentrado usa la suma de registro_diario cuando hay cortes y esta tabla cuando no.
CREATE TABLE venta_mensual_historica (
    id           INTEGER PRIMARY KEY,
    anio         INTEGER NOT NULL,
    mes          INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    id_sucursal  INTEGER NOT NULL REFERENCES sucursal (id_sucursal),
    id_turno     INTEGER REFERENCES turno (id_turno),
    total_ventas INTEGER NOT NULL DEFAULT 0,
    UNIQUE (anio, mes, id_sucursal, id_turno)
);

-- Utilidad neta ya calculada en los Excel históricos (cuando no hay resultado_mensual).
CREATE TABLE utilidad_mensual (
    id            INTEGER PRIMARY KEY,
    anio          INTEGER NOT NULL,
    mes           INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    id_sucursal   INTEGER NOT NULL REFERENCES sucursal (id_sucursal),
    utilidad_neta INTEGER NOT NULL,
    UNIQUE (anio, mes, id_sucursal)
);

-- RF-33
CREATE TABLE mapeo_importacion (
    id                 INTEGER PRIMARY KEY,
    nombre             TEXT NOT NULL UNIQUE,
    configuracion_json TEXT NOT NULL
);

-- Parámetros de terminales (cálculo que hoy está al pie de la hoja de cortes).
INSERT INTO configuracion_sistema (clave, valor, descripcion) VALUES
    ('terminal_comision_pct', '2.9', 'Comisión por uso de terminal (% sobre cobros con tarjeta)'),
    ('terminal_cuota_mensual_centavos', '23200', 'Cuota mensual por terminal'),
    ('terminal_cantidad', '8', 'Número de terminales'),
    ('terminal_utilidad_pct', '27', 'Utilidad estimada por venta de producto con tarjeta');
