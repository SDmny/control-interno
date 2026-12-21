"""Ventana pequeña para escribir una contraseña (o una palabra de confirmación).

Enter acepta y Esc cancela. Si `validar` regresa un mensaje, se muestra en rojo y la ventana
sigue abierta para intentar de nuevo.
"""
from collections.abc import Callable

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QLineEdit, QVBoxLayout


class DialogoContrasena(QDialog):
    def __init__(self, titulo: str, pregunta: str, validar: Callable[[str], str] | None = None,
                 ocultar: bool = True, aceptar: str = "&Aceptar", parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.setMinimumWidth(380)
        self._validar = validar
        capa = QVBoxLayout(self)
        lbl = QLabel(pregunta)
        lbl.setWordWrap(True)
        capa.addWidget(lbl)
        self.campo = QLineEdit()
        if ocultar:
            self.campo.setEchoMode(QLineEdit.Password)
        self.campo.returnPressed.connect(self.accept)
        capa.addWidget(self.campo)
        self.lbl_error = QLabel()
        self.lbl_error.setProperty("rol", "error")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        capa.addWidget(self.lbl_error)
        botones = QDialogButtonBox()
        self.btn_ok = botones.addButton(aceptar, QDialogButtonBox.AcceptRole)
        self.btn_cancel = botones.addButton("&Cancelar", QDialogButtonBox.RejectRole)
        for b in (self.btn_ok, self.btn_cancel):
            b.setAutoDefault(False)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        capa.addWidget(botones)
        self.campo.setFocus()

    def accept(self) -> None:
        mensaje = self._validar(self.texto()) if self._validar else ""
        if mensaje:
            self.lbl_error.setText(mensaje)
            self.lbl_error.show()
            self.campo.selectAll()
            self.campo.setFocus()
            return
        super().accept()

    def texto(self) -> str:
        return self.campo.text()
