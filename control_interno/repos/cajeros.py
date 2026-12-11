"""Cajeros: lista de nombres. La sucursal es solo preferencia para ordenar la búsqueda."""
import sqlite3


def crear(con: sqlite3.Connection, nombre: str, id_sucursal_preferida: int | None = None) -> int:
    nombre = " ".join(nombre.split())
    if not nombre:
        raise ValueError("Debe escribir el nombre del cajero.")
    with con:
        cur = con.execute(
            "INSERT INTO cajero (nombre, id_sucursal_preferida) VALUES (?, ?)",
            (nombre, id_sucursal_preferida),
        )
    return cur.lastrowid


def obtener_o_crear(con: sqlite3.Connection, nombre: str,
                    id_sucursal_preferida: int | None = None) -> int:
    """Para la captura: si escriben un nombre nuevo, se registra en ese momento."""
    fila = con.execute("SELECT id_cajero FROM cajero WHERE nombre = ?",
                       (" ".join(nombre.split()),)).fetchone()
    return fila[0] if fila else crear(con, nombre, id_sucursal_preferida)


def buscar(con: sqlite3.Connection, texto: str = "", id_sucursal: int | None = None,
           limite: int = 20) -> list[sqlite3.Row]:
    """Cajeros activos cuyo nombre contiene el texto.

    Orden: primero los de la sucursal indicada, luego los que empiezan con el texto,
    luego alfabético.
    """
    patron = f"%{texto.strip()}%"
    inicio = f"{texto.strip()}%"
    return con.execute(
        """
        SELECT id_cajero, nombre, id_sucursal_preferida
        FROM cajero
        WHERE activo = 1 AND nombre LIKE ?
        ORDER BY (id_sucursal_preferida IS ? ) DESC,
                 (nombre LIKE ?) DESC,
                 nombre COLLATE NOCASE
        LIMIT ?
        """,
        (patron, id_sucursal, inicio, limite),
    ).fetchall()


def cambiar_estado(con: sqlite3.Connection, id_cajero: int, activo: bool) -> None:
    with con:
        con.execute("UPDATE cajero SET activo = ? WHERE id_cajero = ?", (int(activo), id_cajero))
