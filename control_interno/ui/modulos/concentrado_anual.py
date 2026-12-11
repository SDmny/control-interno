from .base import Pantalla


class ConcentradoAnual(Pantalla):
    titulo = "Concentrado anual"
    requisitos = "RF-20 a RF-23"
    descripcion = "Ventas totales y netas por mes."
    necesita_sucursal = False
