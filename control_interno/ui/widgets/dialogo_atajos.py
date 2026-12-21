"""Ventana de F1: la lista de atajos (RF-36), con los de la pantalla abierta primero."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from control_interno import NOMBRE_APP
from control_interno.ui import atajos


class DialogoAtajos(QDialog):
    """Escribir filtra la lista; Esc cierra; flechas bajan a la tabla."""

    def __init__(self, pantalla: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Atajos de teclado · {NOMBRE_APP}")
        self.resize(820, 560)
        capa = QVBoxLayout(self)
        nota = QLabel(
            "Presione y suelte Alt para ver la letra de cada menú, módulo y botón."
            + (f" Primero van los atajos de «{pantalla}»." if pantalla else ""))
        nota.setWordWrap(True)
        nota.setProperty("rol", "nota")
        capa.addWidget(nota)
        self.txt_buscar = QLineEdit()
        self.txt_buscar.setPlaceholderText("Buscar tecla o acción…")
        self.txt_buscar.setClearButtonEnabled(True)
        self.txt_buscar.textChanged.connect(self.filtrar)
        capa.addWidget(self.txt_buscar)

        self.lista = atajos.para_pantalla(pantalla)
        self.tabla = QTableWidget(len(self.lista), 3)
        self.tabla.setHorizontalHeaderLabels(["Tecla", "Acción", "Dónde"])
        self.tabla.verticalHeader().hide()
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setWordWrap(True)
        encabezado = self.tabla.horizontalHeader()
        encabezado.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        encabezado.setSectionResizeMode(1, QHeaderView.Stretch)
        encabezado.setSectionResizeMode(2, QHeaderView.Interactive)
        self.tabla.setColumnWidth(2, 200)
        negrita = QFont(self.font())
        negrita.setBold(True)
        for fila, a in enumerate(self.lista):
            for col, texto in enumerate(a):
                item = QTableWidgetItem(texto)
                if pantalla and a.aplica_a(pantalla):
                    item.setFont(negrita)
                self.tabla.setItem(fila, col, item)
        self.tabla.resizeRowsToContents()
        capa.addWidget(self.tabla, 1)
        self.txt_buscar.installEventFilter(self)
        self.txt_buscar.setFocus()

    def filtrar(self, texto: str) -> None:
        buscado = texto.strip().lower()
        for fila, a in enumerate(self.lista):
            visible = not buscado or any(buscado in campo.lower() for campo in a)
            self.tabla.setRowHidden(fila, not visible)

    def visibles(self) -> list[atajos.Atajo]:
        return [a for f, a in enumerate(self.lista) if not self.tabla.isRowHidden(f)]

    def eventFilter(self, obj, evento) -> bool:
        # Flecha abajo en la búsqueda baja a la tabla.
        if obj is self.txt_buscar and evento.type() == evento.Type.KeyPress \
                and evento.key() == Qt.Key_Down:
            self.tabla.setFocus()
            return True
        return super().eventFilter(obj, evento)
