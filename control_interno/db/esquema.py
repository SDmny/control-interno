"""Migraciones del esquema.

Cada archivo NNN_nombre.sql en db/migraciones se aplica una sola vez, en orden.
La versión actual se guarda en configuracion_sistema (clave 'version_esquema').
Para cambiar el esquema: agrega un archivo nuevo, nunca edites uno ya publicado.
"""
import re
import sqlite3
from importlib import resources

_PATRON = re.compile(r"^(\d{3})_.+\.sql$")


def _migraciones() -> list[tuple[int, str]]:
    carpeta = resources.files("control_interno.db.migraciones")
    salida = []
    for archivo in carpeta.iterdir():
        m = _PATRON.match(archivo.name)
        if m:
            salida.append((int(m.group(1)), archivo.read_text(encoding="utf-8")))
    return sorted(salida)


def version_esquema(con: sqlite3.Connection) -> int:
    existe = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='configuracion_sistema'"
    ).fetchone()
    if not existe:
        return 0
    fila = con.execute(
        "SELECT valor FROM configuracion_sistema WHERE clave='version_esquema'"
    ).fetchone()
    return int(fila["valor"]) if fila else 0


def version_disponible() -> int:
    """Número de la última migración que trae el programa."""
    return max(numero for numero, _ in _migraciones())


def hay_migraciones_pendientes(con: sqlite3.Connection) -> bool:
    return version_esquema(con) < version_disponible()


def migrar(con: sqlite3.Connection) -> int:
    """Aplica las migraciones pendientes y regresa la versión final.

    Antes de migrar una base con datos, app.py hace un respaldo previo (ERS 3.3.5, RF-34).
    """
    actual = version_esquema(con)
    for numero, sql in _migraciones():
        if numero <= actual:
            continue
        try:
            con.execute("BEGIN")
            for sentencia in _sentencias(sql):
                con.execute(sentencia)
            con.execute(
                "INSERT INTO configuracion_sistema (clave, valor, descripcion) "
                "VALUES ('version_esquema', ?, 'Versión del esquema de la base') "
                "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor, "
                "fecha_actualizacion=CURRENT_TIMESTAMP",
                (str(numero),),
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        actual = numero
    return actual


def _sentencias(sql: str) -> list[str]:
    """Parte el script en sentencias completas (respeta triggers con BEGIN...END)."""
    salida, buffer = [], ""
    for linea in sql.splitlines(keepends=True):
        buffer += linea
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                salida.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        salida.append(buffer.strip())
    return salida
