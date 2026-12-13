"""Campo de importe en pesos. Guarda y regresa centavos.

Acepta "1234.5", "$1,234.50" o vacío (= 0). Al salir del campo lo deja como "1,234.50".
Si el texto no es un importe válido se marca en rojo en cuanto se escribe (validación instantánea).
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLineEdit

from control_interno.servicios.dinero import a_centavos

MSG_IMPORTE = "Ingrese un importe válido igual o mayor a cero."


class CampoImporte(QLineEdit):
    cambio = Signal()  # el valor cambió (válido o no)

    def __init__(self, negativos: bool = False, parent=None):
        super().__init__(parent)
        self.negativos = negativos
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setPlaceholderText("0.00")
        self.textChanged.connect(self._al_cambiar)
        self.editingFinished.connect(self._dar_formato)

    def valor(self) -> int:
        """Centavos. Lanza ValueError con el mensaje de la ERS si no es válido."""
        texto = self.text().strip()
        if not texto:
            return 0
        try:
            centavos = a_centavos(texto)
        except ValueError:
            raise ValueError(MSG_IMPORTE) from None
        if centavos < 0 and not self.negativos:
            raise ValueError(MSG_IMPORTE)
        return centavos

    def es_valido(self) -> bool:
        try:
            self.valor()
        except ValueError:
            return False
        return True

    def poner(self, centavos: int) -> None:
        self.setText(_texto(centavos) if centavos else "")

    def _al_cambiar(self, _texto_nuevo: str) -> None:
        invalido = not self.es_valido()
        if self.property("invalido") != invalido:
            self.setProperty("invalido", invalido)
            self.style().unpolish(self)
            self.style().polish(self)
        self.cambio.emit()

    def _dar_formato(self) -> None:
        if self.es_valido() and self.text().strip():
            self.blockSignals(True)
            self.setText(_texto(self.valor()))
            self.blockSignals(False)


def _texto(centavos: int) -> str:
    signo = "-" if centavos < 0 else ""
    pesos, cent = divmod(abs(centavos), 100)
    return f"{signo}{pesos:,}.{cent:02d}"
