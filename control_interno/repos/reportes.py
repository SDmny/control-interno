"""Consultas de solo lectura para Corte del mes, Faltantes y Concentrado."""
import sqlite3
from datetime import date

# Lo que pidió el contador: faltantes por sucursal, turno, cajero o día.
_AGRUPACIONES = {
    "sucursal": ("s.nombre", "s.nombre"),
    "turno": ("s.nombre || ' ' || t.nombre_turno", "s.nombre, t.nombre_turno"),
    "cajero": ("COALESCE(c.nombre, 'Sin cajero')", "c.nombre"),
    "dia": ("r.fecha", "r.fecha"),
}


def total_a_depositar(con: sqlite3.Connection, desde: date, hasta: date) -> dict:
    """Venta de todas las sucursales menos tarjetas, vales y salidas (fórmula del Excel)."""
    fila = con.execute(
        """
        SELECT COALESCE(SUM(r.total_ventas), 0)        AS ventas,
               COALESCE(SUM(r.total_tarjeta), 0)       AS tarjeta,
               COALESCE(SUM(r.total_transferencia), 0) AS transferencia,
               COALESCE(SUM(r.vale_diferencia), 0)     AS vales,
               COALESCE(SUM(r.salida_adicional), 0)    AS salidas,
               COALESCE(SUM(r.total_efectivo), 0)      AS efectivo
        FROM registro_diario r
        WHERE r.fecha BETWEEN ? AND ?
        """,
        (desde.isoformat(), hasta.isoformat()),
    ).fetchone()
    datos = dict(fila)
    datos["a_depositar"] = (datos["ventas"] - datos["tarjeta"] - datos["transferencia"]
                            - datos["vales"] - datos["salidas"])
    return datos


def faltantes_por(con: sqlite3.Connection, desde: date, hasta: date, agrupar: str = "sucursal",
                  id_sucursal: int | None = None) -> list[sqlite3.Row]:
    """Totales de diferencias en el periodo (quincena o días elegidos)."""
    if agrupar not in _AGRUPACIONES:
        raise ValueError(f"Agrupación no válida: {agrupar}")
    etiqueta, grupo = _AGRUPACIONES[agrupar]
    sql = f"""
        SELECT {etiqueta} AS grupo,
               COUNT(*) AS cortes,
               SUM(CASE WHEN r.diferencia_corte < 0 THEN r.diferencia_corte ELSE 0 END) AS faltante,
               SUM(CASE WHEN r.diferencia_corte > 0 THEN r.diferencia_corte ELSE 0 END) AS sobrante,
               SUM(r.diferencia_corte) AS neto
        FROM registro_diario r
        JOIN sucursal s USING (id_sucursal)
        JOIN turno t USING (id_turno)
        LEFT JOIN cajero c ON c.id_cajero = r.id_cajero
        WHERE r.diferencia_corte <> 0 AND r.fecha BETWEEN ? AND ?
    """
    params: list = [desde.isoformat(), hasta.isoformat()]
    if id_sucursal is not None:
        sql += " AND r.id_sucursal = ?"
        params.append(id_sucursal)
    sql += f" GROUP BY {grupo} ORDER BY faltante"
    return con.execute(sql, params).fetchall()


def _rango_mes(anio: int, mes: int) -> tuple[str, str]:
    return f"{anio:04d}-{mes:02d}-01", f"{anio:04d}-{mes:02d}-31"


def ventas_mes(con: sqlite3.Connection, anio: int, mes: int) -> list[dict]:
    """Ventas del mes por sucursal y turno.

    Usa los cortes diarios; si una sucursal no tiene cortes ese mes, usa el
    total histórico migrado del concentrado.
    """
    desde, hasta = _rango_mes(anio, mes)
    filas = [dict(f) for f in con.execute(
        """
        SELECT s.id_sucursal, s.nombre AS sucursal, t.id_turno, t.nombre_turno AS turno,
               SUM(r.total_ventas) AS ventas
        FROM registro_diario r JOIN sucursal s USING (id_sucursal) JOIN turno t USING (id_turno)
        WHERE r.fecha BETWEEN ? AND ?
        GROUP BY s.id_sucursal, t.id_turno
        """, (desde, hasta))]
    con_cortes = {f["id_sucursal"] for f in filas}
    for f in con.execute(
        """
        SELECT s.id_sucursal, s.nombre AS sucursal, t.id_turno, t.nombre_turno AS turno,
               h.total_ventas AS ventas
        FROM venta_mensual_historica h JOIN sucursal s USING (id_sucursal)
        LEFT JOIN turno t ON t.id_turno = h.id_turno
        WHERE h.anio = ? AND h.mes = ?
        """, (anio, mes)):
        if f["id_sucursal"] not in con_cortes:
            filas.append(dict(f))
    return sorted(filas, key=lambda f: (f["sucursal"], f["turno"] or ""))


