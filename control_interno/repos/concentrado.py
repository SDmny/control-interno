"""RF-20 a RF-23: matrices del Concentrado anual (enero a diciembre más total).

Modo Empresa (id_sucursal=None): una fila por sucursal y una de total.
Modo Sucursal: una fila por turno (ventas) o una sola fila (netas y gastos).
Todo se calcula al consultar, así que cualquier cambio en cortes o gastos se refleja de inmediato.
Los importes van en centavos; los porcentajes, en puntos (12.5 = 12.50 %).
"""
import sqlite3
from dataclasses import dataclass, field

from control_interno.repos import reportes

MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
VISTAS = {
    "ventas": "Ventas totales",
    "netas": "Ventas netas",
    "netas_pct": "Ventas netas (%)",
    "gastos": "Gastos de operación",
}


@dataclass
class Fila:
    etiqueta: str
    valores: list  # 12 meses; None = sin dato
    total: float | int | None
    id_sucursal: int | None = None
    id_turno: int | None = None
    es_total: bool = False


@dataclass
class Matriz:
    vista: str
    anio: int
    porcentaje: bool
    filas: list[Fila] = field(default_factory=list)

    @property
    def total(self) -> Fila:
        return self.filas[-1]


def _suma(valores) -> int | None:
    conocidos = [v for v in valores if v is not None]
    return sum(conocidos) if conocidos else None


def pct(parte: int | None, base: int | None) -> float:
    """Porcentaje con dos decimales; sin divisor (cero o desconocido) da 0.00 sin error (RF-21)."""
    if not base or parte is None:
        return 0.0
    return round(parte * 100 / base, 2)


def _ventas_por_mes(con, anio):
    """{(id_sucursal, id_turno): {mes: centavos}} con nombres aparte."""
    datos: dict[tuple, list[int]] = {}
    sucursales: dict[int, str] = {}
    turnos: dict[tuple, str] = {}
    for mes in range(1, 13):
        for f in reportes.ventas_mes(con, anio, mes):
            clave = (f["id_sucursal"], f["id_turno"])
            datos.setdefault(clave, [0] * 12)[mes - 1] += f["ventas"] or 0
            sucursales[f["id_sucursal"]] = f["sucursal"]
            turnos[clave] = f["turno"] or "Sin turno"
    return datos, sucursales, turnos


def _sucursales_activas(con) -> dict[int, str]:
    return {f["id_sucursal"]: f["nombre"] for f in con.execute(
        "SELECT id_sucursal, nombre FROM sucursal WHERE activa = 1 ORDER BY nombre COLLATE NOCASE")}


def _fila(etiqueta, valores, **kw) -> Fila:
    return Fila(etiqueta, valores, _suma(valores), **kw)


def _fila_total(valores) -> Fila:
    return Fila("Total", valores, _suma(valores), es_total=True)


def _sumar_columnas(filas: list[Fila]) -> list:
    return [_suma(f.valores[m] for f in filas) for m in range(12)]


def ventas_totales(con: sqlite3.Connection, anio: int, id_sucursal: int | None = None) -> Matriz:
    """RF-20. Año sin operaciones: los 12 meses en $0.00."""
    datos, sucursales, turnos = _ventas_por_mes(con, anio)
    m = Matriz("ventas", anio, False)
    if id_sucursal is None:
        activas = _sucursales_activas(con)
        for id_s in sorted(set(activas) | set(sucursales), key=lambda i: (activas.get(i) or sucursales[i]).lower()):
            meses = [0] * 12
            for (s, _t), v in datos.items():
                if s == id_s:
                    meses = [a + b for a, b in zip(meses, v)]
            m.filas.append(_fila(activas.get(id_s) or sucursales[id_s], meses, id_sucursal=id_s))
    else:
        claves = sorted((k for k in datos if k[0] == id_sucursal), key=lambda k: turnos[k])
        for k in claves:
            m.filas.append(_fila(turnos[k], datos[k], id_sucursal=id_sucursal, id_turno=k[1]))
    m.filas.append(_fila_total(_sumar_columnas(m.filas) if m.filas else [0] * 12))
    return m


