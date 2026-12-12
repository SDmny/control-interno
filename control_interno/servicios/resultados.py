"""Estado de resultados (RF-28) según la entrevista."""


def utilidad_neta(ventas: int, costo_mercancia: int, gastos_operacion: int) -> int:
    """Utilidad = ventas - costo de mercancía - gastos de operación (centavos)."""
    return ventas - costo_mercancia - gastos_operacion


def porcentaje(parte: int, total: int) -> float | None:
    """Porcentaje de utilidad sobre ventas; None si no hubo ventas (el Excel daba #DIV/0!)."""
    if total == 0:
        return None
    return round(parte * 100 / total, 2)