def resultados_mes(con: sqlite3.Connection, anio: int, mes: int) -> list[dict]:
    """Estado de resultados por sucursal: ventas - costo - gastos = utilidad.

    Las ventas salen de los cortes; si el contador las sobrescribió (RF-29) se usa su cifra.
    Si no se capturaron costo y gastos, usa la utilidad histórica del Excel (si existe).
    Cada renglón dice si sus ventas o su utilidad son cifras manuales.
    """
    ventas: dict[int, dict] = {}
    for f in ventas_mes(con, anio, mes):
        d = ventas.setdefault(f["id_sucursal"], {"sucursal": f["sucursal"], "ventas": 0})
        d["ventas"] += f["ventas"] or 0
    capturado = {f["id_sucursal"]: f for f in con.execute(
        "SELECT r.*, s.nombre AS sucursal FROM resultado_mensual r JOIN sucursal s USING (id_sucursal) "
        "WHERE r.anio = ? AND r.mes = ?", (anio, mes))}
    for id_suc, cap in capturado.items():  # capturó datos aunque no haya ventas
        ventas.setdefault(id_suc, {"sucursal": cap["sucursal"], "ventas": 0})
    historico = {f["id_sucursal"]: f["utilidad_neta"] for f in con.execute(
        "SELECT id_sucursal, utilidad_neta FROM utilidad_mensual WHERE anio = ? AND mes = ?",
        (anio, mes))}
    salida = []
    for id_suc, d in ventas.items():
        d["id_sucursal"] = id_suc
        d["ventas_calculadas"] = d["ventas"]
        d.update(ventas_manual=False, utilidad_manual=False, confirmado=False)
        cap = capturado.get(id_suc)
        if cap:
            if cap["ventas_manual"] is not None:
                d["ventas"], d["ventas_manual"] = cap["ventas_manual"], True
            d["confirmado"] = bool(cap["confirmado"])
            d.update(costo=cap["costo_mercancia"], gastos=cap["gastos_operacion"],
                     utilidad=d["ventas"] - cap["costo_mercancia"] - cap["gastos_operacion"])
            if cap["utilidad_manual"] is not None:
                d["utilidad"], d["utilidad_manual"] = cap["utilidad_manual"], True
        else:
            d.update(costo=None, gastos=None, utilidad=historico.get(id_suc))
        salida.append(d)
    return sorted(salida, key=lambda d: d["sucursal"])


def gastos_anuales(con: sqlite3.Connection, anio: int, hasta_mes: int = 12) -> list[dict]:
    """Gastos de operación por sucursal y mes del año (para Gasto anual global y por sucursal)."""
    return [dict(f) for f in con.execute(
        """
        SELECT s.nombre AS sucursal, g.mes, g.gastos_operacion AS gastos
        FROM resultado_mensual g JOIN sucursal s USING (id_sucursal)
        WHERE g.anio = ? AND g.mes <= ?
        ORDER BY s.nombre, g.mes
        """, (anio, hasta_mes))]


# --- RF-30: periodo incompleto, datos de gráficas e historial ------------------------
MSG_INCOMPLETO = ("El periodo seleccionado contiene información incompleta. "
                  "El reporte se generará resaltando los meses faltantes.")

_USA_VENTAS_ANUALES = {"analiticos_ventas"}
_USA_GASTOS_ANUALES = {"gasto_anual_global", "gasto_anual_sucursal"}


