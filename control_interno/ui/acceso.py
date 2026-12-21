"""RF-01: pantalla de acceso con contraseña y restablecimiento con la clave de recuperación.

Se usa al abrir el programa y, en modo "bloqueo", cuando pasa el tiempo sin uso (ERS 3.3.2).
Teclado: Enter entra; Alt+O abre "¿Olvidó su contraseña?"; Esc regresa del restablecimiento al
acceso. Al abrir el programa, Esc o "Salir" cierran sin entrar; en modo bloqueo Esc no hace nada.
"""
import sqlite3

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from control_interno import NOMBRE_APP
from control_interno.repos import empresa
from control_interno.servicios import acceso

from .widgets.clave_recuperacion import DialogoClave


def _campo_contrasena(texto_ayuda: str = "") -> QLineEdit:
    campo = QLineEdit()
    campo.setEchoMode(QLineEdit.Password)
    campo.setPlaceholderText(texto_ayuda)
    return campo


class DialogoAcceso(QDialog):
    def __init__(self, con: sqlite3.Connection, bloqueo: bool = False, parent=None):
        super().__init__(parent)
        self.con = con
        self.bloqueo = bloqueo
        self.setObjectName("dialogoAcceso")
        self.setWindowTitle(NOMBRE_APP)
        self.setModal(True)
        self.setMinimumSize(720, 420)
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)

        # Franja con los colores de la marca.
        marca = QWidget()
        marca.setObjectName("marcaAcceso")
        marca.setAttribute(Qt.WA_StyledBackground, True)
        marca.setFixedWidth(280)
        capa_marca = QVBoxLayout(marca)
        capa_marca.setContentsMargins(28, 36, 28, 28)
        nombre = QLabel(NOMBRE_APP)
        nombre.setObjectName("marcaNombre")
        capa_marca.addWidget(nombre)
        datos = empresa.obtener(con)
        self.lbl_empresa = QLabel(datos["nombre"] if datos else "")
        self.lbl_empresa.setObjectName("marcaEmpresa")
        self.lbl_empresa.setWordWrap(True)
        capa_marca.addWidget(self.lbl_empresa)
        capa_marca.addStretch()
        lema = QLabel("Contabilidad interna de la empresa y sus sucursales.")
        lema.setObjectName("marcaLema")
        lema.setWordWrap(True)
        capa_marca.addWidget(lema)
        capa.addWidget(marca)

        self.paginas = QStackedWidget()
        self.paginas.addWidget(self._pagina_acceso())
        self.paginas.addWidget(self._pagina_restablecer())
        capa.addWidget(self.paginas, 1)

        self._reloj = QTimer(self)
        self._reloj.setInterval(1000)
        self._reloj.timeout.connect(self._actualizar_bloqueo)
        self._actualizar_bloqueo()

    # --- páginas -------------------------------------------------------------------------
    def _pagina_acceso(self) -> QWidget:
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(40, 48, 40, 32)
        capa.setSpacing(12)
        titulo = QLabel("Programa bloqueado" if self.bloqueo else "Bienvenido")
        titulo.setProperty("rol", "titulo")
        capa.addWidget(titulo)
        nombre = acceso.nombre_contador(self.con)
        sub = QLabel(("Pasó el tiempo sin uso. " if self.bloqueo else "")
                     + (f"{nombre}, escriba su contraseña para continuar." if nombre
                        else "Escriba su contraseña para continuar."))
        sub.setProperty("rol", "subtitulo")
        sub.setWordWrap(True)
        capa.addWidget(sub)
        capa.addSpacing(8)
        lbl = QLabel("&Contraseña")
        self.txt_contrasena = _campo_contrasena()
        lbl.setBuddy(self.txt_contrasena)
        self.txt_contrasena.returnPressed.connect(self.entrar)
        capa.addWidget(lbl)
        capa.addWidget(self.txt_contrasena)
        self.lbl_error = QLabel()
        self.lbl_error.setProperty("rol", "error")
        self.lbl_error.setWordWrap(True)
        capa.addWidget(self.lbl_error)
        self.btn_olvido = QPushButton("¿&Olvidó su contraseña?")
        self.btn_olvido.setObjectName("enlace")
        self.btn_olvido.setCursor(Qt.PointingHandCursor)
        self.btn_olvido.setAutoDefault(False)
        self.btn_olvido.clicked.connect(self.mostrar_restablecer)
        capa.addWidget(self.btn_olvido, 0, Qt.AlignLeft)
        capa.addStretch()
        botones = QHBoxLayout()
        botones.addStretch()
        self.btn_salir = QPushButton("&Salir del programa" if self.bloqueo else "&Salir")
        self.btn_salir.setProperty("secundario", True)
        self.btn_salir.setAutoDefault(False)
        self.btn_salir.clicked.connect(self.salir)
        self.btn_entrar = QPushButton("&Desbloquear" if self.bloqueo else "&Entrar")
        self.btn_entrar.setToolTip("Enter")
        self.btn_entrar.setAutoDefault(False)
        self.btn_entrar.clicked.connect(self.entrar)
        botones.addWidget(self.btn_salir)
        botones.addWidget(self.btn_entrar)
        capa.addLayout(botones)
        return pagina

    def _pagina_restablecer(self) -> QWidget:
        pagina = QWidget()
        capa = QVBoxLayout(pagina)
        capa.setContentsMargins(40, 40, 40, 32)
        capa.setSpacing(10)
        titulo = QLabel("Restablecer contraseña")
        titulo.setProperty("rol", "titulo")
        capa.addWidget(titulo)
        sub = QLabel("Escriba la clave de recuperación que guardó al configurar el programa y su "
                     "contraseña nueva (mínimo 8 caracteres, con letras y números).")
        sub.setProperty("rol", "subtitulo")
        sub.setWordWrap(True)
        capa.addWidget(sub)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.txt_clave = QLineEdit()
        self.txt_clave.setPlaceholderText("XXXXX-XXXXX-XXXXX-XXXXX")
        self.txt_nueva = _campo_contrasena()
        self.txt_confirmar = _campo_contrasena()
        form.addRow("C&lave de recuperación", self.txt_clave)
        form.addRow("Contraseña &nueva", self.txt_nueva)
        form.addRow("Con&firmar contraseña", self.txt_confirmar)
        capa.addLayout(form)
        # Enter pasa al siguiente campo; en el último, restablece.
        self.txt_clave.returnPressed.connect(self.txt_nueva.setFocus)
        self.txt_nueva.returnPressed.connect(self.txt_confirmar.setFocus)
        self.txt_confirmar.returnPressed.connect(self.restablecer)
        self.lbl_error_rest = QLabel()
        self.lbl_error_rest.setProperty("rol", "error")
        self.lbl_error_rest.setWordWrap(True)
        capa.addWidget(self.lbl_error_rest)
        capa.addStretch()
        botones = QHBoxLayout()
        botones.addStretch()
        self.btn_regresar = QPushButton("&Regresar")
        self.btn_regresar.setToolTip("Esc")
        self.btn_regresar.setProperty("secundario", True)
        self.btn_regresar.setAutoDefault(False)
        self.btn_regresar.clicked.connect(self.mostrar_acceso)
        self.btn_restablecer = QPushButton("Res&tablecer")
        self.btn_restablecer.setAutoDefault(False)
        self.btn_restablecer.clicked.connect(self.restablecer)
        botones.addWidget(self.btn_regresar)
        botones.addWidget(self.btn_restablecer)
        capa.addLayout(botones)
        return pagina

    # --- navegación ------------------------------------------------------------------------
    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self.txt_contrasena.setFocus()

    def done(self, resultado: int) -> None:
        self._reloj.stop()
        super().done(resultado)

    def mostrar_restablecer(self) -> None:
        for campo in (self.txt_clave, self.txt_nueva, self.txt_confirmar):
            campo.clear()
        self.lbl_error_rest.clear()
        self.paginas.setCurrentIndex(1)
        self.txt_clave.setFocus()

    def mostrar_acceso(self) -> None:
        self.paginas.setCurrentIndex(0)
        self._actualizar_bloqueo()
        self.txt_contrasena.setFocus()

    def reject(self) -> None:
        """Esc: en el restablecimiento regresa; al abrir sale; en modo bloqueo no hace nada."""
        if self.paginas.currentIndex() == 1:
            self.mostrar_acceso()
        elif not self.bloqueo:
            super().reject()

    def salir(self) -> None:
        super().reject()

    # --- acciones ---------------------------------------------------------------------------
    def entrar(self) -> bool:
        intento = acceso.iniciar_sesion(self.con, self.txt_contrasena.text())
        if intento.correcto:
            self.lbl_error.clear()
            self.accept()
            return True
        self.lbl_error.setText(intento.mensaje)
        self.txt_contrasena.selectAll()
        self.txt_contrasena.setFocus()
        self._actualizar_bloqueo()
        return False

    def restablecer(self) -> str | None:
        try:
            otra = acceso.restablecer(self.con, self.txt_clave.text(), self.txt_nueva.text(),
                                      self.txt_confirmar.text())
        except ValueError as e:
            self.lbl_error_rest.setText(str(e))
            return None
        self.mostrar_clave_nueva(otra)
        self.accept()
        return otra

    def mostrar_clave_nueva(self, clave: str) -> None:
        """La clave usada ya no sirve: se muestra la nueva para que la guarde."""
        DialogoClave(clave, "Contraseña restablecida: guarde su nueva clave", self).exec()

    def _actualizar_bloqueo(self) -> None:
        segundos = acceso.segundos_bloqueo(self.con)
        bloqueado = segundos > 0
        for w in (self.txt_contrasena, self.btn_entrar, self.btn_restablecer):
            w.setEnabled(not bloqueado)
        if bloqueado:
            self.lbl_error.setText(acceso.MSG_BLOQUEO.format(segundos=segundos))
            if not self._reloj.isActive():
                self._reloj.start()
        else:
            if self._reloj.isActive():
                self._reloj.stop()
                self.lbl_error.clear()
                self.txt_contrasena.setFocus()
