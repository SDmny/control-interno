"""ERS 3.3.2: tras N minutos sin uso (Configuración, 15 por omisión) se pide otra vez la contraseña.

Vigila el teclado y el ratón de toda la aplicación. Cada `revisar_cada` ms compara el tiempo
desde la última tecla o clic con los minutos configurados y avisa con `inactivo`.
"""
import sqlite3
import time
from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from control_interno.repos import parametros

_EVENTOS = {QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.Wheel,
            QEvent.TouchBegin}


def minutos_configurados(con: sqlite3.Connection) -> int:
    try:
        return int(parametros.leer_todos(con)["minutos_inactividad"])
    except (KeyError, ValueError):
        return 15


class VigilanteInactividad(QObject):
    inactivo = Signal()

    def __init__(self, con: sqlite3.Connection, reloj: Callable[[], float] = time.monotonic,
                 revisar_cada: int = 15_000, parent=None):
        super().__init__(parent)
        self.con = con
        self.reloj = reloj
        self.pausado = False
        self.ultimo_uso = reloj()
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(revisar_cada)
        self.temporizador.timeout.connect(self.revisar)

    def iniciar(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self.ultimo_uso = self.reloj()
        self.temporizador.start()

    def detener(self) -> None:
        self.temporizador.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def eventFilter(self, _objeto, evento) -> bool:
        if evento.type() in _EVENTOS:
            self.ultimo_uso = self.reloj()
        return False

    def revisar(self) -> bool:
        """True si ya pasó el tiempo (y avisa). Mientras se pide la contraseña, no cuenta."""
        if self.pausado:
            return False
        if self.reloj() - self.ultimo_uso >= minutos_configurados(self.con) * 60:
            self.inactivo.emit()
            return True
        return False

    def reiniciar(self) -> None:
        self.ultimo_uso = self.reloj()
