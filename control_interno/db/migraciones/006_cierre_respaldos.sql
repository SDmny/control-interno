-- Bloque H (RF-09, RF-34, RF-35): cierre de ejercicio, respaldos y configuración.

-- RF-09: cada cierre consolida los totales de su periodo y guarda la ruta del respaldo previo.
-- fecha_cierre es el último día cerrado (siempre fin de mes); nada en o antes de esa fecha
-- se puede capturar, editar ni borrar.
CREATE TABLE ejercicio_cierre (
    id_ejercicio              INTEGER PRIMARY KEY,
    fecha_inicio              TEXT NOT NULL,   -- primer día del periodo (AAAA-MM-DD)
    fecha_cierre              TEXT NOT NULL UNIQUE,
    totales_consolidados_json TEXT NOT NULL,
    ruta_respaldo             TEXT NOT NULL,
    fecha_ejecucion           TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (fecha_inicio <= fecha_cierre)
);

-- Red de seguridad en la base: aunque una pantalla lo olvide, un corte de un periodo cerrado
-- no se inserta, no se modifica (salvo la marca de archivado) ni se borra.
CREATE TRIGGER cierre_sin_insertar_corte BEFORE INSERT ON registro_diario
WHEN NEW.fecha <= (SELECT MAX(fecha_cierre) FROM ejercicio_cierre)
BEGIN
    SELECT RAISE(ABORT, 'Este mes pertenece a un ejercicio cerrado y no puede modificarse.');
END;

CREATE TRIGGER cierre_sin_editar_corte BEFORE UPDATE OF
    id_sucursal, id_turno, fecha, id_cajero, total_ventas, total_efectivo, total_tarjeta,
    total_transferencia, vale_diferencia, salida_adicional, concepto_salida
ON registro_diario
WHEN OLD.fecha <= (SELECT MAX(fecha_cierre) FROM ejercicio_cierre)
  OR NEW.fecha <= (SELECT MAX(fecha_cierre) FROM ejercicio_cierre)
BEGIN
    SELECT RAISE(ABORT, 'Este mes pertenece a un ejercicio cerrado y no puede modificarse.');
END;

CREATE TRIGGER cierre_sin_borrar_corte BEFORE DELETE ON registro_diario
WHEN OLD.fecha <= (SELECT MAX(fecha_cierre) FROM ejercicio_cierre)
BEGIN
    SELECT RAISE(ABORT, 'Este mes pertenece a un ejercicio cerrado y no puede modificarse.');
END;

-- RF-34 / RF-35: dónde y cada cuánto se hacen los respaldos automáticos.
INSERT INTO configuracion_sistema (clave, valor, descripcion) VALUES
    ('carpeta_respaldos', '', 'Carpeta de los respaldos automáticos (vacío = carpeta del programa)'),
    ('frecuencia_respaldo', 'DIARIO', 'Respaldo automático al cerrar: SIEMPRE, DIARIO, SEMANAL o NUNCA'),
    ('dias_aviso_respaldo_externo', '7', 'Días sin respaldo fuera del equipo antes de avisar (RF-34)');
