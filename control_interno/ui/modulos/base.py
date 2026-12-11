from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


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
        capa.setContentsMargins(24, 20, 24, 20)

        encabezado = QLabel(self.titulo)
        encabezado.setProperty("rol", "titulo")
        capa.addWidget(encabezado)

        self.nota = QLabel()
        self.nota.setProperty("rol", "nota")
        self.nota.setWordWrap(True)
        capa.addWidget(self.nota)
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
            texto = f"Pendiente. {self.descripcion} ({self.requisitos})"
        self.nota.setText(texto)
