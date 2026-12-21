"""RF-10 a RF-14 y RF-19: captura del corte diario por sucursal, turno y fecha.

Guardar un corte y crear (o ajustar) su incidencia en faltantes_caja ocurre en
una sola transacción: si algo falla, no se guarda nada.
"""
import sqlite3
from dataclasses import dataclass
from datetime import date

from control_interno.repos import cierres, configuracion
from control_interno.servicios.corte import calcular_diferencia, genera_faltante

MSG_SUCURSAL = "Seleccione una sucursal activa."
MSG_TURNO = "Seleccione un turno activo de la sucursal."
MSG_FECHA_FUTURA = "La fecha del corte no puede ser posterior a hoy."
MSG_DUPLICADO = ("El corte para este turno y fecha ya ha sido registrado. "
                 "¿Desea abrirlo para editarlo?")
MSG_IMPORTE = "Ingrese un importe válido igual o mayor a cero."
MSG_CONCEPTO = "Especifique el motivo de la salida adicional."
MSG_CAJERO = "Debe seleccionar al cajero responsable del turno."
MSG_CAJERO_INACTIVO = "El cajero seleccionado está inactivo. Elija otro o actívelo en Catálogos › Cajeros."
MSG_CERRADO = "Este mes pertenece a un ejercicio cerrado y no puede modificarse."
MSG_FALLO = "No se pudo guardar el corte. Intente nuevamente."
MSG_FALLO_ELIMINAR = "No se pudo eliminar el corte. Intente nuevamente."


class CorteDuplicado(ValueError):
    """Ya hay un corte para esa sucursal, turno y fecha (RF-10)."""

    def __init__(self, id_registro: int):
        super().__init__(MSG_DUPLICADO)
        self.id_registro = id_registro


@dataclass
class DatosCorte:
    """Lo que se captura en pantalla. Montos en centavos."""
    id_sucursal: int | None
    id_turno: int | None
    fecha: date
    id_cajero: int | None
    ventas: int = 0
    efectivo: int = 0
    tarjeta: int = 0
    transferencia: int = 0
    vale: int = 0          # Vale Dif: puede ser negativo
    salidas: int = 0       # puede ser negativo (ajustes del Excel)
    concepto: str = ""

    @property
    def diferencia(self) -> int:
        return calcular_diferencia(ventas=self.ventas, efectivo=self.efectivo, tarjeta=self.tarjeta,
                                   transferencia=self.transferencia, vale=self.vale,
                                   salidas=self.salidas)


@dataclass
class Guardado:
    id_registro: int
    diferencia: int
    faltante: str  # "creado", "actualizado", "quitado" o "" si no hubo cambio


def umbral(con: sqlite3.Connection) -> int:
    return int(configuracion.leer(con, "umbral_faltante_centavos", "100"))


def buscar(con: sqlite3.Connection, id_sucursal: int, id_turno: int, fecha: date) -> int | None:
    fila = con.execute(
        "SELECT id_registro FROM registro_diario WHERE id_sucursal = ? AND id_turno = ? AND fecha = ?",
        (id_sucursal, id_turno, fecha.isoformat())).fetchone()
    return fila[0] if fila else None


def obtener(con: sqlite3.Connection, id_registro: int) -> sqlite3.Row | None:
    return con.execute(
        """
        SELECT r.*, c.nombre AS cajero, t.nombre_turno AS turno, f.estado AS estado_faltante
        FROM registro_diario r
        JOIN turno t USING (id_turno)
        LEFT JOIN cajero c USING (id_cajero)
        LEFT JOIN faltantes_caja f USING (id_registro)
        WHERE r.id_registro = ?
        """, (id_registro,)).fetchone()


def listar_mes(con: sqlite3.Connection, id_sucursal: int, anio: int, mes: int) -> list[sqlite3.Row]:
    """Cortes de una sucursal en un mes, del más reciente al más antiguo."""
    return con.execute(
        """
        SELECT r.id_registro, r.fecha, t.nombre_turno AS turno, c.nombre AS cajero,
               r.total_ventas, r.total_efectivo, r.total_tarjeta, r.total_transferencia,
               r.vale_diferencia, r.salida_adicional, r.concepto_salida,
               r.diferencia_corte, r.origen, r.archivado,
               f.estado AS estado_faltante
        FROM registro_diario r
        JOIN turno t USING (id_turno)
        LEFT JOIN cajero c USING (id_cajero)
        LEFT JOIN faltantes_caja f USING (id_registro)
        WHERE r.id_sucursal = ? AND r.fecha LIKE ?
        ORDER BY r.fecha DESC, t.orden, t.nombre_turno
        """, (id_sucursal, f"{anio:04d}-{mes:02d}-%")).fetchall()


