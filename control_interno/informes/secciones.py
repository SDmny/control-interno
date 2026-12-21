"""Secciones del Informe Financiero, en el orden del documento del cliente, y los tipos de
reporte que se pueden generar (RF-30).

auto     = el programa la arma con los datos de los cortes y del estado de resultados.
llenado  = renglones que captura el contador (RF-31); no vienen en los Excel.
           `columnas` dice qué campos usa el formulario de esa sección y cómo se llaman.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Columnas:
    """Encabezados del formulario de llenado. None = la sección no usa ese campo."""
    concepto: str = "Concepto"
    fecha: str | None = None
    importe: str | None = "Importe"
    nota: str | None = "Nota"


@dataclass(frozen=True)
class Seccion:
    clave: str
    titulo: str
    grupo: str | None
    tipo: str  # "auto" | "llenado"
    columnas: Columnas = field(default_factory=Columnas)
    ayuda: str = ""


SECCIONES = [
    Seccion("estado_resultados", "Estado de Resultados", None, "auto"),
    Seccion("analiticos_ventas", "Analíticos de ventas", "Informe de Ingresos", "auto"),
    Seccion("cuentas_cobrar", "Cuentas por cobrar", "Informe de Ingresos", "llenado",
            Columnas("Cliente o concepto", "Vencimiento", "Importe", "Nota"),
            "Lo que le deben a la empresa al cierre del mes."),
    Seccion("gasto_anual_global", "Gasto Anual Global", "Informe de Egresos", "auto"),
    Seccion("gasto_anual_sucursal", "Gasto Anual por Sucursal", "Informe de Egresos", "auto"),
    Seccion("cuentas_pagar", "Cuentas por Pagar", "Informe de Egresos", "llenado",
            Columnas("Proveedor o concepto", "Vencimiento", "Importe", "Nota"),
            "Lo que la empresa debe al cierre del mes."),
    Seccion("sueldos", "Sueldos y prestaciones al personal", "Otros informes", "llenado",
            Columnas("Puesto, persona o prestación", None, "Importe", "Nota"),
            "Nómina y prestaciones pagadas en el mes."),
    Seccion("otros_administrativos", "Otros informes administrativos", "Otros informes", "llenado",
            Columnas("Tema", None, None, "Detalle"),
            "Observaciones y avisos que van al final del informe."),
]

POR_CLAVE = {s.clave: s for s in SECCIONES}
SECCIONES_LLENADO = [s for s in SECCIONES if s.tipo == "llenado"]


@dataclass(frozen=True)
class TipoReporte:
    clave: str      # lo que se guarda en reportes_generados.tipo
    nombre: str
    secciones: tuple[str, ...]

    @property
    def completo(self) -> bool:
        return len(self.secciones) == len(SECCIONES)

    def de_llenado(self) -> list[Seccion]:
        return [POR_CLAVE[c] for c in self.secciones if POR_CLAVE[c].tipo == "llenado"]


def _grupo(nombre: str) -> tuple[str, ...]:
    return tuple(s.clave for s in SECCIONES if s.grupo == nombre)


# Los reportes de la ERS (RF-30). El primero es el que pide el cliente cada mes.
TIPOS = [
    TipoReporte("INFORME_FINANCIERO", "Informe financiero completo", tuple(s.clave for s in SECCIONES)),
    TipoReporte("ESTADO_RESULTADOS", "Estado de Resultados", ("estado_resultados",)),
    TipoReporte("INFORME_INGRESOS", "Informe de Ingresos", _grupo("Informe de Ingresos")),
    TipoReporte("ANALITICOS_VENTAS", "Analíticos de Ventas", ("analiticos_ventas",)),
    TipoReporte("CUENTAS_COBRAR", "Cuentas por Cobrar", ("cuentas_cobrar",)),
    TipoReporte("INFORME_EGRESOS", "Informe de Egresos", _grupo("Informe de Egresos")),
    TipoReporte("GASTO_ANUAL_GLOBAL", "Gasto Anual Global", ("gasto_anual_global",)),
    TipoReporte("GASTO_ANUAL_SUCURSAL", "Gasto Anual por Sucursal", ("gasto_anual_sucursal",)),
    TipoReporte("CUENTAS_PAGAR", "Cuentas por Pagar", ("cuentas_pagar",)),
    TipoReporte("SUELDOS", "Sueldos y Prestaciones al Personal", ("sueldos",)),
    TipoReporte("OTROS_ADMINISTRATIVOS", "Otros Informes Administrativos", ("otros_administrativos",)),
]
TIPOS_POR_CLAVE = {t.clave: t for t in TIPOS}
