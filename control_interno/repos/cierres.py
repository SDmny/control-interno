"""RF-09: cierre de ejercicio (o de mes) contable.

Un cierre llega hasta el último día de un mes. Consolida por sucursal y mes los totales de los
cortes del periodo (desde el día siguiente al cierre anterior), los guarda en ejercicio_cierre
con la ruta del respaldo previo y marca los cortes como archivados. Desde ese momento, nada en o
antes de la fecha de cierre se captura, edita ni borra (RF-10, RF-22, RF-23, RF-29, RF-31); la
base lo impide además con triggers (migración 006).

Los cortes archivados se conservan: el concentrado anual, los reportes y el corte del mes los
siguen leyendo para consulta.
"""
import calendar
import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

MSG_SIN_DATOS = "No existen datos registrados para ejecutar un cierre de ejercicio."
MSG_RESPALDO = "No se pudo crear el respaldo previo. El cierre no se realizó."
MSG_FECHA_FUTURA = "La fecha de cierre no puede ser posterior a hoy."
MSG_FALLO = "No se pudo realizar el cierre. No se modificó la información."
MSG_CERRADO = "Este mes pertenece a un ejercicio cerrado y no puede modificarse."


def msg_ya_cerrado(ultimo: date) -> str:
    return f"Ese periodo ya está cerrado. El último cierre llega al {ultimo:%d/%m/%Y}."


def msg_fecha_cerrada(ultimo: date) -> str:
    """RF-10: la fecha no puede ser anterior al último cierre de ejercicio."""
    return (f"La fecha pertenece a un ejercicio cerrado (cerrado hasta el {ultimo:%d/%m/%Y}). "
            "Elija una fecha posterior.")


# --- consultas que usan las demás pantallas -----------------------------------------
def ultimo_cierre(con: sqlite3.Connection) -> date | None:
    fila = con.execute("SELECT MAX(fecha_cierre) FROM ejercicio_cierre").fetchone()
    return date.fromisoformat(fila[0]) if fila and fila[0] else None


def fecha_cerrada(con: sqlite3.Connection, fecha: date | str) -> bool:
    ultimo = ultimo_cierre(con)
    if ultimo is None:
        return False
    fecha = date.fromisoformat(fecha) if isinstance(fecha, str) else fecha
    return fecha <= ultimo


def mes_cerrado(con: sqlite3.Connection, anio: int, mes: int) -> bool:
    """El mes ya entró en un cierre (o trae cortes archivados de una base anterior)."""
    if fecha_cerrada(con, date(anio, mes, 1)):
        return True
    fila = con.execute(
        "SELECT 1 FROM registro_diario WHERE archivado = 1 AND fecha BETWEEN ? AND ? LIMIT 1",
        (f"{anio:04d}-{mes:02d}-01", f"{anio:04d}-{mes:02d}-31")).fetchone()
    return fila is not None


def corte_cerrado(con: sqlite3.Connection, corte: sqlite3.Row) -> bool:
    return bool(corte["archivado"]) or fecha_cerrada(con, corte["fecha"])


def primera_fecha_abierta(con: sqlite3.Connection) -> date | None:
    """Primer día que se puede capturar (el siguiente al último cierre). None = sin cierres."""
    ultimo = ultimo_cierre(con)
    return ultimo + timedelta(days=1) if ultimo else None


# --- resumen del periodo ---------------------------------------------------------------
@dataclass
class Resumen:
    desde: date
    hasta: date
    sucursales: list[dict] = field(default_factory=list)  # una por sucursal, con sus meses
    totales: dict = field(default_factory=dict)
    faltantes_por_atender: int = 0

    @property
    def cortes(self) -> int:
        return self.totales.get("cortes", 0)

    @property
    def vacio(self) -> bool:
        return self.cortes == 0 and self.totales.get("ventas_historicas", 0) == 0 \
            and not any(s["meses_historicos"] for s in self.sucursales)

    def a_json(self) -> str:
        return json.dumps({
            "desde": self.desde.isoformat(), "hasta": self.hasta.isoformat(),
            "sucursales": self.sucursales, "totales": self.totales,
            "faltantes_por_atender": self.faltantes_por_atender,
        }, ensure_ascii=False)


