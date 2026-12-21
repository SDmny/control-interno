-- Bloque F (RF-31): fecha opcional en los renglones de llenado del informe
-- (vencimiento de una cuenta por cobrar o por pagar, fecha de pago de un sueldo...).
ALTER TABLE dato_reporte ADD COLUMN fecha TEXT CHECK (fecha IS NULL OR fecha GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]');
