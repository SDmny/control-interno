"""Datos de prueba del bloque D: dos sucursales con cortes en noviembre y diciembre."""
from datetime import date

from control_interno.repos import cajeros, cortes, empresa, sucursales, turnos

HOY = date(2026, 12, 13)


def cargar(con, anio: int = 2026, mes: int = 12) -> dict:
    """Cortes en el mes dado (días 11 y 12) y en el último día del mes anterior."""
    from control_interno.servicios.periodos import mover_mes, rango_mes
    anterior = rango_mes(mover_mes(date(anio, mes, 1), -1))[1]
    hoy = date(anio, mes, 28)
    empresa.guardar(con, "Farmacia")
    s1 = sucursales.crear(con, "Suc 1")
    s2 = sucursales.crear(con, "Suc 2")
    t = {
        "s1m": turnos.crear(con, s1, "Matutino"), "s1v": turnos.crear(con, s1, "Vespertino"),
        "s2m": turnos.crear(con, s2, "Matutino"), "s2v": turnos.crear(con, s2, "Vespertino"),
    }
    ana = cajeros.crear(con, "Ana López", s1)
    luis = cajeros.crear(con, "Luis Pérez", s2)
    ids = {}

    def corte(clave, suc, turno, fecha, ventas, efectivo, cajero, tarjeta=0, salidas=0, vale=0):
        d = cortes.DatosCorte(id_sucursal=suc, id_turno=t[turno], fecha=fecha, id_cajero=cajero,
                              ventas=ventas, efectivo=efectivo, tarjeta=tarjeta, vale=vale,
                              salidas=salidas, concepto="Gasto" if salidas else "")
        ids[clave] = cortes.guardar(con, d, hoy=hoy).id_registro

    # Mes anterior
    corte("n1", s1, "s1m", anterior, 100000, 100000, ana)            # cuadra
    corte("n2", s2, "s2m", anterior, 50000, 49000, luis)              # faltante -10.00
    # Mes dado
    corte("d1", s1, "s1m", date(anio, mes, 11), 200000, 150000, ana, tarjeta=50000)  # cuadra
    corte("d2", s1, "s1v", date(anio, mes, 11), 80000, 79500, ana)                # faltante -5.00
    corte("d3", s1, "s1m", date(anio, mes, 12), 120000, 100000, ana, tarjeta=20000, salidas=1000)  # sobrante 10.00
    corte("d4", s2, "s2m", date(anio, mes, 12), 60000, 58000, luis, salidas=1500)  # faltante -5.00
    corte("d5", s2, "s2v", date(anio, mes, 12), 40000, 40000, luis, vale=-50)    # cuadra (abajo del umbral)
    return {"s1": s1, "s2": s2, "turnos": t, "ana": ana, "luis": luis, "ids": ids}
