"""RF-07: cajeros. Lista de nombres; la sucursal es solo preferencia para ordenar la búsqueda."""
import sqlite3

from control_interno.servicios.catalogos import exigir_nombre, limpiar_nombre

MSG_NOMBRE = "Debe escribir el nombre del cajero."
MSG_DUPLICADO = "Ya existe un cajero con ese nombre."
MSG_CON_CORTES = ("No es posible eliminar el cajero; posee registros asociados. "
                  "Puede cambiar su estado a Inactivo.")


def _validar(con, nombre: str, id_cajero: int | None) -> str:
    nombre = exigir_nombre(nombre, MSG_NOMBRE)
    if con.execute("SELECT 1 FROM cajero WHERE nombre = ? AND id_cajero IS NOT ?",
                   (nombre, id_cajero)).fetchone():
        raise ValueError(MSG_DUPLICADO)
    return nombre


def crear(con: sqlite3.Connection, nombre: str, id_sucursal_preferida: int | None = None) -> int:
    nombre = _validar(con, nombre, None)
    with con:
        cur = con.execute(
            "INSERT INTO cajero (nombre, id_sucursal_preferida) VALUES (?, ?)",
            (nombre, id_sucursal_preferida),
        )
    return cur.lastrowid


def obtener(con: sqlite3.Connection, id_cajero: int) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM cajero WHERE id_cajero = ?", (id_cajero,)).fetchone()


def actualizar(con: sqlite3.Connection, id_cajero: int, nombre: str,
               id_sucursal_preferida: int | None) -> None:
    nombre = _validar(con, nombre, id_cajero)
    with con:
        con.execute("UPDATE cajero SET nombre = ?, id_sucursal_preferida = ? WHERE id_cajero = ?",
                    (nombre, id_sucursal_preferida, id_cajero))


def id_por_nombre(con: sqlite3.Connection, nombre: str) -> int | None:
    fila = con.execute("SELECT id_cajero FROM cajero WHERE nombre = ?",
                       (limpiar_nombre(nombre),)).fetchone()
    return fila[0] if fila else None


def obtener_o_crear(con: sqlite3.Connection, nombre: str,
                    id_sucursal_preferida: int | None = None) -> int:
    """Para la captura: si escriben un nombre nuevo, se registra en ese momento."""
    id_cajero = id_por_nombre(con, nombre)
    return id_cajero if id_cajero is not None else crear(con, nombre, id_sucursal_preferida)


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


def listar(con: sqlite3.Connection, texto: str = "", solo_activos: bool = False) -> list[sqlite3.Row]:
    """Para la pantalla del catálogo: con nombre de la sucursal preferida y cortes."""
    sql = """
        SELECT c.*, s.nombre AS sucursal,
               (SELECT COUNT(*) FROM registro_diario r WHERE r.id_cajero = c.id_cajero) AS cortes
        FROM cajero c LEFT JOIN sucursal s ON s.id_sucursal = c.id_sucursal_preferida
        WHERE c.nombre LIKE ?
    """
    if solo_activos:
        sql += " AND c.activo = 1"
    return con.execute(sql + " ORDER BY c.nombre COLLATE NOCASE",
                       (f"%{limpiar_nombre(texto)}%",)).fetchall()


def cambiar_estado(con: sqlite3.Connection, id_cajero: int, activo: bool) -> None:
    with con:
        con.execute("UPDATE cajero SET activo = ? WHERE id_cajero = ?", (int(activo), id_cajero))


def eliminar(con: sqlite3.Connection, id_cajero: int) -> None:
    if con.execute("SELECT 1 FROM registro_diario WHERE id_cajero = ? LIMIT 1",
                   (id_cajero,)).fetchone():
        raise ValueError(MSG_CON_CORTES)
    with con:
        con.execute("DELETE FROM cajero WHERE id_cajero = ?", (id_cajero,))
