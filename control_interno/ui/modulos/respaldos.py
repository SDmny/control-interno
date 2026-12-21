"""RF-34: respaldar ahora, restaurar y ver el historial de respaldos.

Lista de respaldos a la izquierda; a la derecha, respaldar a una carpeta (por ejemplo una
memoria USB) con contraseña opcional, restaurar y los datos de los respaldos automáticos.
"""
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from control_interno import NOMBRE_APP
from control_interno.repos import configuracion
from control_interno.servicios import respaldos
from control_interno.ui import tema
from control_interno.ui.widgets.dialogo_contrasena import DialogoContrasena
from control_interno.ui.widgets.divisor import Divisor

from .base import Pantalla, etiqueta_error, seccion

MSG_NO_COINCIDE = "Las contraseñas no coinciden."
COLUMNAS = ["Fecha", "Tipo", "Archivo", "Tamaño"]


def _tamano(bytes_: int | None) -> str:
    if not bytes_:
        return ""
    return f"{bytes_ / 1024:,.0f} KB" if bytes_ < 1024 ** 2 else f"{bytes_ / 1024 ** 2:,.1f} MB"


def _fecha(texto: str) -> str:
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return texto


class PantallaRespaldos(Pantalla):
    titulo = "Respaldos"
    requisitos = "RF-34"
    descripcion = ("Copias de seguridad de toda la información. Guarde una fuera del equipo "
                   "(memoria USB o disco externo) al menos cada semana.")

    def construir(self) -> None:
        fila = Divisor(self.con, "respaldos")

        marco_lista, capa_lista = seccion("Historial de respaldos")
        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.verticalHeader().hide()
        self.tabla.setTextElideMode(Qt.ElideMiddle)  # se ve el final del nombre (fecha y hora)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(QHeaderView.ResizeToContents)
        cabecera.setSectionResizeMode(2, QHeaderView.Stretch)
        self.tabla.itemSelectionChanged.connect(self._seleccion_cambiada)
        self.tabla.doubleClicked.connect(lambda _: self.restaurar_seleccionado())
        capa_lista.addWidget(self.tabla, 1)
        self.lbl_aviso = QLabel()
        self.lbl_aviso.setProperty("rol", "aviso")
        self.lbl_aviso.setWordWrap(True)
        capa_lista.addWidget(self.lbl_aviso)
        fila.addWidget(marco_lista)

        derecha = QWidget()
        capa_der = QVBoxLayout(derecha)
        capa_der.setContentsMargins(0, 0, 0, 0)
        capa_der.setSpacing(14)
        derecha.setMinimumWidth(340)

        marco_resp, capa_resp = seccion("Respaldar ahora")
        form = QFormLayout()
        self.txt_destino = QLineEdit()
        self.txt_destino.setPlaceholderText("Carpeta o memoria USB")
        self.btn_examinar = QPushButton("E&xaminar…")
        self.btn_examinar.setProperty("secundario", True)
        self.btn_examinar.setAutoDefault(False)
        self.btn_examinar.clicked.connect(self.elegir_destino)
        destino = QHBoxLayout()
        destino.addWidget(self.txt_destino, 1)
        destino.addWidget(self.btn_examinar)
        lbl_destino = QLabel("&Destino")
        lbl_destino.setBuddy(self.txt_destino)
        form.addRow(lbl_destino, destino)
        self.txt_contrasena = QLineEdit()
        self.txt_contrasena.setEchoMode(QLineEdit.Password)
        self.txt_contrasena.setPlaceholderText("Opcional")
        self.txt_confirmar = QLineEdit()
        self.txt_confirmar.setEchoMode(QLineEdit.Password)
        lbl_contra = QLabel("C&ontraseña")
        lbl_contra.setBuddy(self.txt_contrasena)
        form.addRow(lbl_contra, self.txt_contrasena)
        form.addRow("Confirmar", self.txt_confirmar)
        capa_resp.addLayout(form)
        nota = QLabel("Con contraseña el respaldo va cifrado: sin ella no se puede restaurar.")
        nota.setProperty("rol", "subtitulo")
        nota.setWordWrap(True)
        capa_resp.addWidget(nota)
        self.lbl_error = etiqueta_error()
        capa_resp.addWidget(self.lbl_error)
        self.btn_respaldar = QPushButton("&Respaldar ahora")
        self.btn_respaldar.setToolTip("Guardar una copia de toda la información (Ctrl+B)")
        self.btn_respaldar.clicked.connect(self.respaldar_ahora)
        for campo in (self.txt_destino, self.txt_contrasena, self.txt_confirmar):
            campo.returnPressed.connect(self.respaldar_ahora)
        capa_resp.addWidget(self.btn_respaldar, 0, Qt.AlignRight)
        capa_der.addWidget(marco_resp)

        marco_rest, capa_rest = seccion("Restaurar")
        txt = QLabel("Reemplaza toda la información por la de un respaldo. Antes se guarda "
                     "un respaldo de la información actual.")
        txt.setWordWrap(True)
        capa_rest.addWidget(txt)
        botones = QHBoxLayout()
        botones.addStretch()
        self.btn_rest_sel = QPushButton("Restaurar el &seleccionado")
        self.btn_rest_sel.setProperty("secundario", True)
        self.btn_rest_sel.setToolTip("Restaurar el respaldo elegido en la lista (Ctrl+Shift+R)")
        self.btn_rest_sel.clicked.connect(self.restaurar_seleccionado)
        self.btn_rest_archivo = QPushButton("Restaurar desde &archivo…")
        self.btn_rest_archivo.setProperty("secundario", True)
        self.btn_rest_archivo.setToolTip("Elegir un archivo .ci-respaldo (Ctrl+R)")
        self.btn_rest_archivo.clicked.connect(self.restaurar_desde_archivo)
        botones.addWidget(self.btn_rest_sel)
        botones.addWidget(self.btn_rest_archivo)
        capa_rest.addLayout(botones)
        capa_der.addWidget(marco_rest)

        marco_auto, capa_auto = seccion("Respaldos automáticos")
        self.lbl_auto = QLabel()
        self.lbl_auto.setWordWrap(True)
        capa_auto.addWidget(self.lbl_auto)
        botones_auto = QHBoxLayout()
        botones_auto.addStretch()
        self.btn_carpeta = QPushButton("Abrir &carpeta")
        self.btn_carpeta.setProperty("secundario", True)
        self.btn_carpeta.setToolTip("Abrir la carpeta del respaldo elegido o de los automáticos (Ctrl+O)")
        self.btn_carpeta.clicked.connect(self.abrir_carpeta)
        self.btn_config = QPushButton("Cambiar en Con&figuración")
        self.btn_config.setProperty("secundario", True)
        self.btn_config.clicked.connect(lambda: self.abrir_opcion.emit("Parámetros del sistema"))
        botones_auto.addWidget(self.btn_carpeta)
        botones_auto.addWidget(self.btn_config)
        capa_auto.addLayout(botones_auto)
        capa_der.addWidget(marco_auto)
        capa_der.addStretch()

        fila.addWidget(derecha)
        fila.setStretchFactor(0, 3)
        fila.setStretchFactor(1, 2)
        fila.recuperar()
        self.cuerpo.addWidget(fila, 1)

        # Ctrl+B es el atajo del menú Respaldos › Respaldar ahora: con esta pantalla abierta, respalda.
        for tecla, accion in (("Ctrl+R", self.restaurar_desde_archivo),
                              ("Ctrl+Shift+R", self.restaurar_seleccionado),
                              ("Ctrl+O", self.abrir_carpeta)):
            atajo = QShortcut(QKeySequence(tecla), self, activated=accion)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)
        self.setTabOrder(self.txt_destino, self.btn_examinar)
        self.setTabOrder(self.btn_examinar, self.txt_contrasena)
        self.setTabOrder(self.txt_contrasena, self.txt_confirmar)
        self.setTabOrder(self.txt_confirmar, self.btn_respaldar)
        self.txt_destino.setText(configuracion.leer(self.con, "ultima_carpeta_respaldo", "") or "")
        self.recargar()

    # --- datos ------------------------------------------------------------------
    def recargar(self) -> None:
        filas = respaldos.listar(self.con)
        self.tabla.setRowCount(len(filas))
        for i, f in enumerate(filas):
            ruta = Path(f["ruta"])
            existe = ruta.exists()
            valores = [_fecha(f["fecha"]), respaldos.TIPOS.get(f["tipo"], f["tipo"]),
                       ruta.name if existe else f"{ruta.name} (no se encuentra)", _tamano(f["tamano"])]
            for j, valor in enumerate(valores):
                item = QTableWidgetItem(valor)
                item.setData(Qt.UserRole, str(ruta))
                item.setToolTip(str(ruta))
                if not existe:
                    item.setForeground(QColor(tema.COLORES["texto_suave"]))
                self.tabla.setItem(i, j, item)
        aviso = respaldos.aviso_externo(self.con)
        self.lbl_aviso.setText(aviso)
        self.lbl_aviso.setVisible(bool(aviso))
        frecuencia = configuracion.leer(self.con, "frecuencia_respaldo", "DIARIO")
        conservar = configuracion.leer(self.con, "respaldos_a_conservar", "30")
        self.lbl_auto.setText(
            f"{respaldos.FRECUENCIAS.get(frecuencia, frecuencia)}. Se conservan los últimos "
            f"{conservar}.\nCarpeta: {respaldos.carpeta_automatica(self.con)}")
        self._seleccion_cambiada()

    def ruta_seleccionada(self) -> Path | None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return None
        return Path(self.tabla.item(filas[0].row(), 0).data(Qt.UserRole))

    def _seleccion_cambiada(self) -> None:
        ruta = self.ruta_seleccionada()
        self.btn_rest_sel.setEnabled(ruta is not None and ruta.exists())

    def al_abrir_desde_menu(self, opcion: str) -> None:
        """El menú Respaldos abre esta pantalla con el foco donde toca."""
        if opcion == "Restaurar respaldo":
            self.btn_rest_archivo.setFocus()
        else:
            self.txt_destino.setFocus()
            self.txt_destino.selectAll()

    # --- respaldar ----------------------------------------------------------------
    def elegir_destino(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta del respaldo", self.txt_destino.text())
        if carpeta:
            self.txt_destino.setText(carpeta)

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    def respaldar_ahora(self) -> Path | None:
        destino = self.txt_destino.text().strip()
        if not destino:
            self._error("Elija la carpeta donde se guardará el respaldo.")
            self.txt_destino.setFocus()
            return None
        contrasena = self.txt_contrasena.text()
        if contrasena != self.txt_confirmar.text():
            self._error(MSG_NO_COINCIDE)
            self.txt_confirmar.setFocus()
            return None
        try:
            ruta = respaldos.crear(self.con, destino, "MANUAL", contrasena or None)
        except respaldos.ErrorRespaldo as e:
            self._error(str(e))
            return None
        self._error("")
        configuracion.escribir(self.con, "ultima_carpeta_respaldo", destino)
        self.txt_contrasena.clear()
        self.txt_confirmar.clear()
        self.recargar()
        self.aviso.emit(f"Respaldo guardado en {ruta}")
        self.datos_cambiados.emit()  # la barra de estado muestra la fecha del último respaldo
        return ruta

    # --- restaurar ---------------------------------------------------------------
    def restaurar_seleccionado(self) -> bool:
        ruta = self.ruta_seleccionada()
        if ruta is None or not ruta.exists():
            return False
        return self.restaurar(ruta)

    def restaurar_desde_archivo(self) -> bool:
        inicio = str(self.ruta_seleccionada() or respaldos.carpeta_automatica(self.con))
        ruta, _ = QFileDialog.getOpenFileName(self, "Restaurar respaldo", inicio, respaldos.FILTRO)
        return self.restaurar(Path(ruta)) if ruta else False

    def pedir_contrasena(self, ruta: Path) -> str | None:
        """Contraseña de un respaldo cifrado; se comprueba antes de cerrar la ventana."""
        def validar(texto: str) -> str:
            try:
                respaldos.extraer(ruta, texto)
            except respaldos.ErrorRespaldo as e:
                return str(e)
            return ""
        dialogo = DialogoContrasena("Restaurar respaldo", respaldos.MSG_PIDE_CONTRASENA, validar,
                                    aceptar="&Restaurar", parent=self)
        return dialogo.texto() if dialogo.exec() else None

    def restaurar(self, ruta: Path) -> bool:
        try:
            info = respaldos.leer_info(ruta)
        except respaldos.ErrorRespaldo as e:
            self.mostrar_aviso(str(e))
            return False
        empresa = f" de {info['empresa']}" if info.get("empresa") else ""
        pregunta = (f"¿Restaurar el respaldo del {_fecha(info.get('fecha', ''))}{empresa}?\n\n"
                    "Toda la información actual se reemplazará por la del respaldo. Antes se "
                    "guardará un respaldo de la información actual.\n\nS para restaurar; Esc o N "
                    "para regresar.")
        if not self.confirmar(pregunta, si="&Sí, restaurar"):
            return False
        contrasena = None
        if info.get("cifrado"):
            contrasena = self.pedir_contrasena(ruta)
            if contrasena is None:
                return False
        try:
            hecho = respaldos.restaurar(self.con, ruta, contrasena)
        except respaldos.ErrorRespaldo as e:
            self.mostrar_aviso(str(e))
            return False
        self.recargar()
        self.datos_cambiados.emit()
        self.mostrar_resultado(
            "Respaldo restaurado.\n\nLa información que había antes quedó guardada en:\n"
            f"{hecho.previo}")
        self.aviso.emit("Respaldo restaurado.")
        return True

    def mostrar_resultado(self, texto: str) -> None:
        QMessageBox.information(self, NOMBRE_APP, texto)

    def abrir_carpeta(self) -> None:
        ruta = self.ruta_seleccionada()
        carpeta = ruta.parent if ruta else respaldos.carpeta_automatica(self.con)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))
