"""RF-22, RF-28, RF-29: captura del estado de resultados y de los gastos del mes.

Los gastos y el costo de mercancía se capturan por sucursal y mes en `resultado_mensual`.
Las ventas y la utilidad se calculan; el contador puede sobrescribirlas (RF-29) y su cifra queda
marcada como manual. Todo cambio a un mes anterior al actual queda en la bitácora.
"""
import json
import sqlite3
from dataclasses import dataclass
from datetime import date

from control_interno.repos import reportes

MSG_IMPORTE = "Ingrese un importe válido igual o mayor a cero."
MSG_FALLO = "No se pudo guardar el estado de resultados. Intente nuevamente."
MSG_CERRADO = "Este mes pertenece a un ejercicio cerrado y no puede modificarse."
MSG_SUCURSAL = "Seleccione una sucursal activa."
MSG_SOLO_EMPRESA = "La generación de Estado de Resultados solo está disponible en el nivel general de la Empresa."
MSG_INCOMPLETO = "Complete el costo de mercancía y los gastos de operación de todas las sucursales."


@dataclass
class DatosMes:
    """Lo que el contador captura de una sucursal en un mes (centavos)."""
    id_sucursal: int
    costo: int = 0
    gastos: int = 0
    ventas_manual: int | None = None    # None = usar las ventas calculadas
    utilidad_manual: int | None = None  # None = ventas - costo - gastos


def es_mes_anterior(anio: int, mes: int, hoy: date | None = None) -> bool:
    hoy = hoy or date.today()
    return (anio, mes) < (hoy.year, hoy.month)


def mes_cerrado(con: sqlite3.Connection, anio: int, mes: int) -> bool:
    """El mes ya se archivó con un cierre de ejercicio (RF-09)."""
    fila = con.execute(
        "SELECT 1 FROM registro_diario WHERE archivado = 1 AND fecha BETWEEN ? AND ? LIMIT 1",
        (f"{anio:04d}-{mes:02d}-01", f"{anio:04d}-{mes:02d}-31")).fetchone()
    return fila is not None


def _validar(d: DatosMes) -> None:
    for valor in (d.costo, d.gastos, d.ventas_manual):
        if valor is not None and (not isinstance(valor, int) or valor < 0):
            raise ValueError(MSG_IMPORTE)


def _sucursal_activa(con: sqlite3.Connection, id_sucursal: int) -> None:
    if con.execute("SELECT 1 FROM sucursal WHERE id_sucursal = ?", (id_sucursal,)).fetchone() is None:
        raise ValueError(MSG_SUCURSAL)


def _guardar_fila(con: sqlite3.Connection, anio: int, mes: int, d: DatosMes, confirmado: int) -> None:
    con.execute(
        """
        INSERT INTO resultado_mensual (anio, mes, id_sucursal, costo_mercancia, gastos_operacion,
                                       ventas_manual, utilidad_manual, confirmado)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (anio, mes, id_sucursal) DO UPDATE SET
            costo_mercancia = excluded.costo_mercancia, gastos_operacion = excluded.gastos_operacion,
            ventas_manual = excluded.ventas_manual, utilidad_manual = excluded.utilidad_manual,
            confirmado = excluded.confirmado
        """,
        (anio, mes, d.id_sucursal, d.costo, d.gastos, d.ventas_manual, d.utilidad_manual, confirmado))


def _bitacora_mes_anterior(con: sqlite3.Connection, accion: str, anio: int, mes: int,
                           detalle: str, hoy: date | None) -> None:
    if es_mes_anterior(anio, mes, hoy):
        con.execute("INSERT INTO bitacora (accion, detalles) VALUES (?, ?)",
                    (accion, f"{anio:04d}-{mes:02d}: {detalle}"))


