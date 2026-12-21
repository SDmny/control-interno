"""Muestra la clave de recuperación (RF-01 / RF-03) para que el contador la guarde.

La clave solo se ve una vez. Se puede copiar (Ctrl+Shift+C) o guardar en un archivo de texto
(Ctrl+Shift+S). "Continuar" se habilita al marcar "Ya guardé mi clave" (Alt+Y).
"""
from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from control_interno import NOMBRE_APP

TEXTO = ("Guarde esta clave en un lugar seguro, fuera de la computadora (impresa o en una memoria "
         "USB). Si olvida su contraseña, la necesitará para poner una nueva. No se volverá a mostrar.")


class PanelClave(QWidget):
    """La clave en grande con Copiar, Guardar en archivo y la casilla de confirmación."""

    confirmado = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.clave = ""
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(10)
        nota = QLabel(TEXTO)
        nota.setWordWrap(True)
        nota.setProperty("rol", "nota")
        capa.addWidget(nota)
        self.lbl_clave = QLabel()
        self.lbl_clave.setObjectName("claveRecuperacion")
        self.lbl_clave.setAlignment(Qt.AlignCenter)
        self.lbl_clave.setTextInteractionFlags(Qt.TextSelectableByMouse)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(16)
        fuente.setBold(True)
        self.lbl_clave.setFont(fuente)
        capa.addWidget(self.lbl_clave)
        botones = QHBoxLayout()
        self.btn_copiar = QPushButton("&Copiar")
        self.btn_copiar.setToolTip("Copiar la clave (Ctrl+Shift+C)")
        self.btn_guardar = QPushButton("&Guardar en archivo…")
        self.btn_guardar.setToolTip("Guardar la clave en un archivo de texto (Ctrl+Shift+S)")
        for b in (self.btn_copiar, self.btn_guardar):
            b.setProperty("secundario", True)
            b.setAutoDefault(False)
            botones.addWidget(b)
        botones.addStretch()
        capa.addLayout(botones)
        self.btn_copiar.clicked.connect(self.copiar)
        self.btn_guardar.clicked.connect(self.guardar_archivo)
        self.chk_guardada = QCheckBox("&Ya guardé mi clave de recuperación")
        self.chk_guardada.toggled.connect(self.confirmado)
        capa.addWidget(self.chk_guardada)
        self.lbl_aviso = QLabel()
        self.lbl_aviso.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_aviso)
        for tecla, accion in (("Ctrl+Shift+C", self.copiar), ("Ctrl+Shift+S", self.guardar_archivo)):
            QShortcut(QKeySequence(tecla), self, activated=accion).setContext(
                Qt.WidgetWithChildrenShortcut)

    def poner(self, clave: str) -> None:
        self.clave = clave
        self.lbl_clave.setText(clave)
        self.chk_guardada.setChecked(False)
        self.lbl_aviso.clear()

    def copiar(self) -> None:
        QGuiApplication.clipboard().setText(self.clave)
        self.lbl_aviso.setText("Clave copiada. Péguela en un lugar seguro.")

    def pedir_ruta(self) -> str:
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar clave de recuperación",
            f"clave-recuperacion-control-interno-{date.today():%Y%m%d}.txt", "Texto (*.txt)")
        return ruta

    def guardar_archivo(self) -> bool:
        ruta = self.pedir_ruta()
        if not ruta:
            return False
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(f"{NOMBRE_APP}: clave de recuperación\n\n{self.clave}\n\n"
                        f"Generada el {date.today():%d/%m/%Y}. Sirve para poner una contraseña nueva "
                        "si olvida la actual.\n")
        except OSError:
            self.lbl_aviso.setText("No se pudo guardar el archivo. Elija otra carpeta.")
            return False
        self.lbl_aviso.setText(f"Clave guardada en {ruta}")
        return True


class DialogoClave(QDialog):
    """Ventana con la clave nueva (al restablecer la contraseña o generar otra en el Perfil)."""

    def __init__(self, clave: str, titulo: str = "Nueva clave de recuperación", parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.setMinimumWidth(460)
        capa = QVBoxLayout(self)
        self.panel = PanelClave()
        self.panel.poner(clave)
        capa.addWidget(self.panel)
        fila = QHBoxLayout()
        fila.addStretch()
        self.btn_continuar = QPushButton("C&ontinuar")
        self.btn_continuar.setEnabled(False)
        self.btn_continuar.clicked.connect(self.accept)
        fila.addWidget(self.btn_continuar)
        capa.addLayout(fila)
        self.panel.confirmado.connect(self.btn_continuar.setEnabled)

    def reject(self) -> None:
        """Esc no cierra mientras no confirme que la guardó: la clave no se vuelve a mostrar."""
        if self.panel.chk_guardada.isChecked():
            super().reject()
