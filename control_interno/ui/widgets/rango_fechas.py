"""Filtro de rango de fechas (Desde / Hasta) con botones de mes anterior y siguiente.

Lo usan Corte del mes y Faltantes de caja. Avisa con `cambio` cada vez que el contador
mueve una fecha; `poner()` cambia las dos sin avisar.
"""
from datetime import date

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import QDateEdit, QHBoxLayout, QLabel, QPushButton, QWidget

from control_interno.servicios.periodos import mover_mes, rango_mes


def _campo_fecha() -> QDateEdit:
    campo = QDateEdit()
    campo.setCalendarPopup(True)
    campo.setDisplayFormat("dd/MM/yyyy")
    campo.setMinimumWidth(125)
    return campo


class RangoFechas(QWidget):
    cambio = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(6)
        self.btn_anterior = QPushButton("‹")
        self.btn_anterior.setToolTip("Mes anterior completo (Alt+←)")
        self.btn_siguiente = QPushButton("›")
        self.btn_siguiente.setToolTip("Mes siguiente completo (Alt+→)")
        for b in (self.btn_anterior, self.btn_siguiente):
            b.setProperty("secundario", True)
            b.setFixedWidth(36)
            b.setStyleSheet("padding: 7px 0;")  # el ancho normal del botón no deja ver la flecha
            b.setAutoDefault(False)
        self.btn_anterior.clicked.connect(lambda: self.mover_mes(-1))
        self.btn_siguiente.clicked.connect(lambda: self.mover_mes(1))
        self.desde = _campo_fecha()
        self.hasta = _campo_fecha()
        self.desde.setToolTip("Fecha inicial (Ctrl+F)")
        lbl_desde = QLabel("&Desde")
        lbl_desde.setBuddy(self.desde)
        lbl_hasta = QLabel("&Hasta")
        lbl_hasta.setBuddy(self.hasta)
        capa.addWidget(lbl_desde)
        capa.addWidget(self.desde)
        capa.addWidget(lbl_hasta)
        capa.addWidget(self.hasta)
        capa.addWidget(self.btn_anterior)
        capa.addWidget(self.btn_siguiente)
        self.desde.dateChanged.connect(lambda _: self.cambio.emit())
        self.hasta.dateChanged.connect(lambda _: self.cambio.emit())

    def valores(self) -> tuple[date, date]:
        return self.desde.date().toPython(), self.hasta.date().toPython()

    def poner(self, desde: date, hasta: date) -> None:
        for campo, valor in ((self.desde, desde), (self.hasta, hasta)):
            campo.blockSignals(True)
            campo.setDate(QDate(valor))
            campo.blockSignals(False)

    def mes_completo(self) -> None:
        """Todo el mes de la fecha inicial."""
        self.poner(*rango_mes(self.valores()[0]))
        self.cambio.emit()

    def mover_mes(self, paso: int) -> None:
        """Mes completo anterior o siguiente al de la fecha inicial."""
        self.poner(*rango_mes(mover_mes(self.valores()[0], paso)))
        self.cambio.emit()
