"""RF-35: parámetros del sistema.

Formulario en tarjetas; Ctrl+S guarda (valida y aplica de inmediato) y Esc vuelve a lo guardado.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from control_interno import config
from control_interno.config import carpeta_datos
from control_interno.repos import parametros
from control_interno.servicios import respaldos
from control_interno.servicios.dinero import formato_mxn
from control_interno.ui.widgets.campo_importe import CampoImporte

from .base import Pantalla, etiqueta_error, seccion


def _boton(texto: str, accion) -> QPushButton:
    b = QPushButton(texto)
    b.setProperty("secundario", True)
    b.setAutoDefault(False)
    b.clicked.connect(accion)
    return b


def _spin(minimo: int, maximo: int, sufijo: str = "") -> QSpinBox:
    s = QSpinBox()
    s.setRange(minimo, maximo)
    s.setSuffix(sufijo)
    s.setMinimumWidth(110)
    return s


class PantallaConfiguracion(Pantalla):
    titulo = "Configuración"
    requisitos = "RF-35"
    descripcion = "Parámetros del sistema. Los cambios se aplican en cuanto se guardan (Ctrl+S)."

    def construir(self) -> None:
        contenido = QWidget()
        contenido.setMaximumWidth(820)
        rejilla = QVBoxLayout(contenido)
        rejilla.setContentsMargins(0, 0, 0, 0)
        rejilla.setSpacing(14)

        marco, capa = seccion("Faltantes de caja")
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.txt_umbral = CampoImporte(negativos=True)  # se acepta al escribir para avisar con el mensaje de la ERS
        self.txt_umbral.setFixedWidth(180)
        self.txt_umbral.setToolTip("Diferencia mínima, a favor o en contra, que genera una incidencia (RF-19)")
        lbl = QLabel("&Umbral de tolerancia")
        lbl.setBuddy(self.txt_umbral)
        form.addRow(lbl, self.txt_umbral)
        capa.addLayout(form)
        nota = QLabel("Un corte cuya diferencia llegue a este importe crea un faltante o sobrante por atender.")
        nota.setProperty("rol", "subtitulo")
        nota.setWordWrap(True)
        capa.addWidget(nota)
        rejilla.addWidget(marco)

        marco, capa = seccion("Respaldos")
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.txt_carpeta = QLineEdit()
        self.txt_carpeta.setMinimumWidth(380)
        self.txt_carpeta.setPlaceholderText(f"Por omisión: {carpeta_datos() / 'Respaldos'}")
        carpeta = QHBoxLayout()
        carpeta.addWidget(self.txt_carpeta, 1)
        carpeta.addWidget(_boton("E&xaminar…", self.elegir_carpeta))
        lbl = QLabel("&Carpeta")
        lbl.setBuddy(self.txt_carpeta)
        form.addRow(lbl, carpeta)
        self.cmb_frecuencia = QComboBox()
        self.cmb_frecuencia.setMinimumWidth(300)
        for clave, texto in respaldos.FRECUENCIAS.items():
            self.cmb_frecuencia.addItem(texto, clave)
        lbl = QLabel("&Frecuencia")
        lbl.setBuddy(self.cmb_frecuencia)
        form.addRow(lbl, self.cmb_frecuencia)
        self.spn_conservar = _spin(1, 365, " respaldos")
        lbl = QLabel("C&onservar los últimos")
        lbl.setBuddy(self.spn_conservar)
        form.addRow(lbl, self.spn_conservar)
        self.spn_aviso = _spin(1, 90, " días")
        lbl = QLabel("A&visar sin copia externa tras")
        lbl.setBuddy(self.spn_aviso)
        form.addRow(lbl, self.spn_aviso)
        capa.addLayout(form)
        rejilla.addWidget(marco)

        marco, capa = seccion("Reportes")
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.txt_plantilla = QLineEdit()
        self.txt_plantilla.setMinimumWidth(380)
        self.txt_plantilla.setPlaceholderText("Sin plantilla: portada sencilla")
        plantilla = QHBoxLayout()
        plantilla.addWidget(self.txt_plantilla, 1)
        plantilla.addWidget(_boton("Ele&gir…", self.elegir_plantilla))
        plantilla.addWidget(_boton("&Quitar", self.txt_plantilla.clear))
        lbl = QLabel("&Plantilla del informe")
        lbl.setBuddy(self.txt_plantilla)
        form.addRow(lbl, plantilla)
        form.addRow("Formato de moneda", QLabel(f"Pesos mexicanos: {formato_mxn(123450)}"))
        capa.addLayout(form)
        rejilla.addWidget(marco)

        marco, capa = seccion("Sesión")
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.spn_minutos = _spin(1, 240, " min")
        lbl = QLabel("Pedir la contraseña tras &inactividad de")
        lbl.setBuddy(self.spn_minutos)
        form.addRow(lbl, self.spn_minutos)
        capa.addLayout(form)
        rejilla.addWidget(marco)
        if not config.PEDIR_CONTRASENA:
            marco.hide()
        rejilla.addStretch()

        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setFrameShape(QScrollArea.NoFrame)
        desplazable.setWidget(contenido)
        self.cuerpo.addWidget(desplazable, 1)

        barra = QHBoxLayout()
        self.lbl_error = etiqueta_error()
        barra.addWidget(self.lbl_error)
        barra.addStretch()
        self.btn_descartar = _boton("&Descartar", self.recargar)
        self.btn_descartar.setToolTip("Volver a lo guardado (Esc)")
        self.btn_guardar = QPushButton("&Guardar")
        self.btn_guardar.setToolTip("Guardar y aplicar (Ctrl+S)")
        self.btn_guardar.clicked.connect(self.guardar)
        barra.addWidget(self.btn_descartar)
        barra.addWidget(self.btn_guardar)
        self.cuerpo.addLayout(barra)

        for tecla, accion in (("Ctrl+S", self.guardar), ("Esc", self.recargar)):
            atajo = QShortcut(QKeySequence(tecla), self, activated=accion)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)
        orden = [self.txt_umbral, self.txt_carpeta, self.cmb_frecuencia, self.spn_conservar,
                 self.spn_aviso, self.txt_plantilla, self.spn_minutos, self.btn_guardar]
        for a, b in zip(orden, orden[1:]):
            self.setTabOrder(a, b)
        self.recargar()

    # --- datos ----------------------------------------------------------------------
    def recargar(self) -> None:
        v = parametros.leer_todos(self.con)
        self.txt_umbral.poner(int(v["umbral_faltante_centavos"]))
        self.txt_carpeta.setText(v["carpeta_respaldos"])
        i = self.cmb_frecuencia.findData(v["frecuencia_respaldo"])
        self.cmb_frecuencia.setCurrentIndex(max(i, 0))
        self.spn_conservar.setValue(int(v["respaldos_a_conservar"]))
        self.spn_aviso.setValue(int(v["dias_aviso_respaldo_externo"]))
        self.txt_plantilla.setText(v["plantilla_informe"])
        self.spn_minutos.setValue(int(v["minutos_inactividad"]))
        self._error("")

    def valores(self) -> dict[str, str]:
        """Lo que hay en pantalla. Lanza ValueError si el umbral no es un importe válido."""
        try:
            umbral = self.txt_umbral.valor()
        except ValueError as e:
            raise ValueError(parametros.MSG_UMBRAL) from e
        return {
            "umbral_faltante_centavos": str(umbral),
            "carpeta_respaldos": self.txt_carpeta.text(),
            "frecuencia_respaldo": self.cmb_frecuencia.currentData(),
            "respaldos_a_conservar": str(self.spn_conservar.value()),
            "dias_aviso_respaldo_externo": str(self.spn_aviso.value()),
            "plantilla_informe": self.txt_plantilla.text(),
            "minutos_inactividad": str(self.spn_minutos.value()),
        }

    def guardar(self) -> bool:
        try:
            cambios = parametros.guardar(self.con, self.valores())
        except ValueError as e:
            self._error(str(e))
            return False
        self._error("")
        self.recargar()
        if cambios:
            self.aviso.emit("Configuración guardada: " + ", ".join(cambios).lower() + ".")
            self.datos_cambiados.emit()
        else:
            self.aviso.emit("No hubo cambios.")
        return True

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    def al_abrir_desde_menu(self, _opcion: str) -> None:
        self.txt_umbral.setFocus()
        self.txt_umbral.selectAll()

    def elegir_carpeta(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta de respaldos automáticos",
                                                   self.txt_carpeta.text())
        if carpeta:
            self.txt_carpeta.setText(carpeta)

    def elegir_plantilla(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Plantilla del informe", self.txt_plantilla.text(),
                                              "Documentos de Word (*.docx)")
        if ruta:
            self.txt_plantilla.setText(ruta)
