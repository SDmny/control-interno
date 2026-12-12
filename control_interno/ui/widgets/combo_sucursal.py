"""Lista desplegable de sucursales activas. Se reutiliza en filtros y formularios."""
import sqlite3

from PySide6.QtWidgets import QComboBox

from control_interno.repos import sucursales


class ComboSucursal(QComboBox):
    def __init__(self, con: sqlite3.Connection, opcion_vacia: str | None = None, parent=None):
        """opcion_vacia: texto del primer renglón con valor None (ej. "Todas las sucursales")."""
        super().__init__(parent)
        self.con = con
        self.opcion_vacia = opcion_vacia
        self.recargar()

    def recargar(self) -> None:
        actual = self.id_sucursal()
        self.blockSignals(True)
        self.clear()
        if self.opcion_vacia is not None:
            self.addItem(self.opcion_vacia, None)
        for s in sucursales.listar(self.con):
            self.addItem(s["nombre"], s["id_sucursal"])
        self.blockSignals(False)
        self.elegir(actual, avisar=False)

    def id_sucursal(self) -> int | None:
        return self.currentData() if self.count() else None

    def elegir(self, id_sucursal: int | None, avisar: bool = True) -> None:
        i = self.findData(id_sucursal)
        if i < 0:
            i = 0
        if not avisar:
            self.blockSignals(True)
        self.setCurrentIndex(i)
        if not avisar:
            self.blockSignals(False)
