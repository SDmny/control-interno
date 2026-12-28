"""RF-02: perfil del contador.

Dos tarjetas: datos (nombre, correo, teléfono) y cambio de contraseña. Ctrl+S guarda la tarjeta
donde está el cursor; Esc vuelve a lo guardado. "Nueva clave de recuperación" (Ctrl+Shift+K) pide
la contraseña actual y muestra otra clave (la anterior deja de servir).
Con config.PEDIR_CONTRASENA apagado solo se muestra la tarjeta de datos.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from control_interno import config
from control_interno.servicios import acceso, contrasenas
from control_interno.ui.widgets.clave_recuperacion import DialogoClave
from control_interno.ui.widgets.dialogo_contrasena import DialogoContrasena

from .base import Pantalla, etiqueta_error, seccion

MSG_GUARDADO = "Perfil actualizado correctamente."
MSG_CONTRASENA_CAMBIADA = "Contraseña actualizada correctamente."


def _formulario() -> QFormLayout:
    form = QFormLayout()
    form.setRowWrapPolicy(QFormLayout.WrapAllRows)
    form.setVerticalSpacing(8)
    return form


def _encadenar(campos: list[QLineEdit], al_final) -> None:
    """Enter pasa al siguiente campo; en el último, guarda."""
    for actual, sig in zip(campos, campos[1:]):
        actual.returnPressed.connect(sig.setFocus)
    campos[-1].returnPressed.connect(al_final)


class PantallaPerfil(Pantalla):
    titulo = "Perfil del contador"
    requisitos = "RF-02"
    descripcion = ("Su nombre aparece como responsable en los reportes."
                   + (" Aquí también cambia su contraseña." if config.PEDIR_CONTRASENA else ""))

    def construir(self) -> None:
        fila = QHBoxLayout()
        fila.setSpacing(14)

        marco, capa = seccion("Sus datos")
        form = _formulario()
        self.txt_nombre = QLineEdit()
        self.txt_correo = QLineEdit()
        self.txt_telefono = QLineEdit()
        form.addRow("&Nombre *", self.txt_nombre)
        form.addRow("&Correo", self.txt_correo)
        form.addRow("&Teléfono", self.txt_telefono)
        capa.addLayout(form)
        self.lbl_ultimo = QLabel()
        self.lbl_ultimo.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_ultimo)
        self.lbl_error_datos = etiqueta_error()
        capa.addWidget(self.lbl_error_datos)
        self.btn_guardar = QPushButton("&Guardar datos")
        self.btn_guardar.setToolTip("Ctrl+S")
        self.btn_guardar.clicked.connect(self.guardar_datos)
        capa.addWidget(self.btn_guardar, 0, Qt.AlignLeft)
        capa.addStretch()
        self.tarjeta_datos = marco
        fila.addWidget(marco, 1)

        marco, capa = seccion("Cambiar contraseña")
        form = _formulario()
        self.txt_actual = QLineEdit()
        self.txt_nueva = QLineEdit()
        self.txt_confirmar = QLineEdit()
        for campo in (self.txt_actual, self.txt_nueva, self.txt_confirmar):
            campo.setEchoMode(QLineEdit.Password)
        self.txt_nueva.setPlaceholderText("Mínimo 8 caracteres, con letras y números")
        form.addRow("Contraseña &actual", self.txt_actual)
        form.addRow("Contraseña n&ueva", self.txt_nueva)
        form.addRow("Con&firmar contraseña nueva", self.txt_confirmar)
        capa.addLayout(form)
        self.lbl_error_contrasena = etiqueta_error()
        capa.addWidget(self.lbl_error_contrasena)
        botones = QHBoxLayout()
        self.btn_cambiar = QPushButton("Cam&biar contraseña")
        self.btn_cambiar.setToolTip("Ctrl+S con el cursor en esta tarjeta")
        self.btn_cambiar.clicked.connect(self.cambiar_contrasena)
        self.btn_clave = QPushButton("Nueva clave de &recuperación…")
        self.btn_clave.setProperty("secundario", True)
        self.btn_clave.setToolTip("Genera otra clave; la anterior deja de servir (Ctrl+Shift+K)")
        self.btn_clave.clicked.connect(self.generar_clave)
        for b in (self.btn_cambiar, self.btn_clave):
            b.setAutoDefault(False)
            botones.addWidget(b)
        botones.addStretch()
        capa.addLayout(botones)
        capa.addStretch()
        self.tarjeta_contrasena = marco
        fila.addWidget(marco, 1)
        if not config.PEDIR_CONTRASENA:
            marco.hide()
            self.lbl_ultimo.hide()

        contenedor = QWidget()
        contenedor.setMaximumWidth(980)
        contenedor.setLayout(fila)
        self.cuerpo.addWidget(contenedor)
        self.cuerpo.addStretch()

        _encadenar([self.txt_nombre, self.txt_correo, self.txt_telefono], self.guardar_datos)
        _encadenar([self.txt_actual, self.txt_nueva, self.txt_confirmar], self.cambiar_contrasena)
        for tecla, accion in (("Ctrl+S", self.guardar), ("Escape", self.recargar),
                              ("Ctrl+Shift+K", self.generar_clave)):
            QShortcut(QKeySequence(tecla), self, activated=accion).setContext(
                Qt.WidgetWithChildrenShortcut)
        self.recargar()

    # --- datos -------------------------------------------------------------------------------
    def recargar(self) -> None:
        fila = acceso.contador(self.con)
        self.txt_nombre.setText(fila["nombre"] if fila else "")
        self.txt_correo.setText((fila["correo"] or "") if fila else "")
        self.txt_telefono.setText((fila["telefono"] or "") if fila else "")
        ultimo = fila["ultimo_acceso"] if fila else None
        self.lbl_ultimo.setText(f"Último acceso: {ultimo.replace('T', ' ')[:16]}" if ultimo else "")
        for campo in (self.txt_actual, self.txt_nueva, self.txt_confirmar):
            campo.clear()
        self._error(self.lbl_error_datos, "")
        self._error(self.lbl_error_contrasena, "")
        hay = contrasenas.hay_contrasena(self.con)
        self.btn_clave.setEnabled(hay and config.PEDIR_CONTRASENA)

    def al_abrir_desde_menu(self, _opcion: str) -> None:
        self.txt_nombre.setFocus()

    def guardar(self) -> None:
        """Ctrl+S: guarda la tarjeta donde está el cursor."""
        foco = self.focusWidget()
        if foco is not None and self.tarjeta_contrasena.isAncestorOf(foco):
            self.cambiar_contrasena()
        else:
            self.guardar_datos()

    def guardar_datos(self) -> bool:
        try:
            acceso.actualizar_perfil(self.con, self.txt_nombre.text(), self.txt_correo.text(),
                                     self.txt_telefono.text())
        except ValueError as e:
            self._error(self.lbl_error_datos, str(e))
            self.txt_nombre.setFocus()
            return False
        self._error(self.lbl_error_datos, "")
        self.aviso.emit(MSG_GUARDADO)
        self.datos_cambiados.emit()
        return True

    def cambiar_contrasena(self) -> bool:
        try:
            acceso.cambiar_contrasena(self.con, self.txt_actual.text(), self.txt_nueva.text(),
                                      self.txt_confirmar.text())
        except ValueError as e:
            self._error(self.lbl_error_contrasena, str(e))
            campo = self.txt_actual if str(e) == acceso.MSG_ACTUAL else self.txt_nueva
            campo.selectAll()
            campo.setFocus()
            return False
        for campo in (self.txt_actual, self.txt_nueva, self.txt_confirmar):
            campo.clear()
        self._error(self.lbl_error_contrasena, "")
        self.aviso.emit(MSG_CONTRASENA_CAMBIADA)
        return True

    def pedir_actual(self) -> str | None:
        dialogo = DialogoContrasena(
            "Nueva clave de recuperación",
            "Escriba su contraseña actual. La clave de recuperación anterior dejará de servir.",
            lambda t: "" if contrasenas.verificar_contador(self.con, t) else acceso.MSG_ACTUAL,
            aceptar="&Generar", parent=self)
        return dialogo.texto() if dialogo.exec() else None

    def mostrar_clave(self, clave: str) -> None:
        DialogoClave(clave, parent=self).exec()

    def generar_clave(self) -> str | None:
        if not self.btn_clave.isEnabled():
            return None
        actual = self.pedir_actual()
        if actual is None:
            return None
        clave = acceso.nueva_clave_recuperacion(self.con, actual)
        self.mostrar_clave(clave)
        self.aviso.emit("Nueva clave de recuperación generada.")
        return clave

    def _error(self, etiqueta: QLabel, texto: str) -> None:
        etiqueta.setText(texto)
        etiqueta.setVisible(bool(texto))
