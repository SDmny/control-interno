"""RF-33: mapeos de columnas guardados para reutilizarlos con los demás archivos.

Un mapeo es {encabezado normalizado del Excel: campo del sistema (o "ignorar")}.
Se guarda como JSON en mapeo_importacion, por nombre de formato.
"""
import json
import sqlite3

from control_interno.importacion.comun import normalizar

CORTES = "Cortes Sucursales"


def obtener(con: sqlite3.Connection, nombre: str = CORTES) -> dict[str, str]:
    fila = con.execute("SELECT configuracion_json FROM mapeo_importacion WHERE nombre = ?",
                       (nombre,)).fetchone()
    return json.loads(fila[0]) if fila else {}


def guardar(con: sqlite3.Connection, asignaciones: dict[str, str], nombre: str = CORTES) -> dict[str, str]:
    """Agrega (o cambia) asignaciones al mapeo guardado y regresa el mapeo completo."""
    mapeo = obtener(con, nombre)
    mapeo.update({normalizar(encabezado): campo for encabezado, campo in asignaciones.items() if campo})
    with con:
        con.execute(
            "INSERT INTO mapeo_importacion (nombre, configuracion_json) VALUES (?, ?) "
            "ON CONFLICT (nombre) DO UPDATE SET configuracion_json = excluded.configuracion_json",
            (nombre, json.dumps(mapeo, ensure_ascii=False)))
    return mapeo
