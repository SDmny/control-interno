from .base import Pantalla


class Migracion(Pantalla):
    titulo = "Migración e importación"
    requisitos = "RF-32 y RF-33"
    descripcion = "Traer los libros de Excel actuales y exportar."
    necesita_sucursal = False
