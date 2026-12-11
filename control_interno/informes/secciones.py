"""Secciones del Informe Financiero, en el orden del documento del cliente.

auto     = el programa la arma con los datos de los cortes y del estado de resultados.
llenado  = renglones libres (concepto, importe, nota) que captura el contador; no vienen en los Excel.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Seccion:
    clave: str
    titulo: str
    grupo: str | None
    tipo: str  # "auto" | "llenado"


SECCIONES = [
    Seccion("estado_resultados", "Estado de Resultados", None, "auto"),
    Seccion("analiticos_ventas", "Analíticos de ventas", "Informe de Ingresos", "auto"),
    Seccion("cuentas_cobrar", "Cuentas por cobrar", "Informe de Ingresos", "llenado"),
    Seccion("gasto_anual_global", "Gasto Anual Global", "Informe de Egresos", "auto"),
    Seccion("gasto_anual_sucursal", "Gasto Anual por Sucursal", "Informe de Egresos", "auto"),
    Seccion("cuentas_pagar", "Cuentas por Pagar", "Informe de Egresos", "llenado"),
    Seccion("sueldos", "Sueldos y prestaciones al personal", "Otros informes", "llenado"),
]

SECCIONES_LLENADO = [s for s in SECCIONES if s.tipo == "llenado"]
