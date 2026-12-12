"""RF-05: sucursales. CD es una sucursal más (clave 100 en los Excel)."""
import sqlite3

from control_interno.servicios.catalogos import exigir_nombre, limpiar_nombre, texto_opcional

MSG_NOMBRE = "Debe escribir el nombre de la sucursal."
MSG_DUPLICADA = "Ya existe una sucursal con ese nombre."
MSG_CLAVE = "Ya existe una sucursal con esa clave."
MSG_CON_OPERACIONES = ("No se puede eliminar la sucursal porque contiene operaciones contables "
                       "asociadas. Puede marcarla como Inactiva.")


def listar(con: sqlite3.Connection, solo_activas: bool = True) -> list[sqlite3.Row]:
    sql = "SELECT * FROM sucursal"
    if solo_activas:
        sql += " WHERE activa = 1"
    return con.execute(sql + " ORDER BY nombre COLLATE NOCASE").fetchall()


def listar_con_resumen(con: sqlite3.Connection, solo_activas: bool = False) -> list[sqlite3.Row]:
    """Para la pantalla: cada sucursal con sus turnos activos y número de cortes."""
    sql = """
        SELECT s.*,
               (SELECT group_concat(nombre_turno, ', ') FROM
                   (SELECT nombre_turno FROM turno t
                    WHERE t.id_sucursal = s.id_sucursal AND t.activo = 1
                    ORDER BY t.orden, t.nombre_turno)) AS turnos,
               (SELECT COUNT(*) FROM registro_diario r WHERE r.id_sucursal = s.id_sucursal) AS cortes
        FROM sucursal s
    """
    if solo_activas:
        sql += " WHERE s.activa = 1"
    return con.execute(sql + " ORDER BY s.nombre COLLATE NOCASE").fetchall()


def obtener(con: sqlite3.Connection, id_sucursal: int) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM sucursal WHERE id_sucursal = ?", (id_sucursal,)).fetchone()


def _validar(con: sqlite3.Connection, nombre: str, clave: str | None,
             id_sucursal: int | None) -> tuple[str, str | None]:
    nombre = exigir_nombre(nombre, MSG_NOMBRE)
    clave = texto_opcional(limpiar_nombre(clave))
    otro = con.execute("SELECT id_sucursal FROM sucursal WHERE nombre = ? AND id_sucursal IS NOT ?",
                       (nombre, id_sucursal)).fetchone()
    if otro:
        raise ValueError(MSG_DUPLICADA)
    if clave and con.execute("SELECT 1 FROM sucursal WHERE clave = ? AND id_sucursal IS NOT ?",
                             (clave, id_sucursal)).fetchone():
        raise ValueError(MSG_CLAVE)
    return nombre, clave


def crear(con: sqlite3.Connection, nombre: str, direccion: str | None = None,
          clave: str | None = None) -> int:
    nombre, clave = _validar(con, nombre, clave, None)
    with con:
        cur = con.execute(
            "INSERT INTO sucursal (nombre, direccion, clave) VALUES (?, ?, ?)",
            (nombre, texto_opcional(direccion), clave),
        )
    return cur.lastrowid


def actualizar(con: sqlite3.Connection, id_sucursal: int, nombre: str,
               direccion: str | None = None, clave: str | None = None) -> None:
    nombre, clave = _validar(con, nombre, clave, id_sucursal)
    with con:
        con.execute(
            "UPDATE sucursal SET nombre = ?, direccion = ?, clave = ? WHERE id_sucursal = ?",
            (nombre, texto_opcional(direccion), clave, id_sucursal),
        )


def cambiar_estado(con: sqlite3.Connection, id_sucursal: int, activa: bool) -> None:
    with con:
        con.execute(
            "UPDATE sucursal SET activa = ? WHERE id_sucursal = ?",
            (int(activa), id_sucursal),
        )


def tiene_operaciones(con: sqlite3.Connection, id_sucursal: int) -> bool:
    for tabla in ("registro_diario", "venta_mensual_historica", "utilidad_mensual",
                  "resultado_mensual"):
        if con.execute(f"SELECT 1 FROM {tabla} WHERE id_sucursal = ? LIMIT 1",
                       (id_sucursal,)).fetchone():
            return True
    return False


def eliminar(con: sqlite3.Connection, id_sucursal: int) -> None:
    """Solo si no tiene operaciones. Se llevan sus turnos y se quita como preferida de cajeros."""
    if tiene_operaciones(con, id_sucursal):
        raise ValueError(MSG_CON_OPERACIONES)
    with con:
        con.execute("UPDATE cajero SET id_sucursal_preferida = NULL WHERE id_sucursal_preferida = ?",
                    (id_sucursal,))
        con.execute("DELETE FROM turno WHERE id_sucursal = ?", (id_sucursal,))
        con.execute("DELETE FROM sucursal WHERE id_sucursal = ?", (id_sucursal,))
