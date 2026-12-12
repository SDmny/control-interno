"""RF-04: datos de la empresa y logotipo.

FormularioEmpresa se separa de la pantalla para reutilizarlo en el asistente de
primer uso (RF-03).
"""
import sqlite3

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QWidget,
)

from control_interno.repos import empresa

from .base import Pantalla, etiqueta_error, seccion

LADO_MAX_LOGO = 600  # px; el logo se guarda reducido en PNG para no inflar la base


def imagen_a_png(ruta: str) -> bytes:
    """Lee una imagen, la reduce si es grande y la regresa como PNG. ValueError si no es imagen."""
    img = QImage(ruta)
    if img.isNull():
        raise ValueError("El archivo seleccionado no es una imagen válida.")
    if max(img.width(), img.height()) > LADO_MAX_LOGO:
        img = img.scaled(LADO_MAX_LOGO, LADO_MAX_LOGO, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    datos = QByteArray()
    buffer = QBuffer(datos)
    buffer.open(QIODevice.WriteOnly)
    img.save(buffer, "PNG")
    return bytes(datos)


class FormularioEmpresa(QWidget):
    guardado = Signal()

    def __init__(self, con: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.con = con
        self._logo: bytes | None = None
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(14)

        marco, capa_datos = seccion("Datos generales")
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setVerticalSpacing(8)
        self.txt_nombre = QLineEdit()
        self.txt_nombre.setPlaceholderText("Nombre o razón social")
        form.addRow("Nombre *", self.txt_nombre)
        self.txt_rfc = QLineEdit()
        self.txt_rfc.setPlaceholderText("12 o 13 caracteres")
        self.txt_rfc.setMaxLength(13)
        form.addRow("RFC", self.txt_rfc)
        self.txt_domicilio = QPlainTextEdit()
        self.txt_domicilio.setFixedHeight(70)
        form.addRow("Domicilio fiscal", self.txt_domicilio)
        capa_datos.addLayout(form)
        self.lbl_error = etiqueta_error()
        capa_datos.addWidget(self.lbl_error)
        fila = QHBoxLayout()
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.clicked.connect(self.guardar)
        fila.addWidget(self.btn_guardar)
        fila.addStretch()
        capa_datos.addLayout(fila)
        capa_datos.addStretch()
        capa.addWidget(marco, 3)

        marco_logo, capa_logo = seccion("Logotipo")
        self.lbl_logo = QLabel()
        self.lbl_logo.setProperty("rol", "logo")
        self.lbl_logo.setAlignment(Qt.AlignCenter)
        self.lbl_logo.setFixedSize(220, 140)
        capa_logo.addWidget(self.lbl_logo, 0, Qt.AlignHCenter)
        nota = QLabel("Sale en la portada de los reportes.")
        nota.setProperty("rol", "subtitulo")
        capa_logo.addWidget(nota)
        botones = QHBoxLayout()
        self.btn_logo = QPushButton("Elegir imagen…")
        self.btn_logo.setProperty("secundario", True)
        self.btn_logo.clicked.connect(self._elegir_logo)
        botones.addWidget(self.btn_logo)
        self.btn_quitar = QPushButton("Quitar")
        self.btn_quitar.setProperty("secundario", True)
        self.btn_quitar.clicked.connect(lambda: self.poner_logo(None))
        botones.addWidget(self.btn_quitar)
        capa_logo.addLayout(botones)
        capa_logo.addStretch()
        capa.addWidget(marco_logo, 2)
        self.cargar()

    def cargar(self) -> None:
        e = empresa.obtener(self.con)
        self.txt_nombre.setText(e["nombre"] if e else "")
        self.txt_rfc.setText((e["rfc"] or "") if e else "")
        self.txt_domicilio.setPlainText((e["domicilio"] or "") if e else "")
        self.poner_logo(e["logotipo"] if e else None)
        self._error("")

    def poner_logo(self, datos: bytes | None) -> None:
        self._logo = datos
        if datos:
            pix = QPixmap()
            pix.loadFromData(datos)
            self.lbl_logo.setPixmap(pix.scaled(self.lbl_logo.size(), Qt.KeepAspectRatio,
                                               Qt.SmoothTransformation))
        else:
            self.lbl_logo.setPixmap(QPixmap())
            self.lbl_logo.setText("Sin logotipo")
        self.btn_quitar.setEnabled(bool(datos))

    def _elegir_logo(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Elegir logotipo", "",
                                              "Imágenes (*.png *.jpg *.jpeg *.bmp)")
        if not ruta:
            return
        try:
            self.poner_logo(imagen_a_png(ruta))
        except ValueError as e:
            self._error(str(e))

    def guardar(self) -> bool:
        try:
            empresa.guardar(self.con, self.txt_nombre.text(), self.txt_rfc.text(),
                            self.txt_domicilio.toPlainText())
            empresa.guardar_logotipo(self.con, self._logo)
        except ValueError as e:
            self._error(str(e))
            return False
        except Exception:  # noqa: BLE001 - mensaje de la ERS para fallas de escritura
            self._error("Error interno al guardar los cambios de la empresa.")
            return False
        self.cargar()
        self.guardado.emit()
        return True

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))


class PantallaEmpresa(Pantalla):
    titulo = "Datos de la empresa"
    requisitos = "RF-04"
    descripcion = "Nombre, RFC, domicilio y logotipo que aparecen en los reportes."

    def construir(self) -> None:
        self.formulario = FormularioEmpresa(self.con)
        self.formulario.guardado.connect(self._guardado)
        self.cuerpo.addWidget(self.formulario)
        self.cuerpo.addStretch()

    def _guardado(self) -> None:
        self.aviso.emit("Datos de la empresa guardados.")
        self.datos_cambiados.emit()

    def recargar(self) -> None:
        self.formulario.cargar()
