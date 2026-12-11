import sqlite3


def obtener(con: sqlite3.Connection) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM empresa WHERE id_empresa = 1").fetchone()


def guardar(con: sqlite3.Connection, nombre: str, rfc: str | None = None,
            domicilio: str | None = None) -> None:
    with con:
        con.execute(
            "INSERT INTO empresa (id_empresa, nombre, rfc, domicilio) VALUES (1, ?, ?, ?) "
            "ON CONFLICT(id_empresa) DO UPDATE SET nombre=excluded.nombre, "
            "rfc=excluded.rfc, domicilio=excluded.domicilio",
            (nombre.strip(), rfc or None, domicilio or None),
        )