def meses_faltantes(con: sqlite3.Connection, anio: int, mes: int,
                    secciones: tuple[str, ...] | list[str]) -> dict[int, list[str]]:
    """Qué falta para el reporte, por mes: {mes: ["Suc 2: sin ventas", ...]}.

    Solo revisa lo que usan las secciones pedidas y las sucursales activas, y empieza en el
    primer mes del año que tiene ventas (si el programa se empezó a usar a medio año, los
    meses anteriores no cuentan como faltantes). Vacío = periodo completo.
    """
    secciones = set(secciones)
    activas = {f[0]: f[1] for f in con.execute(
        "SELECT id_sucursal, nombre FROM sucursal WHERE activa = 1 ORDER BY nombre COLLATE NOCASE")}
    if not activas:
        return {}
    ventas = {m: {f["id_sucursal"] for f in ventas_mes(con, anio, m) if f["ventas"]}
              for m in range(1, mes + 1)}
    con_datos = [m for m, ids in ventas.items() if ids]
    if not con_datos:
        return {mes: ["sin ventas registradas"]} if secciones & ({"estado_resultados"} | _USA_VENTAS_ANUALES) else {}
    primero = min(con_datos)
    gastos = {}
    for g in con.execute("SELECT mes, id_sucursal FROM resultado_mensual WHERE anio = ? AND mes <= ?",
                         (anio, mes)):
        gastos.setdefault(g[0], set()).add(g[1])

    faltan: dict[int, list[str]] = {}

    def agregar(m: int, texto: str) -> None:
        if texto not in faltan.setdefault(m, []):
            faltan[m].append(texto)

    meses_anuales = range(primero, mes + 1)
    if secciones & _USA_VENTAS_ANUALES:
        for m in meses_anuales:
            for id_suc, nombre in activas.items():
                if id_suc not in ventas[m]:
                    agregar(m, f"{nombre}: sin ventas")
    if secciones & _USA_GASTOS_ANUALES:
        for m in meses_anuales:
            for id_suc, nombre in activas.items():
                if id_suc in ventas[m] and id_suc not in gastos.get(m, set()):
                    agregar(m, f"{nombre}: sin costo y gastos capturados")
    if "estado_resultados" in secciones:
        for r in resultados_mes(con, anio, mes):
            if r["id_sucursal"] in activas and r["ventas"] and r["utilidad"] is None:
                agregar(mes, f"{r['sucursal']}: sin costo y gastos capturados")
        for id_suc, nombre in activas.items():
            if id_suc not in ventas[mes]:
                agregar(mes, f"{nombre}: sin ventas")
    return {m: faltan[m] for m in sorted(faltan) if faltan[m]}


def ventas_por_turno(con: sqlite3.Connection, anio: int, mes: int,
                     id_sucursal: int | None = None) -> dict[str, dict[str, int]]:
    """{sucursal: {turno: centavos}} del mes, para la gráfica por sucursal y turno."""
    salida: dict[str, dict[str, int]] = {}
    for f in ventas_mes(con, anio, mes):
        if id_sucursal is not None and f["id_sucursal"] != id_sucursal:
            continue
        turno = f["turno"] or "Sin turno"
        fila = salida.setdefault(f["sucursal"], {})
        fila[turno] = fila.get(turno, 0) + (f["ventas"] or 0)
    return salida


def ventas_acumuladas(con: sqlite3.Connection, anio: int, hasta_mes: int,
                      id_sucursal: int | None = None) -> dict[str, list[int]]:
    """{sucursal: [ventas de enero .. hasta_mes]} (centavos)."""
    acumulado: dict[str, list[int]] = {}
    for m in range(1, hasta_mes + 1):
        for v in ventas_mes(con, anio, m):
            if id_sucursal is not None and v["id_sucursal"] != id_sucursal:
                continue
            acumulado.setdefault(v["sucursal"], [0] * hasta_mes)[m - 1] += v["ventas"] or 0
    return acumulado


def utilidad_por_mes(con: sqlite3.Connection, anio: int, hasta_mes: int,
                     id_sucursal: int | None = None) -> list[int | None]:
    """Ganancia neta de enero a hasta_mes (centavos). None = mes sin utilidad capturada."""
    salida: list[int | None] = []
    for m in range(1, hasta_mes + 1):
        valores = [r["utilidad"] for r in resultados_mes(con, anio, m)
                   if (id_sucursal is None or r["id_sucursal"] == id_sucursal) and r["utilidad"] is not None]
        salida.append(sum(valores) if valores else None)
    return salida


def historial(con: sqlite3.Connection, limite: int = 500) -> list[sqlite3.Row]:
    """Documentos generados, del más reciente al más antiguo."""
    return con.execute(
        "SELECT id, tipo, periodo, ruta_archivo, fecha FROM reportes_generados "
        "ORDER BY fecha DESC, id DESC LIMIT ?", (limite,)).fetchall()
