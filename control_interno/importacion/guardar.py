"""Pasa lo leído de los Excel a la base, en una sola transacción por archivo."""
import json
import sqlite3

from . import excel_concentrado, excel_cortes


def _id_sucursal(con: sqlite3.Connection, nombre: str, clave: str | None = None) -> int:
    fila = con.execute("SELECT id_sucursal FROM sucursal WHERE nombre = ?", (nombre,)).fetchone()
    if fila:
        if clave:
            con.execute("UPDATE sucursal SET clave = COALESCE(clave, ?) WHERE id_sucursal = ?",
                        (clave, fila[0]))
        return fila[0]
    tipo = "CENTRO_DISTRIBUCION" if nombre.strip().upper() == "CD" else "SUCURSAL"
    cur = con.execute("INSERT INTO sucursal (nombre, clave, tipo) VALUES (?, ?, ?)",
                      (nombre, clave, tipo))
    return cur.lastrowid


def _id_turno(con: sqlite3.Connection, id_sucursal: int, nombre: str) -> int:
    fila = con.execute(
        "SELECT id_turno FROM turno WHERE id_sucursal = ? AND nombre_turno = ?",
        (id_sucursal, nombre),
    ).fetchone()
    if fila:
        return fila[0]
    return con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, ?)",
                       (id_sucursal, nombre)).lastrowid


def _exigir_empresa(con: sqlite3.Connection) -> None:
    if not con.execute("SELECT 1 FROM empresa WHERE id_empresa = 1").fetchone():
        raise ValueError("Registre primero los datos de la empresa.")


def guardar_cortes(con: sqlite3.Connection, res: excel_cortes.Resultado, archivo: str = "") -> int:
    """Inserta o reemplaza los cortes leídos. Regresa cuántos se guardaron.

    No genera faltantes: los cortes históricos ya se revisaron en su momento.
    """
    _exigir_empresa(con)
    with con:
        for c in res.cortes:
            id_suc = _id_sucursal(con, c.sucursal, c.clave)
            id_tur = _id_turno(con, id_suc, c.turno)
            con.execute(
                """
                INSERT INTO registro_diario (
                    id_sucursal, id_turno, fecha, total_ventas, total_efectivo, total_tarjeta,
                    total_transferencia, vale_diferencia, salida_adicional, origen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'MIGRACION')
                ON CONFLICT (id_sucursal, id_turno, fecha) DO UPDATE SET
                    total_ventas = excluded.total_ventas,
                    total_efectivo = excluded.total_efectivo,
                    total_tarjeta = excluded.total_tarjeta,
                    total_transferencia = excluded.total_transferencia,
                    vale_diferencia = excluded.vale_diferencia,
                    salida_adicional = excluded.salida_adicional
                """,
                (id_suc, id_tur, c.fecha.isoformat(), c.ventas, c.efectivo, c.tarjeta,
                 c.transferencia, c.vale, c.salidas),
            )
        con.execute(
            "INSERT INTO bitacora (accion, detalles) VALUES ('MIGRACION_CORTES', ?)",
            (json.dumps({"archivo": archivo, "cortes": len(res.cortes)}, ensure_ascii=False),),
        )
    return len(res.cortes)


def guardar_concentrado(con: sqlite3.Connection, res: excel_concentrado.Resultado,
                        archivo: str = "") -> tuple[int, int]:
    """Guarda ventas mensuales históricas y utilidad neta. Regresa (ventas, utilidades)."""
    _exigir_empresa(con)
    with con:
        for v in res.ventas:
            id_suc = _id_sucursal(con, v.sucursal)
            id_tur = _id_turno(con, id_suc, v.turno) if v.turno else None
            con.execute("DELETE FROM venta_mensual_historica WHERE anio=? AND mes=? "
                        "AND id_sucursal=? AND id_turno IS ?", (v.anio, v.mes, id_suc, id_tur))
            con.execute(
                "INSERT INTO venta_mensual_historica (anio, mes, id_sucursal, id_turno, total_ventas) "
                "VALUES (?, ?, ?, ?, ?)", (v.anio, v.mes, id_suc, id_tur, v.ventas))
        for u in res.utilidades:
            id_suc = _id_sucursal(con, u.sucursal)
            con.execute(
                "INSERT INTO utilidad_mensual (anio, mes, id_sucursal, utilidad_neta) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (anio, mes, id_sucursal) DO UPDATE SET utilidad_neta = excluded.utilidad_neta",
                (u.anio, u.mes, id_suc, u.utilidad))
        con.execute(
            "INSERT INTO bitacora (accion, detalles) VALUES ('MIGRACION_CONCENTRADO', ?)",
            (json.dumps({"archivo": archivo, "ventas": len(res.ventas),
                         "utilidades": len(res.utilidades)}, ensure_ascii=False),),
        )
    return len(res.ventas), len(res.utilidades)