_CAMPOS = ("cortes", "ventas", "efectivo", "tarjeta", "transferencia", "vale", "salidas", "diferencia")


def fin_de_mes(anio: int, mes: int) -> date:
    return date(anio, mes, calendar.monthrange(anio, mes)[1])


def _inicio_periodo(con: sqlite3.Connection, hasta: date) -> date:
    abierta = primera_fecha_abierta(con)
    if abierta:
        return abierta
    fila = con.execute(
        """SELECT MIN(f) FROM (
               SELECT MIN(fecha) AS f FROM registro_diario
               UNION ALL
               SELECT MIN(printf('%04d-%02d-01', anio, mes)) FROM venta_mensual_historica)""").fetchone()
    return date.fromisoformat(fila[0]) if fila and fila[0] else hasta.replace(day=1)


def resumen(con: sqlite3.Connection, anio: int, mes: int) -> Resumen:
    """Lo que consolidaría un cierre hasta el fin de ese mes (sin validar ni guardar nada)."""
    hasta = fin_de_mes(anio, mes)
    desde = min(_inicio_periodo(con, hasta), hasta)
    r = Resumen(desde, hasta)
    filas = con.execute(
        """
        SELECT s.id_sucursal, s.nombre, substr(r.fecha, 1, 7) AS periodo,
               COUNT(*) AS cortes, SUM(r.total_ventas) AS ventas, SUM(r.total_efectivo) AS efectivo,
               SUM(r.total_tarjeta) AS tarjeta, SUM(r.total_transferencia) AS transferencia,
               SUM(r.vale_diferencia) AS vale, SUM(r.salida_adicional) AS salidas,
               SUM(r.diferencia_corte) AS diferencia
        FROM registro_diario r JOIN sucursal s USING (id_sucursal)
        WHERE r.fecha BETWEEN ? AND ?
        GROUP BY s.id_sucursal, periodo
        ORDER BY s.clave IS NULL, s.clave, s.nombre, periodo
        """, (desde.isoformat(), hasta.isoformat())).fetchall()
    historicas = con.execute(
        """
        SELECT s.id_sucursal, s.nombre, printf('%04d-%02d', v.anio, v.mes) AS periodo,
               SUM(v.total_ventas) AS ventas
        FROM venta_mensual_historica v JOIN sucursal s USING (id_sucursal)
        WHERE printf('%04d-%02d-01', v.anio, v.mes) BETWEEN ? AND ?
        GROUP BY s.id_sucursal, periodo
        """, (desde.replace(day=1).isoformat(), hasta.isoformat())).fetchall()
    gastos = con.execute(
        """
        SELECT id_sucursal, printf('%04d-%02d', anio, mes) AS periodo,
               costo_mercancia AS costo, gastos_operacion AS gastos
        FROM resultado_mensual
        WHERE printf('%04d-%02d-01', anio, mes) BETWEEN ? AND ?
        """, (desde.replace(day=1).isoformat(), hasta.isoformat())).fetchall()

    por_sucursal: dict[int, dict] = {}

    def sucursal(id_, nombre):
        return por_sucursal.setdefault(id_, {
            "id_sucursal": id_, "nombre": nombre, "meses": {}, "meses_historicos": {},
            **{c: 0 for c in _CAMPOS}})

    for f in filas:
        s = sucursal(f["id_sucursal"], f["nombre"])
        s["meses"][f["periodo"]] = {c: f[c] or 0 for c in _CAMPOS}
        for c in _CAMPOS:
            s[c] += f[c] or 0
    con_cortes = {(f["id_sucursal"], f["periodo"]) for f in filas}
    for f in historicas:
        if (f["id_sucursal"], f["periodo"]) in con_cortes:
            continue  # el concentrado usa los cortes cuando los hay
        sucursal(f["id_sucursal"], f["nombre"])["meses_historicos"][f["periodo"]] = f["ventas"] or 0
    for f in gastos:
        if f["id_sucursal"] in por_sucursal:
            mes_ = por_sucursal[f["id_sucursal"]]["meses"].setdefault(f["periodo"], {})
            mes_.update(costo=f["costo"], gastos=f["gastos"])

    r.sucursales = list(por_sucursal.values())
    r.totales = {c: sum(s[c] for s in r.sucursales) for c in _CAMPOS}
    r.totales["ventas_historicas"] = sum(sum(s["meses_historicos"].values()) for s in r.sucursales)
    r.faltantes_por_atender = con.execute(
        """SELECT COUNT(*) FROM faltantes_caja f JOIN registro_diario r USING (id_registro)
           WHERE f.estado = 'POR_ATENDER' AND r.fecha BETWEEN ? AND ?""",
        (desde.isoformat(), hasta.isoformat())).fetchone()[0]
    return r


