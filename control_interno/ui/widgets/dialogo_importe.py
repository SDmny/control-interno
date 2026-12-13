"""Ventana pequeña para capturar un importe (una celda de una tabla anual).

Enter acepta, Esc cancela; si el importe no es válido se marca en rojo y no se cierra.
"""
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from control_interno.ui.widgets.campo_importe import MSG_IMPORTE, CampoImporte


class DialogoImporte(QDialog):
    def __init__(self, titulo: str, pregunta: str, centavos: int = 0, parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.setMinimumWidth(340)
        capa = QVBoxLayout(self)
        capa.addWidget(QLabel(pregunta))
        self.campo = CampoImporte()
        self.campo.poner(centavos)
        self.campo.returnPressed.connect(self.accept)
        capa.addWidget(self.campo)
        self.lbl_error = QLabel()
        self.lbl_error.setProperty("rol", "error")
        self.lbl_error.hide()
        capa.addWidget(self.lbl_error)
        botones = QDialogButtonBox()
        self.btn_ok = botones.addButton("&Guardar", QDialogButtonBox.AcceptRole)
        self.btn_cancel = botones.addButton("&Cancelar", QDialogButtonBox.RejectRole)
        self.btn_ok.setAutoDefault(False)
        self.btn_cancel.setAutoDefault(False)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        capa.addWidget(botones)
        self.campo.selectAll()
        self.campo.setFocus()

    def accept(self) -> None:
        if not self.campo.es_valido():
            self.lbl_error.setText(MSG_IMPORTE)
            self.lbl_error.show()
            return
        super().accept()

    def valor(self) -> int:
        return self.campo.valor()
