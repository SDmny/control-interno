"""RF-03: asistente de configuración inicial.

Una ventana con los pasos a la izquierda (colores de la marca) y el paso actual a la derecha.
Teclado: Alt+S o Ctrl+Enter = siguiente, Alt+A = anterior, Enter pasa de campo en campo y Esc
pregunta si salir (al volver a abrir el programa continúa desde el último paso terminado).
"""
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from control_interno import NOMBRE_APP
from control_interno.repos import configuracion, sucursales
from control_interno.servicios import acceso, contrasenas, primer_uso, respaldos

from .modulos.base import caja_confirmacion, etiqueta_error
from .modulos.empresa import FormularioEmpresa
from .widgets.clave_recuperacion import PanelClave

MSG_GUARDE_CLAVE = "Marque «Ya guardé mi clave de recuperación» para continuar."


def _titulo(texto: str, sub: str) -> tuple[QLabel, QLabel]:
    t = QLabel(texto)
    t.setProperty("rol", "titulo")
    s = QLabel(sub)
    s.setProperty("rol", "subtitulo")
    s.setWordWrap(True)
    return t, s


def _numero(paso: int) -> int:
    """Número que ve el contador: sin contraseña, el paso 2 es el primero."""
    return paso - primer_uso.primer_paso() + 1


def _pagina(paso: int, texto: str, sub: str) -> tuple[QWidget, QVBoxLayout]:
    pagina = QWidget()
    capa = QVBoxLayout(pagina)
    capa.setContentsMargins(0, 0, 0, 0)
    capa.setSpacing(10)
    for w in _titulo(f"Paso {_numero(paso)}. {texto}", sub):
        capa.addWidget(w)
    capa.addSpacing(6)
    return pagina, capa


