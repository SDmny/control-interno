from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


def seccion(titulo: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Tarjeta blanca con borde suave para agrupar contenido. Regresa (marco, capa)."""
    marco = QFrame()
    marco.setProperty("rol", "seccion")
    capa = QVBoxLayout(marco)
    capa.setContentsMargins(18, 14, 18, 16)
    capa.setSpacing(10)
    if titulo:
        etiqueta = QLabel(titulo)
        etiqueta.setProperty("rol", "titulo_seccion")
        capa.addWidget(etiqueta)
    return marco, capa


class Pantalla(QWidget):
    """Base de cada módulo. Mientras no esté hecho, muestra qué requisitos cubre."""

    titulo = "Módulo"
    requisitos = ""
    descripcion = ""
    necesita_sucursal = False

    def __init__(self, parent=None):
        super().__init__(parent)
        self.contexto: int | None = None  # None = Empresa, int = id_sucursal
        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 22, 28, 22)
        capa.setSpacing(14)

        encabezado = QLabel(self.titulo)
        encabezado.setProperty("rol", "titulo")
        capa.addWidget(encabezado)
        sub = QLabel(self.descripcion)
        sub.setProperty("rol", "subtitulo")
        capa.addWidget(sub)

        marco, capa_seccion = seccion("Estado del módulo")
        self.nota = QLabel()
        self.nota.setProperty("rol", "nota")
        self.nota.setWordWrap(True)
        capa_seccion.addWidget(self.nota)
        capa.addWidget(marco)
        capa.addStretch()
        self._pintar_nota()

    def cambiar_contexto(self, id_sucursal: int | None) -> None:
        """La ventana principal llama esto cuando cambia la barra lateral (RF-08)."""
        self.contexto = id_sucursal
        self._pintar_nota()

    def _pintar_nota(self) -> None:
        if self.necesita_sucursal and self.contexto is None:
            texto = "Seleccione una sucursal en el panel lateral para continuar."
        else:
            texto = f"Pendiente de construir ({self.requisitos})."
        self.nota.setText(texto)
