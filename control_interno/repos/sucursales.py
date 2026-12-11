import sqlite3


def listar(con: sqlite3.Connection, solo_activas: bool = True) -> list[sqlite3.Row]:
    sql = "SELECT * FROM sucursal"
    if solo_activas:
        sql += " WHERE activa = 1"
    return con.execute(sql + " ORDER BY nombre").fetchall()


def crear(con: sqlite3.Connection, nombre: str, direccion: str | None = None) -> int:
    with con:
        cur = con.execute(
            "INSERT INTO sucursal (nombre, direccion) VALUES (?, ?)",
            (nombre.strip(), direccion or None),
        )
    return cur.lastrowid


def cambiar_estado(con: sqlite3.Connection, id_sucursal: int, activa: bool) -> None:
    with con:
        con.execute(
            "UPDATE sucursal SET activa = ? WHERE id_sucursal = ?",
            (int(activa), id_sucursal),
        )
