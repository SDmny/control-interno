from .base import Pantalla


class RegistroDiario(Pantalla):
    titulo = "Registro diario"
    requisitos = "RF-10 a RF-14"
    descripcion = "Captura del corte por sucursal, turno y fecha."
    necesita_sucursal = True