def validar(con: sqlite3.Connection, d: DatosCorte, id_registro: int | None = None,
            hoy: date | None = None, cajero_nuevo: bool = False) -> None:
    """Lanza ValueError con el mensaje de la ERS. CorteDuplicado si ya existe.

    cajero_nuevo=True: escribieron un nombre que aún no está en el catálogo; se revisa todo
    lo demás antes de registrarlo, para no dar de alta cajeros de un corte que no se guarda.
    """
    hoy = hoy or date.today()
    anterior = obtener(con, id_registro) if id_registro is not None else None
    if anterior is not None and cierres.corte_cerrado(con, anterior):
        raise ValueError(MSG_CERRADO)
    if d.id_sucursal is None or not con.execute(
            "SELECT 1 FROM sucursal WHERE id_sucursal = ? AND activa = 1", (d.id_sucursal,)).fetchone():
        raise ValueError(MSG_SUCURSAL)
    # El turno debe estar activo, salvo que sea el que el corte ya tenía.
    mismo_turno = anterior is not None and anterior["id_turno"] == d.id_turno
    if d.id_turno is None or not con.execute(
            "SELECT 1 FROM turno WHERE id_turno = ? AND id_sucursal = ? AND (activo = 1 OR ?)",
            (d.id_turno, d.id_sucursal, int(mismo_turno))).fetchone():
        raise ValueError(MSG_TURNO)
    if d.fecha > hoy:
        raise ValueError(MSG_FECHA_FUTURA)
    if cierres.fecha_cerrada(con, d.fecha):  # RF-09: no se captura antes del último cierre
        raise ValueError(cierres.msg_fecha_cerrada(cierres.ultimo_cierre(con)))
    existente = buscar(con, d.id_sucursal, d.id_turno, d.fecha)
    if existente is not None and existente != id_registro:
        raise CorteDuplicado(existente)
    for monto in (d.ventas, d.efectivo, d.tarjeta, d.transferencia):
        if monto < 0:
            raise ValueError(MSG_IMPORTE)
    if d.salidas > 0 and not d.concepto.strip():
        raise ValueError(MSG_CONCEPTO)
    if cajero_nuevo:
        return
    if d.id_cajero is None:
        raise ValueError(MSG_CAJERO)
    cajero = con.execute("SELECT activo FROM cajero WHERE id_cajero = ?", (d.id_cajero,)).fetchone()
    if cajero is None:
        raise ValueError(MSG_CAJERO)
    if not cajero["activo"] and (anterior is None or anterior["id_cajero"] != d.id_cajero):
        raise ValueError(MSG_CAJERO_INACTIVO)


def guardar(con: sqlite3.Connection, d: DatosCorte, id_registro: int | None = None,
            hoy: date | None = None) -> Guardado:
    """Alta (id_registro=None) o edición de un corte, con su faltante, en una transacción."""
    hoy = hoy or date.today()
    validar(con, d, id_registro, hoy)
    valores = (d.id_sucursal, d.id_turno, d.fecha.isoformat(), d.id_cajero, d.ventas, d.efectivo,
               d.tarjeta, d.transferencia, d.vale, d.salidas, d.concepto.strip() or None)
    try:
        with con:
            if id_registro is None:
                id_registro = con.execute(
                    """
                    INSERT INTO registro_diario (
                        id_sucursal, id_turno, fecha, id_cajero, total_ventas, total_efectivo,
                        total_tarjeta, total_transferencia, vale_diferencia, salida_adicional,
                        concepto_salida, origen)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CAPTURA')
                    """, valores).lastrowid
            else:
                anterior = obtener(con, id_registro)
                con.execute(
                    """
                    UPDATE registro_diario SET
                        id_sucursal = ?, id_turno = ?, fecha = ?, id_cajero = ?, total_ventas = ?,
                        total_efectivo = ?, total_tarjeta = ?, total_transferencia = ?,
                        vale_diferencia = ?, salida_adicional = ?, concepto_salida = ?
                    WHERE id_registro = ?
                    """, (*valores, id_registro))
                _registrar_edicion(con, id_registro, anterior, d, hoy)
            accion = _sincronizar_faltante(con, id_registro, d.diferencia, umbral(con))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO) from e
    return Guardado(id_registro, d.diferencia, accion)