def gastos_de(con: sqlite3.Connection, anio: int, mes: int, id_sucursal: int) -> int:
    fila = con.execute(
        "SELECT gastos_operacion FROM resultado_mensual WHERE anio = ? AND mes = ? AND id_sucursal = ?",
        (anio, mes, id_sucursal)).fetchone()
    return fila[0] if fila else 0


def guardar_gasto(con: sqlite3.Connection, anio: int, mes: int, id_sucursal: int, monto: int,
                  hoy: date | None = None) -> None:
    """RF-22: guarda los gastos de operación de una sucursal en un mes sin tocar lo demás.
    Las ventas netas se recalculan solas porque salen de esta tabla."""
    if not isinstance(monto, int) or monto < 0:
        raise ValueError(MSG_IMPORTE)
    _sucursal_activa(con, id_sucursal)
    if mes_cerrado(con, anio, mes):
        raise ValueError(MSG_CERRADO)
    try:
        with con:
            actual = con.execute(
                "SELECT * FROM resultado_mensual WHERE anio = ? AND mes = ? AND id_sucursal = ?",
                (anio, mes, id_sucursal)).fetchone()
            anterior = actual["gastos_operacion"] if actual else 0
            d = DatosMes(id_sucursal, actual["costo_mercancia"] if actual else 0, monto,
                         actual["ventas_manual"] if actual else None,
                         actual["utilidad_manual"] if actual else None)
            _guardar_fila(con, anio, mes, d, actual["confirmado"] if actual else 0)
            _bitacora_mes_anterior(con, "EDITAR_GASTOS_MES_ANTERIOR", anio, mes,
                                   f"sucursal {id_sucursal}, gastos {anterior} -> {monto}", hoy)
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO) from e


def guardar_mes(con: sqlite3.Connection, anio: int, mes: int, filas: list[DatosMes],
                hoy: date | None = None) -> None:
    """RF-28 / RF-29: guarda todas las sucursales del mes en una transacción y lo marca confirmado."""
    if mes_cerrado(con, anio, mes):
        raise ValueError(MSG_CERRADO)
    for d in filas:
        _validar(d)
        _sucursal_activa(con, d.id_sucursal)
    try:
        with con:
            for d in filas:
                _guardar_fila(con, anio, mes, d, 1)
            _bitacora_mes_anterior(con, "EDITAR_RESULTADOS_MES_ANTERIOR", anio, mes,
                                   f"{len(filas)} sucursal(es)", hoy)
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO) from e


def estado_del_mes(con: sqlite3.Connection, anio: int, mes: int) -> list[dict]:
    """Un renglón por sucursal activa (aunque no tenga ventas) con lo que lleva el estado."""
    por_sucursal = {r["id_sucursal"]: r for r in reportes.resultados_mes(con, anio, mes)}
    salida = []
    for s in con.execute("SELECT id_sucursal, nombre FROM sucursal WHERE activa = 1 "
                         "ORDER BY nombre COLLATE NOCASE"):
        r = por_sucursal.get(s["id_sucursal"]) or {
            "id_sucursal": s["id_sucursal"], "sucursal": s["nombre"], "ventas": 0,
            "ventas_calculadas": 0, "costo": None, "gastos": None, "utilidad": None,
            "ventas_manual": False, "utilidad_manual": False, "confirmado": False}
        salida.append(r)
    return salida


def registrar_generado(con: sqlite3.Connection, anio: int, mes: int, ruta: str) -> None:
    """RF-28: guarda una foto de lo que salió en el documento."""
    datos = estado_del_mes(con, anio, mes)
    with con:
        con.execute("INSERT INTO estado_resultados (anio, mes, datos_json, ruta_archivo) VALUES (?, ?, ?, ?)",
                    (anio, mes, json.dumps(datos, ensure_ascii=False), ruta))
        con.execute("INSERT INTO reportes_generados (tipo, periodo, ruta_archivo) VALUES (?, ?, ?)",
                    ("ESTADO_RESULTADOS", f"{anio:04d}-{mes:02d}", ruta))
