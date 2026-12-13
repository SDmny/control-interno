"""Periodos para faltantes: quincenas por omisión, pero con días elegibles."""
import calendar
from datetime import date


def quincenas(anio: int, mes: int, corte: int = 15) -> list[tuple[date, date]]:
    """[(1, corte), (corte+1, fin de mes)]. El día de corte se puede cambiar."""
    ultimo = calendar.monthrange(anio, mes)[1]
    if not 1 <= corte < ultimo:
        raise ValueError("Día de corte de quincena no válido.")
    return [
        (date(anio, mes, 1), date(anio, mes, corte)),
        (date(anio, mes, corte + 1), date(anio, mes, ultimo)),
    ]


def rango_mes(dia: date) -> tuple[date, date]:
    """Primer y último día del mes de `dia`."""
    return dia.replace(day=1), dia.replace(day=calendar.monthrange(dia.year, dia.month)[1])


def mover_mes(dia: date, paso: int) -> date:
    """Primer día del mes que está `paso` meses antes (negativo) o después de `dia`."""
    total = dia.year * 12 + dia.month - 1 + paso
    return date(total // 12, total % 12 + 1, 1)