def eliminar(con: sqlite3.Connection, id_registro: int) -> None:
    """Borra un corte y su incidencia de faltantes (ON DELETE CASCADE) y lo anota en la bitácora.

    No se pueden borrar cortes de un ejercicio cerrado.
    """
    r = obtener(con, id_registro)
    if r is None:
        raise ValueError(MSG_FALLO_ELIMINAR)
    if cierres.corte_cerrado(con, r):
        raise ValueError(MSG_CERRADO)
    sucursal = con.execute("SELECT nombre FROM sucursal WHERE id_sucursal = ?",
                           (r["id_sucursal"],)).fetchone()[0]
    try:
        with con:
            con.execute("DELETE FROM registro_diario WHERE id_registro = ?", (id_registro,))
            con.execute(
                "INSERT INTO bitacora (accion, detalles) VALUES ('ELIMINAR_CORTE', ?)",
                (f"Corte {id_registro}: {sucursal} {r['fecha']} {r['turno']}, venta "
                 f"{r['total_ventas']}, diferencia {r['diferencia_corte']}"
                 + (f", incidencia {r['estado_faltante']}" if r["estado_faltante"] else ""),))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO_ELIMINAR) from e


def cambia_origen(anterior: sqlite3.Row, d: DatosCorte) -> bool:
    """¿La edición mueve el corte a otra fecha o turno? (la pantalla pide confirmarlo)"""
    return anterior["fecha"] != d.fecha.isoformat() or anterior["id_turno"] != d.id_turno


def _registrar_edicion(con: sqlite3.Connection, id_registro: int, anterior: sqlite3.Row,
                       d: DatosCorte, hoy: date) -> None:
    """Bitácora (ERS 3.3.2): cambios de fecha o turno y ediciones de meses anteriores."""
    mes_actual = hoy.strftime("%Y-%m")
    if cambia_origen(anterior, d):
        turno = con.execute("SELECT nombre_turno FROM turno WHERE id_turno = ?",
                            (d.id_turno,)).fetchone()[0]
        con.execute(
            "INSERT INTO bitacora (accion, detalles) VALUES ('CAMBIO_FECHA_TURNO_CORTE', ?)",
            (f"Corte {id_registro}: {anterior['fecha']} {anterior['turno']} -> "
             f"{d.fecha.isoformat()} {turno}",))
    elif d.fecha.strftime("%Y-%m") < mes_actual:
        con.execute(
            "INSERT INTO bitacora (accion, detalles) VALUES ('EDITAR_CORTE_MES_ANTERIOR', ?)",
            (f"Corte {id_registro} del {d.fecha.isoformat()}",))


def _sincronizar_faltante(con: sqlite3.Connection, id_registro: int, diferencia: int,
                          umbral_: int) -> str:
    """RF-19. Si cambia un corte ya guardado, su incidencia se ajusta:
    sigue arriba del umbral -> se actualiza el importe (conserva su estado);
    queda abajo -> se quita si aún estaba Por atender (si ya se atendió, se conserva).
    """
    actual = con.execute("SELECT importe, estado FROM faltantes_caja WHERE id_registro = ?",
                         (id_registro,)).fetchone()
    if genera_faltante(diferencia, umbral_):
        if actual is None:
            con.execute("INSERT INTO faltantes_caja (id_registro, importe) VALUES (?, ?)",
                        (id_registro, diferencia))
            return "creado"
        if actual["importe"] != diferencia:
            con.execute("UPDATE faltantes_caja SET importe = ? WHERE id_registro = ?",
                        (diferencia, id_registro))
            return "actualizado"
        return ""
    if actual is not None and actual["estado"] == "POR_ATENDER":
        con.execute("DELETE FROM faltantes_caja WHERE id_registro = ?", (id_registro,))
        return "quitado"
    return ""
