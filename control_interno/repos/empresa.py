"""RF-04: una sola empresa (id 1)."""
import sqlite3

from control_interno.servicios.catalogos import exigir_nombre, normalizar_rfc, texto_opcional

MSG_NOMBRE = "Debe ingresar un nombre de empresa válido."


def obtener(con: sqlite3.Connection) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM empresa WHERE id_empresa = 1").fetchone()


def guardar(con: sqlite3.Connection, nombre: str, rfc: str | None = None,
            domicilio: str | None = None) -> None:
    nombre = exigir_nombre(nombre, MSG_NOMBRE)
    rfc = normalizar_rfc(rfc)
    with con:
        con.execute(
            "INSERT INTO empresa (id_empresa, nombre, rfc, domicilio) VALUES (1, ?, ?, ?) "
            "ON CONFLICT(id_empresa) DO UPDATE SET nombre=excluded.nombre, "
            "rfc=excluded.rfc, domicilio=excluded.domicilio",
            (nombre, rfc, texto_opcional(domicilio)),
        )


def guardar_logotipo(con: sqlite3.Connection, imagen: bytes | None) -> None:
    """Guarda (o quita, con None) el logotipo. La empresa debe existir."""
    if not obtener(con):
        raise ValueError("Guarde primero el nombre de la empresa.")
    with con:
        con.execute("UPDATE empresa SET logotipo = ? WHERE id_empresa = 1", (imagen,))
