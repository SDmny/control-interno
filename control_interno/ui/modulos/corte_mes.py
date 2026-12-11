from .base import Pantalla


class CorteMes(Pantalla):
    titulo = "Corte del mes"
    requisitos = "RF-15 a RF-19"
    descripcion = "Tabla del mes con totales fijos."
    necesita_sucursal = False