# --- cierre ---------------------------------------------------------------------------
def validar(con: sqlite3.Connection, anio: int, mes: int, hoy: date | None = None) -> Resumen:
    """Revisa que se pueda cerrar hasta el fin de ese mes y regresa el resumen."""
    hoy = hoy or date.today()
    hasta = fin_de_mes(anio, mes)
    if hasta > hoy:
        raise ValueError(MSG_FECHA_FUTURA)
    ultimo = ultimo_cierre(con)
    if ultimo is not None and hasta <= ultimo:
        raise ValueError(msg_ya_cerrado(ultimo))
    r = resumen(con, anio, mes)
    if r.vacio:
        raise ValueError(MSG_SIN_DATOS)
    return r


@dataclass
class Cierre:
    id_ejercicio: int
    resumen: Resumen
    ruta_respaldo: str


def cerrar(con: sqlite3.Connection, anio: int, mes: int, respaldar: Callable[[], object],
           hoy: date | None = None) -> Cierre:
    """Ejecuta el cierre. `respaldar` crea el respaldo previo y regresa su ruta (RF-34);
    si falla, el cierre se cancela sin tocar nada."""
    r = validar(con, anio, mes, hoy)
    try:
        ruta = str(respaldar())
    except Exception as e:
        raise ValueError(MSG_RESPALDO) from e
    try:
        with con:
            con.execute("UPDATE registro_diario SET archivado = 1 WHERE fecha <= ? AND archivado = 0",
                        (r.hasta.isoformat(),))
            id_ = con.execute(
                "INSERT INTO ejercicio_cierre (fecha_inicio, fecha_cierre, totales_consolidados_json, "
                "ruta_respaldo, fecha_ejecucion) VALUES (?, ?, ?, ?, ?)",
                (r.desde.isoformat(), r.hasta.isoformat(), r.a_json(), ruta,
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"))).lastrowid
            con.execute(
                "INSERT INTO bitacora (accion, detalles) VALUES ('CIERRE_EJERCICIO', ?)",
                (f"Cierre {id_} del {r.desde:%d/%m/%Y} al {r.hasta:%d/%m/%Y}: {r.cortes} cortes, "
                 f"ventas {r.totales.get('ventas', 0)} centavos. Respaldo previo: {ruta}",))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO) from e
    return Cierre(id_, r, ruta)


def listar(con: sqlite3.Connection) -> list[dict]:
    salida = []
    for f in con.execute("SELECT * FROM ejercicio_cierre ORDER BY fecha_cierre DESC"):
        datos = json.loads(f["totales_consolidados_json"])
        salida.append({**dict(f), "totales": datos.get("totales", {}),
                       "sucursales": datos.get("sucursales", [])})
    return salida