class AsistenteInicial(QDialog):
    def __init__(self, con: sqlite3.Connection, parent=None):
        super().__init__(parent)
        self.con = con
        self.abrir_migracion = False
        self.setObjectName("asistente")
        self.setWindowTitle(f"{NOMBRE_APP}: configuración inicial")
        self.setModal(True)
        self.setMinimumSize(900, 600)
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)

        marca = QWidget()
        marca.setObjectName("marcaAcceso")
        marca.setAttribute(Qt.WA_StyledBackground, True)
        marca.setFixedWidth(250)
        capa_marca = QVBoxLayout(marca)
        capa_marca.setContentsMargins(26, 32, 26, 26)
        capa_marca.setSpacing(6)
        nombre = QLabel(NOMBRE_APP)
        nombre.setObjectName("marcaNombre")
        capa_marca.addWidget(nombre)
        sub = QLabel("Configuración inicial")
        sub.setObjectName("marcaEmpresa")
        capa_marca.addWidget(sub)
        capa_marca.addSpacing(24)
        self.lbl_pasos = []
        for i, texto in enumerate(primer_uso.PASOS, start=1):
            lbl = QLabel(f"{_numero(i)}.  {texto}" + ("  (opcional)" if i == 5 else ""))
            lbl.setObjectName("pasoAsistente")
            if i < primer_uso.primer_paso():
                lbl.hide()
            capa_marca.addWidget(lbl)
            self.lbl_pasos.append(lbl)
        capa_marca.addStretch()
        capa.addWidget(marca)

        derecha = QWidget()
        capa_der = QVBoxLayout(derecha)
        capa_der.setContentsMargins(36, 30, 36, 24)
        capa_der.setSpacing(12)
        self.paginas = QStackedWidget()
        for construir in (self._paso_contrasena, self._paso_empresa, self._paso_sucursales,
                          self._paso_respaldos, self._paso_migracion):
            self.paginas.addWidget(construir())
        capa_der.addWidget(self.paginas, 1)
        self.lbl_error = etiqueta_error()
        capa_der.addWidget(self.lbl_error)
        botones = QHBoxLayout()
        self.btn_anterior = QPushButton("‹  &Anterior")
        self.btn_anterior.setProperty("secundario", True)
        self.btn_siguiente = QPushButton("&Siguiente  ›")
        self.btn_siguiente.setToolTip("Alt+S o Ctrl+Enter")
        for b in (self.btn_anterior, self.btn_siguiente):
            b.setAutoDefault(False)
        self.btn_anterior.clicked.connect(self.anterior)
        self.btn_siguiente.clicked.connect(self.siguiente)
        botones.addWidget(self.btn_anterior)
        botones.addStretch()
        botones.addWidget(self.btn_siguiente)
        capa_der.addLayout(botones)
        capa.addWidget(derecha, 1)

        for tecla in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(tecla), self, activated=self.siguiente)

        self.ir_a(primer_uso.paso_inicial(con))

    # --- pasos ------------------------------------------------------------------------------
    def _paso_contrasena(self) -> QWidget:
        pagina, capa = _pagina(
            1, "Su contraseña",
            "Protege la información del programa. Se pedirá cada vez que lo abra.")
        self.pasos_contrasena = QStackedWidget()
        # a) formulario
        form_w = QWidget()
        form = QFormLayout(form_w)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setContentsMargins(0, 0, 0, 0)
        self.txt_nombre = QLineEdit()
        self.txt_nombre.setPlaceholderText("Aparece como responsable en los reportes")
        self.txt_correo = QLineEdit()
        self.txt_telefono = QLineEdit()
        self.txt_contrasena = QLineEdit()
        self.txt_confirmar = QLineEdit()
        for campo in (self.txt_contrasena, self.txt_confirmar):
            campo.setEchoMode(QLineEdit.Password)
        self.txt_contrasena.setPlaceholderText("Mínimo 8 caracteres, con letras y números")
        form.addRow("Su &nombre *", self.txt_nombre)
        form.addRow("&Correo", self.txt_correo)
        form.addRow("&Teléfono", self.txt_telefono)
        form.addRow("Con&traseña *", self.txt_contrasena)
        form.addRow("Con&firmar contraseña *", self.txt_confirmar)
        campos = [self.txt_nombre, self.txt_correo, self.txt_telefono, self.txt_contrasena,
                  self.txt_confirmar]
        for actual, sig in zip(campos, campos[1:]):
            actual.returnPressed.connect(sig.setFocus)
        self.txt_confirmar.returnPressed.connect(self.siguiente)
        self.pasos_contrasena.addWidget(form_w)
        # b) clave de recuperación recién creada
        self.panel_clave = PanelClave()
        self.panel_clave.confirmado.connect(lambda ok: ok and self.lbl_error.hide())
        self.pasos_contrasena.addWidget(self.panel_clave)
        # c) ya existía (se reabrió el asistente)
        lista = QLabel("La contraseña ya está creada. Puede cambiarla después en "
                       "Empresa › Perfil del contador.")
        lista.setProperty("rol", "nota")
        lista.setWordWrap(True)
        self.pasos_contrasena.addWidget(lista)
        capa.addWidget(self.pasos_contrasena)
        capa.addStretch()
        return pagina

    def _paso_empresa(self) -> QWidget:
        pagina, capa = _pagina(2, "Datos de la empresa",
                               "El nombre es obligatorio; RFC, domicilio y logotipo pueden esperar.")
        self.form_empresa = FormularioEmpresa(self.con)
        self.form_empresa.btn_guardar.hide()  # se guarda con «Siguiente»
        self.form_empresa.txt_nombre.returnPressed.connect(self.form_empresa.txt_rfc.setFocus)
        self.form_empresa.txt_rfc.returnPressed.connect(self.form_empresa.txt_domicilio.setFocus)
        capa.addWidget(self.form_empresa, 1)
        return pagina

    def _paso_sucursales(self) -> QWidget:
        pagina, capa = _pagina(
            3, "Sucursales y turnos",
            "Agregue al menos una sucursal (el CD cuenta como una más). Después puede agregar o "
            "cambiar sucursales, turnos y cajeros en Catálogos.")
        fila = QHBoxLayout()
        self.txt_sucursal = QLineEdit()
        self.txt_sucursal.setPlaceholderText("Nombre, ej. Suc 1 o CD")
        self.txt_clave_suc = QLineEdit()
        self.txt_clave_suc.setPlaceholderText("Clave del Excel (opcional)")
        self.txt_clave_suc.setMaximumWidth(200)
        self.btn_agregar = QPushButton("A&gregar")
        self.btn_agregar.setProperty("secundario", True)
        self.btn_agregar.setAutoDefault(False)
        self.btn_agregar.setToolTip("Enter en el nombre o la clave")
        lbl = QLabel("Su&cursal")
        lbl.setBuddy(self.txt_sucursal)
        fila.addWidget(lbl)
        fila.addWidget(self.txt_sucursal, 1)
        fila.addWidget(self.txt_clave_suc)
        fila.addWidget(self.btn_agregar)
        capa.addLayout(fila)
        self.txt_sucursal.returnPressed.connect(self.txt_clave_suc.setFocus)
        self.txt_clave_suc.returnPressed.connect(self.agregar_sucursal)
        self.btn_agregar.clicked.connect(self.agregar_sucursal)
        self.lst_sucursales = QListWidget()
        self.lst_sucursales.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.lst_sucursales.setToolTip("Supr quita las sucursales nuevas elegidas")
        QShortcut(QKeySequence.Delete, self.lst_sucursales,
                  activated=self.quitar_sucursales).setContext(Qt.WidgetShortcut)
        capa.addWidget(self.lst_sucursales, 1)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.txt_turnos = QLineEdit(", ".join(primer_uso.TURNOS_INICIALES))
        form.addRow("T&urnos de las sucursales nuevas (separados por coma)", self.txt_turnos)
        self.txt_turnos.returnPressed.connect(self.siguiente)
        capa.addLayout(form)
        return pagina

    def _paso_respaldos(self) -> QWidget:
        pagina, capa = _pagina(
            4, "Respaldos automáticos",
            "Al cerrar el programa se guarda una copia de la información en esta carpeta "
            "(una vez al día). Para tener una copia fuera del equipo use Respaldos › Respaldar "
            "ahora con una memoria USB.")
        fila = QHBoxLayout()
        lbl = QLabel("&Carpeta")
        self.txt_carpeta = QLineEdit()
        lbl.setBuddy(self.txt_carpeta)
        self.btn_carpeta = QPushButton("&Elegir…")
        self.btn_carpeta.setProperty("secundario", True)
        self.btn_carpeta.setAutoDefault(False)
        self.btn_carpeta.clicked.connect(self.elegir_carpeta)
        fila.addWidget(lbl)
        fila.addWidget(self.txt_carpeta, 1)
        fila.addWidget(self.btn_carpeta)
        capa.addLayout(fila)
        self.txt_carpeta.returnPressed.connect(self.siguiente)
        capa.addStretch()
        return pagina

    def _paso_migracion(self) -> QWidget:
        pagina, capa = _pagina(
            5, "Traer sus libros de Excel (opcional)",
            "Puede importar ahora los cortes y el concentrado de sus libros actuales, o hacerlo "
            "cuando quiera desde la pestaña Importar y exportar.")
        self.chk_migrar = QCheckBox("Abrir «&Importar y exportar» al terminar")
        capa.addWidget(self.chk_migrar)
        nota = QLabel("Listo. Al terminar se abre la ventana principal.")
        nota.setProperty("rol", "nota")
        nota.setWordWrap(True)
        capa.addWidget(nota)
        capa.addStretch()
        return pagina

    # --- navegación ---------------------------------------------------------------------------
    @property
    def paso(self) -> int:
        return self.paginas.currentIndex() + 1

    def ir_a(self, paso: int) -> None:
        self.paginas.setCurrentIndex(paso - 1)
        self._error("")
        for i, lbl in enumerate(self.lbl_pasos, start=1):
            lbl.setProperty("estado", "actual" if i == paso else
                            "hecho" if i <= primer_uso.paso_guardado(self.con) else "")
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)
        self.btn_anterior.setEnabled(paso > primer_uso.primer_paso())
        self.btn_siguiente.setText("&Terminar" if paso == len(primer_uso.PASOS) else "&Siguiente  ›")
        self._al_entrar(paso)

    def _al_entrar(self, paso: int) -> None:
        if paso == 1:
            if self.pasos_contrasena.currentIndex() != 1:
                self.pasos_contrasena.setCurrentIndex(2 if contrasenas.hay_contrasena(self.con) else 0)
            if self.pasos_contrasena.currentIndex() == 0:
                datos = acceso.contador(self.con)  # perfil guardado sin contraseña
                if datos and not self.txt_nombre.text():
                    self.txt_nombre.setText(datos["nombre"])
                    self.txt_correo.setText(datos["correo"] or "")
                    self.txt_telefono.setText(datos["telefono"] or "")
                self.txt_nombre.setFocus()
        elif paso == 2:
            self.form_empresa.cargar()
            self.form_empresa.txt_nombre.setFocus()
        elif paso == 3:
            self._llenar_sucursales()
            self.txt_sucursal.setFocus()
        elif paso == 4:
            if not self.txt_carpeta.text():
                self.txt_carpeta.setText(str(respaldos.carpeta_automatica(self.con)))
            self.txt_carpeta.setFocus()
        elif paso == 5:
            self.chk_migrar.setFocus()

    def anterior(self) -> None:
        if self.paso > primer_uso.primer_paso():
            self.ir_a(self.paso - 1)

    def siguiente(self) -> bool:
        """Guarda el paso actual y pasa al siguiente (o termina). False si algo no es válido."""
        try:
            listo = [self._guardar_contrasena, self._guardar_empresa, self._guardar_sucursales,
                     self._guardar_carpeta, self._terminar][self.paso - 1]()
        except ValueError as e:
            self._error(str(e))
            return False
        if not listo:
            return False
        if self.paso < len(primer_uso.PASOS):
            primer_uso.marcar_paso(self.con, self.paso)
            self.ir_a(self.paso + 1)
        return True

    def _guardar_contrasena(self) -> bool:
        actual = self.pasos_contrasena.currentIndex()
        if actual == 0:
            clave = acceso.crear_contador(self.con, self.txt_nombre.text(), self.txt_contrasena.text(),
                                          self.txt_confirmar.text(), self.txt_correo.text(),
                                          self.txt_telefono.text())
            self.txt_contrasena.clear()
            self.txt_confirmar.clear()
            self.panel_clave.poner(clave)
            self.pasos_contrasena.setCurrentIndex(1)
            self._error("")
            self.panel_clave.chk_guardada.setFocus()
            return False  # se queda para que guarde la clave
        if actual == 1 and not self.panel_clave.chk_guardada.isChecked():
            raise ValueError(MSG_GUARDE_CLAVE)
        self.pasos_contrasena.setCurrentIndex(2)
        return True

    def _guardar_empresa(self) -> bool:
        if not self.form_empresa.guardar():
            self.form_empresa.txt_nombre.setFocus()
            return False
        return True

    def _llenar_sucursales(self) -> None:
        nuevas = [self.lst_sucursales.item(i) for i in range(self.lst_sucursales.count())
                  if self.lst_sucursales.item(i).data(Qt.UserRole)]
        guardadas = [(it.data(Qt.UserRole), it.text()) for it in nuevas]
        self.lst_sucursales.clear()
        for s in sucursales.listar(self.con):
            texto = s["nombre"] + (f"  (clave {s['clave']})" if s["clave"] else "") + "  · ya registrada"
            item = QListWidgetItem(texto)
            item.setFlags(Qt.ItemIsEnabled)
            self.lst_sucursales.addItem(item)
        for datos, texto in guardadas:
            item = QListWidgetItem(texto)
            item.setData(Qt.UserRole, datos)
            self.lst_sucursales.addItem(item)

    def nuevas_sucursales(self) -> list[tuple[str, str | None]]:
        return [tuple(self.lst_sucursales.item(i).data(Qt.UserRole))
                for i in range(self.lst_sucursales.count())
                if self.lst_sucursales.item(i).data(Qt.UserRole)]

    def agregar_sucursal(self) -> bool:
        nombre = self.txt_sucursal.text().strip()
        clave = self.txt_clave_suc.text().strip() or None
        if not nombre:
            self._error(sucursales.MSG_NOMBRE)
            self.txt_sucursal.setFocus()
            return False
        existentes = {s["nombre"].casefold() for s in sucursales.listar(self.con, solo_activas=False)}
        existentes |= {n.casefold() for n, _ in self.nuevas_sucursales()}
        if nombre.casefold() in existentes:
            self._error(sucursales.MSG_DUPLICADA)
            self.txt_sucursal.selectAll()
            self.txt_sucursal.setFocus()
            return False
        item = QListWidgetItem(nombre + (f"  (clave {clave})" if clave else ""))
        item.setData(Qt.UserRole, [nombre, clave])
        self.lst_sucursales.addItem(item)
        self.txt_sucursal.clear()
        self.txt_clave_suc.clear()
        self._error("")
        self.txt_sucursal.setFocus()
        return True

    def quitar_sucursales(self) -> None:
        for item in self.lst_sucursales.selectedItems():
            if item.data(Qt.UserRole):
                self.lst_sucursales.takeItem(self.lst_sucursales.row(item))

    def _guardar_sucursales(self) -> bool:
        if self.txt_sucursal.text().strip() and not self.agregar_sucursal():
            return False  # escribió una y no dio Enter: se agrega antes de seguir
        primer_uso.guardar_sucursales(self.con, self.nuevas_sucursales(),
                                      self.txt_turnos.text().split(","))
        self._llenar_sucursales()
        return True

    def elegir_carpeta(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta de respaldos", self.txt_carpeta.text())
        if carpeta:
            self.txt_carpeta.setText(carpeta)

    def _guardar_carpeta(self) -> bool:
        primer_uso.guardar_carpeta(self.con, self.txt_carpeta.text())
        return True

    def _terminar(self) -> bool:
        primer_uso.terminar(self.con)
        self.abrir_migracion = self.chk_migrar.isChecked()
        configuracion.escribir(self.con, "contexto_activo", "EMPRESA")
        self.accept()
        return True

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    def reject(self) -> None:
        """Esc o cerrar: pregunta. Lo guardado se queda y al reabrir continúa desde aquí."""
        if self.paso == 1 and self.pasos_contrasena.currentIndex() == 1 \
                and not self.panel_clave.chk_guardada.isChecked():
            self._error(MSG_GUARDE_CLAVE)
            return
        if self.confirmar_salida():
            super().reject()

    def confirmar_salida(self) -> bool:
        caja, si = caja_confirmacion(
            self, "¿Salir de la configuración inicial?\n\nLo que ya guardó se conserva; al volver "
            "a abrir el programa continuará desde este paso.", "&Sí, salir")
        caja.exec()
        return caja.clickedButton() is si
