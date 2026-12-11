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
    """Entrevista: venta total de todas las sucursales menos tarjetas.

    El Excel además resta vales y salidas; se respeta eso. El CD queda fuera
    hasta confirmar (ver docs/migracion-excel.md).
    """
    fila = con.execute(
        """
        SELECT COALESCE(SUM(r.total_ventas), 0)        AS ventas,
               COALESCE(SUM(r.total_tarjeta), 0)       AS tarjeta,
               COALESCE(SUM(r.total_transferencia), 0) AS transferencia,
               COALESCE(SUM(r.vale_diferencia), 0)     AS vales,
               COALESCE(SUM(r.salida_adicional), 0)    AS salidas,
               COALESCE(SUM(r.total_efectivo), 0)      AS efectivo
        FROM registro_diario r JOIN sucursal s USING (id_sucursal)
        WHERE s.tipo = 'SUCURSAL' AND r.fecha BETWEEN ? AND ?
        """,
        (desde.isoformat(), hasta.isoformat()),
    ).fetchone()
    datos = dict(fila)
    datos["a_depositar"] = (datos["ventas"] - datos["tarjeta"] - datos["transferencia"]
                            - datos["vales"] - datos["salidas"])
    return datos


def faltantes_por(con: sqlite3.Connection, desde: date, hasta: date, agrupar: str = "sucursal",
                  id_sucursal: int | None = None) -> list[sqlite3.Row]:
    """Totales de diferencias en el periodo (quincena o días elegidos), solo sucursales."""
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
        WHERE s.tipo = 'SUCURSAL' AND r.diferencia_corte <> 0 AND r.fecha BETWEEN ? AND ?
    """
    params: list = [desde.isoformat(), hasta.isoformat()]
    if id_sucursal is not None:
        sql += " AND r.id_sucursal = ?"
        params.append(id_sucursal)
    sql += f" GROUP BY {grupo} ORDER BY faltante"
    return con.execute(sql, params).fetchall()
