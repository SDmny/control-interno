"""RF-15 a RF-18: consulta del Corte del mes.

Una sola consulta parametrizada por rango de fechas, sucursal y turno, con agrupación
elegible (GROUP BY dinámico, RF-17). Montos en centavos.
"""
import sqlite3
from dataclasses import dataclass
from datetime import date

from control_interno.servicios.periodos import rango_mes

MSG_RANGO = "Rango de fechas inválido."
MSG_SIN_DATOS = "No existen registros diarios cargados para el periodo seleccionado."

# Desglose -> (columna de fecha, etiqueta "Sucursal / Turno", GROUP BY, ORDER BY)
DESGLOSES = {
    "corte": ("r.fecha", "s.nombre || ' ' || t.nombre_turno", None,
              "r.fecha DESC, s.nombre, t.orden, t.nombre_turno"),
    "dia": ("r.fecha", "NULL", "r.fecha", "r.fecha DESC"),
    "sucursal": ("NULL", "s.nombre", "s.id_sucursal", "s.nombre"),
    "turno": ("NULL", "s.nombre || ' ' || t.nombre_turno", "t.id_turno",
              "s.nombre, t.orden, t.nombre_turno"),
}
# Qué desgloses ofrece cada contexto (RF-17).
DESGLOSES_EMPRESA = {"corte": "Cada corte", "dia": "Total por día", "sucursal": "Total por sucursal"}
DESGLOSES_SUCURSAL = {"corte": "Cada corte", "dia": "Total por día", "turno": "Total por turno"}

IMPORTES = ["total_efectivo", "total_tarjeta", "total_transferencia", "vale_diferencia",
            "total_ventas", "salida_adicional", "diferencia_corte"]


@dataclass
class Filtro:
    desde: date
    hasta: date
    id_sucursal: int | None = None   # None = todas (modo Empresa)
    id_turno: int | None = None      # solo en modo Sucursal
    desglose: str = "corte"

    def validar(self) -> None:
        if self.desde > self.hasta:
            raise ValueError(MSG_RANGO)
        if self.desglose not in DESGLOSES:
            raise ValueError(f"Desglose no válido: {self.desglose}")


def _where(f: Filtro) -> tuple[str, list]:
    sql = "WHERE r.fecha BETWEEN ? AND ?"
    params: list = [f.desde.isoformat(), f.hasta.isoformat()]
    if f.id_sucursal is not None:
        sql += " AND r.id_sucursal = ?"
        params.append(f.id_sucursal)
    if f.id_turno is not None:
        sql += " AND r.id_turno = ?"
        params.append(f.id_turno)
    return sql, params


_FROM = """
    FROM registro_diario r
    JOIN sucursal s USING (id_sucursal)
    JOIN turno t USING (id_turno)
    LEFT JOIN cajero c ON c.id_cajero = r.id_cajero
"""


def consultar(con: sqlite3.Connection, f: Filtro) -> list[sqlite3.Row]:
    """Filas de la tabla. Lanza ValueError("Rango de fechas inválido.") si desde > hasta.

    Cada fila trae: id_registro (None si es un total agrupado), fecha, etiqueta, cajero,
    cortes, archivado, id_sucursal e id_turno (en los totales, válidos solo para el desglose
    por sucursal o por turno) y los importes de IMPORTES.
    """
    f.validar()
    fecha, etiqueta, grupo, orden = DESGLOSES[f.desglose]
    where, params = _where(f)
    if grupo is None:
        columnas = ", ".join(f"r.{c}" for c in IMPORTES)
        sql = f"""
            SELECT r.id_registro, {fecha} AS fecha, {etiqueta} AS etiqueta, c.nombre AS cajero,
                   1 AS cortes, r.archivado, r.id_sucursal, r.id_turno, {columnas}
            {_FROM} {where} ORDER BY {orden}
        """
    else:
        sumas = ", ".join(f"SUM(r.{c}) AS {c}" for c in IMPORTES)
        sql = f"""
            SELECT NULL AS id_registro, {fecha} AS fecha, {etiqueta} AS etiqueta, NULL AS cajero,
                   COUNT(*) AS cortes, MAX(r.archivado) AS archivado,
                   MIN(r.id_sucursal) AS id_sucursal, MIN(r.id_turno) AS id_turno, {sumas}
            {_FROM} {where} GROUP BY {grupo} ORDER BY {orden}
        """
    return con.execute(sql, params).fetchall()


def totales(con: sqlite3.Connection, f: Filtro) -> dict:
    """Fila de totales por columna (RF-15). Sin datos, todo en 0."""
    f.validar()
    where, params = _where(f)
    sumas = ", ".join(f"COALESCE(SUM(r.{c}), 0) AS {c}" for c in IMPORTES)
    fila = con.execute(f"SELECT COUNT(*) AS cortes, {sumas} {_FROM} {where}", params).fetchone()
    return dict(fila)


def ultimo_dia(con: sqlite3.Connection, id_sucursal: int | None = None) -> date | None:
    """Último día con cortes registrados (de todas las sucursales o de una)."""
    sql = "SELECT MAX(fecha) FROM registro_diario"
    params: tuple = ()
    if id_sucursal is not None:
        sql += " WHERE id_sucursal = ?"
        params = (id_sucursal,)
    valor = con.execute(sql, params).fetchone()[0]
    return date.fromisoformat(valor) if valor else None


def filtro_inicial(con: sqlite3.Connection, id_sucursal: int | None, hoy: date | None = None) -> Filtro:
    """RF-16: en Empresa, el último día registrado de todas las sucursales;
    en una sucursal, el mes completo de su último corte. Sin cortes: hoy / el mes en curso."""
    hoy = hoy or date.today()
    ultimo = ultimo_dia(con, id_sucursal) or hoy
    if id_sucursal is None:
        return Filtro(ultimo, ultimo)
    desde, hasta = rango_mes(ultimo)
    return Filtro(desde, hasta, id_sucursal)
