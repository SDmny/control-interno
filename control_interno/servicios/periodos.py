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
