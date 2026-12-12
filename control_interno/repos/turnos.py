"""RF-06: turnos por sucursal (en los Excel: Matutino y Vespertino)."""
import sqlite3

from control_interno.servicios.catalogos import exigir_nombre

MSG_NOMBRE = "Debe escribir el nombre del turno."
MSG_DUPLICADO = "Ya existe un turno registrado con ese nombre en esta sucursal."
MSG_CON_CORTES = ("No se puede eliminar el turno porque tiene cortes registrados. "
                  "Puede marcarlo como Inactivo.")


def listar(con: sqlite3.Connection, id_sucursal: int | None = None,
           solo_activos: bool = False) -> list[sqlite3.Row]:
    """Turnos con el nombre de su sucursal. Sin id_sucursal, los de todas."""
    sql = """
        SELECT t.*, s.nombre AS sucursal,
               (SELECT COUNT(*) FROM registro_diario r WHERE r.id_turno = t.id_turno) AS cortes
        FROM turno t JOIN sucursal s USING (id_sucursal)
        WHERE 1 = 1
    """
    params: list = []
    if id_sucursal is not None:
        sql += " AND t.id_sucursal = ?"
        params.append(id_sucursal)
    if solo_activos:
        sql += " AND t.activo = 1 AND s.activa = 1"
    sql += " ORDER BY s.nombre COLLATE NOCASE, t.orden, t.nombre_turno COLLATE NOCASE"
    return con.execute(sql, params).fetchall()


def obtener(con: sqlite3.Connection, id_turno: int) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM turno WHERE id_turno = ?", (id_turno,)).fetchone()


def _existe(con, id_sucursal: int, nombre: str, id_turno: int | None = None) -> bool:
    return con.execute(
        "SELECT 1 FROM turno WHERE id_sucursal = ? AND nombre_turno = ? AND id_turno IS NOT ?",
        (id_sucursal, nombre, id_turno)).fetchone() is not None


def _siguiente_orden(con, id_sucursal: int) -> int:
    return con.execute("SELECT COALESCE(MAX(orden), -1) + 1 FROM turno WHERE id_sucursal = ?",
                       (id_sucursal,)).fetchone()[0]


def crear(con: sqlite3.Connection, id_sucursal: int, nombre: str) -> int:
    nombre = exigir_nombre(nombre, MSG_NOMBRE)
    if _existe(con, id_sucursal, nombre):
        raise ValueError(MSG_DUPLICADO)
    with con:
        cur = con.execute(
            "INSERT INTO turno (id_sucursal, nombre_turno, orden) VALUES (?, ?, ?)",
            (id_sucursal, nombre, _siguiente_orden(con, id_sucursal)),
        )
    return cur.lastrowid


def crear_en_varias(con: sqlite3.Connection, ids_sucursal: list[int], nombre: str) -> int:
    """Alta del mismo turno en varias sucursales; omite las que ya lo tienen. Regresa cuántos creó."""
    nombre = exigir_nombre(nombre, MSG_NOMBRE)
    creados = 0
    with con:
        for id_suc in ids_sucursal:
            if _existe(con, id_suc, nombre):
                continue
            con.execute("INSERT INTO turno (id_sucursal, nombre_turno, orden) VALUES (?, ?, ?)",
                        (id_suc, nombre, _siguiente_orden(con, id_suc)))
            creados += 1
    return creados


def renombrar(con: sqlite3.Connection, id_turno: int, nombre: str) -> None:
    nombre = exigir_nombre(nombre, MSG_NOMBRE)
    turno = obtener(con, id_turno)
    if turno is None:
        raise ValueError("El turno ya no existe.")
    if _existe(con, turno["id_sucursal"], nombre, id_turno):
        raise ValueError(MSG_DUPLICADO)
    with con:
        con.execute("UPDATE turno SET nombre_turno = ? WHERE id_turno = ?", (nombre, id_turno))


def cambiar_estado(con: sqlite3.Connection, id_turno: int, activo: bool) -> None:
    with con:
        con.execute("UPDATE turno SET activo = ? WHERE id_turno = ?", (int(activo), id_turno))


def eliminar(con: sqlite3.Connection, id_turno: int) -> None:
    for tabla in ("registro_diario", "venta_mensual_historica"):
        if con.execute(f"SELECT 1 FROM {tabla} WHERE id_turno = ? LIMIT 1", (id_turno,)).fetchone():
            raise ValueError(MSG_CON_CORTES)
    with con:
        con.execute("DELETE FROM turno WHERE id_turno = ?", (id_turno,))
