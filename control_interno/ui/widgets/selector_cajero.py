"""Campo para elegir al cajero del corte: escribe y muestra coincidencias.

Los de la sucursal del corte salen primero. Si el nombre no existe,
se registra al guardar el corte (repos.cajeros.obtener_o_crear).
"""
import sqlite3

from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtWidgets import QComboBox, QCompleter

from control_interno.repos import cajeros


class SelectorCajero(QComboBox):
    def __init__(self, con: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.con = con
        self.id_sucursal: int | None = None
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.lineEdit().setPlaceholderText("Escriba el nombre del cajero")

        self._modelo = QStringListModel(self)
        completador = QCompleter(self._modelo, self)
        completador.setCaseSensitivity(Qt.CaseInsensitive)
        completador.setFilterMode(Qt.MatchContains)  # coincide en cualquier parte del nombre
        completador.setCompletionMode(QCompleter.PopupCompletion)
        self.setCompleter(completador)
        self.recargar()

    def usar_sucursal(self, id_sucursal: int | None) -> None:
        self.id_sucursal = id_sucursal
        self.recargar()

    def recargar(self) -> None:
        nombres = [f["nombre"] for f in cajeros.buscar(self.con, "", self.id_sucursal, limite=500)]
        texto = self.currentText()
        self.clear()
        self.addItems(nombres)
        self._modelo.setStringList(nombres)
        self.setEditText(texto)

    def nombre(self) -> str:
        return " ".join(self.currentText().split())

    def id_cajero(self) -> int:
        """Id del cajero escrito; lo registra si es nuevo. Lanza ValueError si está vacío."""
        if not self.nombre():
            raise ValueError("Debe seleccionar al cajero responsable del turno.")
        return cajeros.obtener_o_crear(self.con, self.nombre(), self.id_sucursal)
