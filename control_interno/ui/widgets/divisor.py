"""Divisor ajustable entre paneles (barra lateral, lista y formulario).

El contador arrastra la línea entre paneles para cambiar su ancho; el tamaño se guarda
en configuracion_sistema y se recupera la próxima vez que se abre el programa.
"""
import sqlite3

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtWidgets import QSplitter

from control_interno.repos import configuracion


class Divisor(QSplitter):
    def __init__(self, con: sqlite3.Connection | None, clave: str, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.con = con
        self.clave = f"ui_divisor_{clave}"
        self.setChildrenCollapsible(False)
        self.setHandleWidth(8)
        self.splitterMoved.connect(lambda *_: self.guardar())

    def recuperar(self) -> None:
        """Llamar después de agregar los paneles."""
        if self.con is None:
            return
        guardado = configuracion.leer(self.con, self.clave)
        if guardado:
            self.restoreState(QByteArray.fromBase64(guardado.encode()))

    def guardar(self) -> None:
        if self.con is not None:
            configuracion.escribir(self.con, self.clave,
                                   bytes(self.saveState().toBase64()).decode())
