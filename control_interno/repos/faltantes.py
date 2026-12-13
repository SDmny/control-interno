"""RF-24 a RF-27: incidencias de Faltantes de caja (faltantes y sobrantes).

Las incidencias se crean al guardar un corte (RF-19, repos/cortes.py). Aquí se consultan
y se cambia su estado (uno o varios a la vez) y su nota. Importes en centavos:
negativo = faltante, positivo = sobrante.
"""
import sqlite3
from dataclasses import dataclass
from datetime import date

from control_interno.servicios.periodos import rango_mes

POR_ATENDER = "POR_ATENDER"
ATENDIDO = "ATENDIDO"
ESTADOS = {POR_ATENDER: "Por atender", ATENDIDO: "Atendido"}

MSG_RANGO = "Rango de fechas inválido."
MSG_SIN_INCIDENCIAS = "No se encontraron diferencias de caja en el periodo especificado."
MSG_SIN_PENDIENTES = "No hay faltantes por atender registrados en este mes."
MSG_FALLO_UNO = "No se pudo actualizar el estado de la incidencia."
MSG_FALLO_VARIOS = "No se pudo actualizar el estado de las incidencias seleccionadas."
MSG_ESTADO = "Estado no válido."
MSG_NINGUNA = "Seleccione al menos una incidencia."


@dataclass
class Filtro:
    desde: date
    hasta: date
    id_sucursal: int | None = None
    estado: str | None = POR_ATENDER   # None = todos
    tipo: str | None = None            # None, "faltante" o "sobrante"

    def validar(self) -> None:
        if self.desde > self.hasta:
            raise ValueError(MSG_RANGO)
        if self.estado not in (None, *ESTADOS):
            raise ValueError(MSG_ESTADO)


def filtro_predeterminado(hoy: date | None = None, id_sucursal: int | None = None) -> Filtro:
    """RF-27: solo Por atender del mes en curso (mes y año del reloj del sistema)."""
    desde, hasta = rango_mes(hoy or date.today())
    return Filtro(desde, hasta, id_sucursal, POR_ATENDER)


def es_predeterminado(f: Filtro, hoy: date | None = None) -> bool:
    base = filtro_predeterminado(hoy, f.id_sucursal)
    return (f.desde, f.hasta, f.estado, f.tipo) == (base.desde, base.hasta, base.estado, None)


def mensaje_vacio(f: Filtro, hoy: date | None = None) -> str:
    return MSG_SIN_PENDIENTES if es_predeterminado(f, hoy) else MSG_SIN_INCIDENCIAS


_SELECT = """
    SELECT f.id_faltante, f.id_registro, f.importe, f.estado, f.nota, f.fecha_estado,
           r.fecha, r.id_sucursal, s.nombre AS sucursal, t.nombre_turno AS turno,
           c.nombre AS cajero, r.archivado
    FROM faltantes_caja f
    JOIN registro_diario r USING (id_registro)
    JOIN sucursal s ON s.id_sucursal = r.id_sucursal
    JOIN turno t ON t.id_turno = r.id_turno
    LEFT JOIN cajero c ON c.id_cajero = r.id_cajero
"""


def listar(con: sqlite3.Connection, f: Filtro) -> list[sqlite3.Row]:
    """Incidencias del filtro, de la más reciente a la más antigua (RF-24)."""
    f.validar()
    sql = _SELECT + " WHERE r.fecha BETWEEN ? AND ?"
    params: list = [f.desde.isoformat(), f.hasta.isoformat()]
    if f.id_sucursal is not None:
        sql += " AND r.id_sucursal = ?"
        params.append(f.id_sucursal)
    if f.estado is not None:
        sql += " AND f.estado = ?"
        params.append(f.estado)
    if f.tipo == "faltante":
        sql += " AND f.importe < 0"
    elif f.tipo == "sobrante":
        sql += " AND f.importe > 0"
    sql += " ORDER BY r.fecha DESC, s.nombre, t.orden, t.nombre_turno"
    return con.execute(sql, params).fetchall()


def obtener(con: sqlite3.Connection, id_faltante: int) -> sqlite3.Row | None:
    return con.execute(_SELECT + " WHERE f.id_faltante = ?", (id_faltante,)).fetchone()


def resumen(filas: list[sqlite3.Row]) -> dict:
    """Totales de una lista: faltante (negativo), sobrante (positivo), neto y cuántas."""
    faltante = sum(f["importe"] for f in filas if f["importe"] < 0)
    sobrante = sum(f["importe"] for f in filas if f["importe"] > 0)
    return {"incidencias": len(filas), "faltante": faltante, "sobrante": sobrante,
            "neto": faltante + sobrante}


def actualizar(con: sqlite3.Connection, id_faltante: int, estado: str, nota: str | None) -> None:
    """RF-25: cambia estado y nota de una incidencia. Reversible."""
    if estado not in ESTADOS:
        raise ValueError(MSG_ESTADO)
    nota = (nota or "").strip() or None
    try:
        with con:
            antes = con.execute("SELECT estado FROM faltantes_caja WHERE id_faltante = ?",
                                (id_faltante,)).fetchone()
            if antes is None:
                raise sqlite3.DataError("no existe")
            con.execute(
                """UPDATE faltantes_caja SET estado = ?, nota = ?,
                       fecha_estado = CASE WHEN estado = ? THEN fecha_estado ELSE CURRENT_TIMESTAMP END
                   WHERE id_faltante = ?""", (estado, nota, estado, id_faltante))
            if antes["estado"] != estado:
                con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('ESTADO_FALTANTE', ?)",
                            (f"Incidencia {id_faltante}: {antes['estado']} -> {estado}",))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO_UNO) from e


def cambiar_estado(con: sqlite3.Connection, ids: list[int], estado: str) -> int:
    """RF-26: cambia el estado de varias incidencias en una sola transacción.

    Si alguna falla (por ejemplo, ya no existe), no se cambia ninguna.
    Regresa cuántas cambiaron de estado (las que ya lo tenían no cuentan).
    """
    if estado not in ESTADOS:
        raise ValueError(MSG_ESTADO)
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise ValueError(MSG_NINGUNA)
    marcas = ",".join("?" * len(ids))
    try:
        with con:
            existentes = con.execute(
                f"SELECT COUNT(*) FROM faltantes_caja WHERE id_faltante IN ({marcas})", ids).fetchone()[0]
            if existentes != len(ids):
                raise sqlite3.DataError("alguna incidencia ya no existe")
            cambiadas = con.execute(
                f"""UPDATE faltantes_caja SET estado = ?, fecha_estado = CURRENT_TIMESTAMP
                    WHERE id_faltante IN ({marcas}) AND estado <> ?""", (estado, *ids, estado)).rowcount
            con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('ESTADO_FALTANTE_MASIVO', ?)",
                        (f"{cambiadas} incidencias -> {estado}: {', '.join(map(str, ids))}",))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO_VARIOS) from e
    return cambiadas
