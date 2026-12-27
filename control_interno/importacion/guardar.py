"""Pasa lo leído de los Excel a la base, en una sola transacción por archivo."""
import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from . import excel_concentrado, excel_cortes

PASO_AVANCE = 200


def _id_sucursal(con: sqlite3.Connection, nombre: str, clave: str | None = None) -> int:
    fila = con.execute("SELECT id_sucursal FROM sucursal WHERE nombre = ?", (nombre,)).fetchone()
    if fila:
        if clave:
            con.execute("UPDATE sucursal SET clave = COALESCE(clave, ?) WHERE id_sucursal = ?",
                        (clave, fila[0]))
        return fila[0]
    cur = con.execute("INSERT INTO sucursal (nombre, clave) VALUES (?, ?)", (nombre, clave))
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


@dataclass
class Conteo:
    nuevos: int = 0
    reemplazados: int = 0
    omitidos: int = 0  # ya existían y se pidió no reemplazarlos

    @property
    def guardados(self) -> int:
        return self.nuevos + self.reemplazados


def existe_corte(con: sqlite3.Connection, sucursal: str, turno: str, fecha: str) -> bool:
    return con.execute(
        """
        SELECT 1 FROM registro_diario r
        JOIN sucursal s USING (id_sucursal) JOIN turno t USING (id_turno)
        WHERE s.nombre = ? AND t.nombre_turno = ? AND r.fecha = ?
        """, (sucursal, turno, fecha)).fetchone() is not None


def insertar_cortes(con: sqlite3.Connection, cortes: list[excel_cortes.CorteLeido], archivo: str = "",
                    reemplazar: bool = True, origen: str = "MIGRACION",
                    avance: Callable[[int], None] | None = None) -> Conteo:
    """Inserta los cortes SIN confirmar la transacción (la abre y cierra quien llama).

    Si un corte ya existe (misma sucursal, turno y fecha): se reemplaza o se omite.
    No genera faltantes: los cortes históricos ya se revisaron en su momento.
    avance(n) se llama cada PASO_AVANCE cortes con los que van, para la barra de progreso.
    """
    _exigir_empresa(con)
    conteo = Conteo()
    for i, c in enumerate(cortes):
        if avance and i % PASO_AVANCE == 0:
            avance(i)
        id_suc = _id_sucursal(con, c.sucursal, c.clave)
        id_tur = _id_turno(con, id_suc, c.turno)
        existe = con.execute(
            "SELECT 1 FROM registro_diario WHERE id_sucursal = ? AND id_turno = ? AND fecha = ?",
            (id_suc, id_tur, c.fecha.isoformat())).fetchone()
        if existe and not reemplazar:
            conteo.omitidos += 1
            continue
        con.execute(
            """
            INSERT INTO registro_diario (
                id_sucursal, id_turno, fecha, total_ventas, total_efectivo, total_tarjeta,
                total_transferencia, vale_diferencia, salida_adicional, origen)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (id_sucursal, id_turno, fecha) DO UPDATE SET
                total_ventas = excluded.total_ventas,
                total_efectivo = excluded.total_efectivo,
                total_tarjeta = excluded.total_tarjeta,
                total_transferencia = excluded.total_transferencia,
                vale_diferencia = excluded.vale_diferencia,
                salida_adicional = excluded.salida_adicional
            """,
            (id_suc, id_tur, c.fecha.isoformat(), c.ventas, c.efectivo, c.tarjeta,
             c.transferencia, c.vale, c.salidas, origen),
        )
        if existe:
            conteo.reemplazados += 1
        else:
            conteo.nuevos += 1
    accion = "IMPORTACION_CORTES" if origen == "IMPORTACION" else "MIGRACION_CORTES"
    con.execute(
        "INSERT INTO bitacora (accion, detalles) VALUES (?, ?)",
        (accion, json.dumps({"archivo": archivo, "nuevos": conteo.nuevos,
                             "reemplazados": conteo.reemplazados, "omitidos": conteo.omitidos},
                            ensure_ascii=False)),
    )
    return conteo


def guardar_cortes(con: sqlite3.Connection, res: excel_cortes.Resultado, archivo: str = "",
                   reemplazar: bool = True) -> Conteo:
    """Guarda los cortes leídos de un archivo en una sola transacción."""
    with con:
        return insertar_cortes(con, res.cortes, archivo, reemplazar)


def guardar_concentrado(con: sqlite3.Connection, res: excel_concentrado.Resultado,
                        archivo: str = "") -> tuple[int, int]:
    """Guarda ventas mensuales históricas y utilidad neta. Regresa (ventas, utilidades)."""
    with con:
        return insertar_concentrado(con, res, archivo)


def insertar_concentrado(con: sqlite3.Connection, res: excel_concentrado.Resultado,
                         archivo: str = "") -> tuple[int, int]:
    """Como guardar_concentrado, pero sin confirmar la transacción."""
    _exigir_empresa(con)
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
