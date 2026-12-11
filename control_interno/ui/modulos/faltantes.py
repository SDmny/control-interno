from .base import Pantalla


class Faltantes(Pantalla):
    titulo = "Faltantes de caja"
    requisitos = "RF-24 a RF-27"
    descripcion = "Seguimiento de diferencias de caja."
    necesita_sucursal = False
