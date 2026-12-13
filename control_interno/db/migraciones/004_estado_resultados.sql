-- Bloque E (RF-22, RF-28, RF-29): estado de resultados.
-- Cifras que el contador sobrescribe sobre lo que calcula el programa (RF-29).
-- NULL = se usa la cifra calculada; con valor = cifra manual (se pinta turquesa claro).
ALTER TABLE resultado_mensual ADD COLUMN ventas_manual INTEGER CHECK (ventas_manual IS NULL OR ventas_manual >= 0);
ALTER TABLE resultado_mensual ADD COLUMN utilidad_manual INTEGER;

-- RF-28: foto del estado de resultados cada vez que se genera el documento.
CREATE TABLE estado_resultados (
    id           INTEGER PRIMARY KEY,
    anio         INTEGER NOT NULL,
    mes          INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
    datos_json   TEXT NOT NULL,
    ruta_archivo TEXT,
    fecha        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_estado_resultados ON estado_resultados (anio, mes);