def _resultados_por_mes(con, anio) -> dict[int, dict[int, dict]]:
    return {mes: {r["id_sucursal"]: r for r in reportes.resultados_mes(con, anio, mes)}
            for mes in range(1, 13)}


def _ids_sucursales(con, id_sucursal, resultados) -> list[tuple[int, str]]:
    activas = _sucursales_activas(con)
    nombres = dict(activas)
    for mes in resultados.values():
        for id_s, r in mes.items():
            nombres.setdefault(id_s, r["sucursal"])
    if id_sucursal is not None:
        return [(id_sucursal, nombres.get(id_sucursal, ""))]
    return sorted(nombres.items(), key=lambda kv: kv[1].lower())


def ventas_netas(con: sqlite3.Connection, anio: int, id_sucursal: int | None = None,
                 porcentaje: bool = False) -> Matriz:
    """RF-21. Venta neta = utilidad del mes (ventas - costo - gastos).

    En pesos, o en porcentaje: en Sucursal, sobre sus ventas totales; en Empresa, lo que cada
    sucursal aporta al neto de la empresa. Un divisor en cero da 0.00 %.
    """
    resultados = _resultados_por_mes(con, anio)
    ids = _ids_sucursales(con, id_sucursal, resultados)
    netas = {id_s: [(resultados[m].get(id_s) or {}).get("utilidad") for m in range(1, 13)]
             for id_s, _ in ids}
    ventas = {id_s: [(resultados[m].get(id_s) or {}).get("ventas") or 0 for m in range(1, 13)]
              for id_s, _ in ids}
    m_ = Matriz("netas_pct" if porcentaje else "netas", anio, porcentaje)
    if not porcentaje:
        for id_s, nombre in ids:
            m_.filas.append(_fila(nombre, netas[id_s], id_sucursal=id_s))
        if id_sucursal is None:
            m_.filas.append(_fila_total(_sumar_columnas(m_.filas)))
        return m_
    if id_sucursal is not None:
        id_s, nombre = ids[0]
        valores = [pct(netas[id_s][i], ventas[id_s][i]) for i in range(12)]
        m_.filas.append(Fila(nombre, valores, pct(_suma(netas[id_s]), sum(ventas[id_s])),
                             id_sucursal=id_s))
        return m_
    neto_mes = [_suma(netas[id_s][i] for id_s, _ in ids) for i in range(12)]
    neto_anio = _suma(neto_mes)
    for id_s, nombre in ids:
        m_.filas.append(Fila(nombre, [pct(netas[id_s][i], neto_mes[i]) for i in range(12)],
                             pct(_suma(netas[id_s]), neto_anio), id_sucursal=id_s))
    m_.filas.append(Fila("Total", [100.0 if neto_mes[i] else 0.0 for i in range(12)],
                         100.0 if neto_anio else 0.0, es_total=True))
    return m_


def gastos(con: sqlite3.Connection, anio: int, id_sucursal: int | None = None) -> Matriz:
    """RF-22: gastos de operación capturados; son la parte editable del concentrado."""
    capturado = {(f["id_sucursal"], f["mes"]): f["gastos_operacion"] for f in con.execute(
        "SELECT id_sucursal, mes, gastos_operacion FROM resultado_mensual WHERE anio = ?", (anio,))}
    resultados = _resultados_por_mes(con, anio)
    m = Matriz("gastos", anio, False)
    for id_s, nombre in _ids_sucursales(con, id_sucursal, resultados):
        m.filas.append(_fila(nombre, [capturado.get((id_s, mes), 0) for mes in range(1, 13)],
                             id_sucursal=id_s))
    if id_sucursal is None:
        m.filas.append(_fila_total(_sumar_columnas(m.filas) if m.filas else [0] * 12))
    return m


def matriz(con: sqlite3.Connection, vista: str, anio: int, id_sucursal: int | None = None) -> Matriz:
    if vista == "ventas":
        return ventas_totales(con, anio, id_sucursal)
    if vista == "netas":
        return ventas_netas(con, anio, id_sucursal)
    if vista == "netas_pct":
        return ventas_netas(con, anio, id_sucursal, porcentaje=True)
    if vista == "gastos":
        return gastos(con, anio, id_sucursal)
    raise ValueError(f"Vista no válida: {vista}")
