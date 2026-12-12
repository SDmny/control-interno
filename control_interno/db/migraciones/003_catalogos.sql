-- Bloque A (RF-04 a RF-07): catálogos.
-- La clave de sucursal (ej. "100" para CD) no se puede repetir; puede quedar vacía.
CREATE UNIQUE INDEX ux_sucursal_clave ON sucursal (clave) WHERE clave IS NOT NULL;

-- Orden en que se muestran los turnos de una sucursal (Matutino antes que Vespertino).
ALTER TABLE turno ADD COLUMN orden INTEGER NOT NULL DEFAULT 0;
