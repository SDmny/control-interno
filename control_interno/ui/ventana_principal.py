"""Ventana principal: menú superior, barra lateral de contexto, módulos y barra de estado."""
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QTabWidget, QVBoxLayout, QWidget,
)

from control_interno import NOMBRE_APP
from control_interno.repos import configuracion, empresa, sucursales

from .modulos import MODULOS

# Menú superior (RF-08). Cada opción todavía avisa que está pendiente.
MENUS = {
    "Empresa": ["Datos de la empresa", "Perfil del contador"],
    "Catálogos": ["Sucursales", "Turnos", "Cajeros"],
    "Cierre de ejercicio": ["Cerrar ejercicio"],
    "Respaldos": ["Respaldar ahora", "Restaurar respaldo"],
    "Configuración": ["Parámetros del sistema"],
}


class VentanaPrincipal(QMainWindow):
    def __init__(self, con: sqlite3.Connection):
        super().__init__()
        self.con = con
        self.setWindowTitle(NOMBRE_APP)
        self.setMinimumSize(1100, 650)
        self.resize(1280, 760)

        self._crear_menu()
        self._crear_cuerpo()
        self._crear_barra_estado()
        self.cargar_contexto()

    # --- construcción -------------------------------------------------
    def _crear_menu(self) -> None:
        for titulo, opciones in MENUS.items():
            menu = self.menuBar().addMenu(titulo)
            for opcion in opciones:
                accion = menu.addAction(opcion)
                accion.triggered.connect(lambda _=False, o=opcion: self._pendiente(o))

    def _crear_cuerpo(self) -> None:
        central = QWidget()
        capa = QHBoxLayout(central)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)

        lateral = QWidget()
        lateral.setObjectName("panelLateral")
        lateral.setAttribute(Qt.WA_StyledBackground, True)
        lateral.setFixedWidth(230)
        capa_lateral = QVBoxLayout(lateral)
        capa_lateral.setContentsMargins(0, 0, 0, 8)
        capa_lateral.setSpacing(0)
        nombre_app = QLabel(NOMBRE_APP)
        nombre_app.setObjectName("nombreApp")
        capa_lateral.addWidget(nombre_app)
        self.lbl_nombre_empresa = QLabel()
        self.lbl_nombre_empresa.setObjectName("nombreEmpresa")
        capa_lateral.addWidget(self.lbl_nombre_empresa)
        self.barra_lateral = QListWidget()
        self.barra_lateral.setObjectName("barraLateral")
        self.barra_lateral.setSpacing(1)
        self.barra_lateral.currentItemChanged.connect(self._contexto_cambiado)
        capa_lateral.addWidget(self.barra_lateral)
        capa.addWidget(lateral)

        self.pestanas = QTabWidget()
        self.pestanas.setDocumentMode(True)
        self.pantallas = [clase() for clase in MODULOS]
        for pantalla in self.pantallas:
            self.pestanas.addTab(pantalla, pantalla.titulo)
        capa.addWidget(self.pestanas, 1)

        self.setCentralWidget(central)

    def _crear_barra_estado(self) -> None:
        self.lbl_empresa = QLabel()
        self.lbl_sucursal = QLabel()
        self.lbl_respaldo = QLabel()
        barra = self.statusBar()
        barra.addWidget(self.lbl_empresa)
        barra.addWidget(self.lbl_sucursal)
        barra.addPermanentWidget(self.lbl_respaldo)

    # --- datos --------------------------------------------------------
    def cargar_contexto(self) -> None:
        """Llena la barra lateral con Empresa + sucursales activas y recuerda la última elegida."""
        datos = empresa.obtener(self.con)
        nombre_empresa = datos["nombre"] if datos else "Empresa sin configurar"

        self.barra_lateral.blockSignals(True)
        self.barra_lateral.clear()
        self._agregar_seccion("EMPRESA")
        self._agregar_opcion("Vista general", None)
        lista = sucursales.listar(self.con)
        self._agregar_seccion("SUCURSALES")
        if not lista:
            self._agregar_seccion("Sin sucursales todavía")
        for suc in lista:
            self._agregar_opcion(suc["nombre"], suc["id_sucursal"])
        self.barra_lateral.blockSignals(False)

        guardado = configuracion.leer(self.con, "contexto_activo", "EMPRESA")
        fila = 1  # "Vista general"
        for i in range(self.barra_lateral.count()):
            item = self.barra_lateral.item(i)
            if item.flags() & Qt.ItemIsSelectable and str(item.data(Qt.UserRole)) == guardado:
                fila = i
        self.barra_lateral.setCurrentRow(fila)

        self.lbl_nombre_empresa.setText(nombre_empresa)
        self.lbl_empresa.setText(nombre_empresa)
        ultimo = self.con.execute("SELECT MAX(fecha) AS f FROM historial_respaldos").fetchone()["f"]
        self.lbl_respaldo.setText(f"Último respaldo: {ultimo or 'nunca'}")

    def _agregar_seccion(self, texto: str) -> None:
        item = QListWidgetItem(texto)
        item.setFlags(Qt.NoItemFlags)  # encabezado: no se puede elegir
        fuente = item.font()
        fuente.setPointSizeF(fuente.pointSizeF() * 0.8)
        fuente.setBold(True)
        fuente.setLetterSpacing(QFont.PercentageSpacing, 108)
        item.setFont(fuente)
        self.barra_lateral.addItem(item)

    def _agregar_opcion(self, texto: str, id_sucursal: int | None) -> None:
        item = QListWidgetItem(texto)
        item.setData(Qt.UserRole, id_sucursal)
        self.barra_lateral.addItem(item)

    def _contexto_cambiado(self, actual: QListWidgetItem | None, _anterior) -> None:
        if actual is None:
            return
        id_sucursal = actual.data(Qt.UserRole)
        for pantalla in self.pantallas:
            pantalla.cambiar_contexto(id_sucursal)
        self.lbl_sucursal.setText(
            "Vista general" if id_sucursal is None else f"Sucursal: {actual.text()}"
        )
        configuracion.escribir(
            self.con, "contexto_activo", "EMPRESA" if id_sucursal is None else str(id_sucursal)
        )

    def _pendiente(self, opcion: str) -> None:
        QMessageBox.information(self, NOMBRE_APP, f"«{opcion}» todavía no está hecho.")
