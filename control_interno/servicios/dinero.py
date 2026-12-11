"""Montos en centavos (enteros) para no tener errores de redondeo."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def a_centavos(texto: str | float | Decimal) -> int:
    """'1,234.5' -> 123450. Lanza ValueError si no es un importe válido."""
    limpio = str(texto).replace("$", "").replace(",", "").strip()
    try:
        valor = Decimal(limpio)
    except InvalidOperation as e:
        raise ValueError(f"Importe no válido: {texto!r}") from e
    return int((valor * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def formato_mxn(centavos: int) -> str:
    """123450 -> '$ 1,234.50' ; -500 -> '-$ 5.00'"""
    signo = "-" if centavos < 0 else ""
    pesos, cent = divmod(abs(centavos), 100)
    return f"{signo}$ {pesos:,}.{cent:02d}"
