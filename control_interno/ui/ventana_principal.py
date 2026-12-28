"""Ventana principal: menú superior, barra lateral de contexto, módulos y barra de estado."""
import sqlite3
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from control_interno import NOMBRE_APP, config
from control_interno.repos import configuracion, cortes, empresa, sucursales
from control_interno.servicios import respaldos

from .acceso import DialogoAcceso
from .modulos import CATALOGOS, MODULOS
from .modulos.base import Pantalla
from .modulos.corte_mes import CorteMes
from .modulos.migracion import Migracion
from .modulos.registro_diario import RegistroDiario
from .widgets.dialogo_atajos import DialogoAtajos
from .widgets.divisor import Divisor
from .widgets.inactividad import VigilanteInactividad
from .widgets.pistas import Pista, Pistas, asignar_letras

# Menú superior (RF-08). Las opciones que están en CATALOGOS abren su pantalla;
# si alguna no tuviera pantalla todavía, avisa que está pendiente.
MENUS = {
    "Empresa": ["Datos de la empresa", "Perfil del contador"],
    "Catálogos": ["Sucursales", "Turnos", "Cajeros"],
    "Cierre de ejercicio": ["Cerrar ejercicio"],
    "Respaldos": ["Respaldar ahora", "Restaurar respaldo"],
    "Configuración": ["Parámetros del sistema", "Bloquear ahora"],
    "Ayuda": ["Atajos de teclado"],
}
# Letra de cada menú con Alt (Alt+E abre Empresa, etc.).
TITULOS_MENU = {"Empresa": "&Empresa", "Catálogos": "&Catálogos",
                "Cierre de ejercicio": "C&ierre de ejercicio", "Respaldos": "&Respaldos",
                "Configuración": "C&onfiguración", "Ayuda": "Ay&uda"}
# Letra de cada opción dentro de su menú: Alt+E, D abre Datos de la empresa (RF-36).
TEXTOS_OPCION = {"Datos de la empresa": "&Datos de la empresa",
                 "Perfil del contador": "&Perfil del contador",
                 "Sucursales": "&Sucursales", "Turnos": "&Turnos", "Cajeros": "&Cajeros",
                 "Cerrar ejercicio": "&Cerrar ejercicio",
                 "Respaldar ahora": "&Respaldar ahora", "Restaurar respaldo": "Re&staurar respaldo",
                 "Parámetros del sistema": "&Parámetros del sistema",
                 "Bloquear ahora": "&Bloquear ahora", "Atajos de teclado": "&Atajos de teclado"}


class VentanaPrincipal(QMainWindow):
    def __init__(self, con: sqlite3.Connection, vigilar_inactividad: bool = True):
        super().__init__()
        self.con = con
        self.bloqueada = False
        self.setWindowTitle(NOMBRE_APP)
        self.setMinimumSize(1100, 650)
        self.resize(1280, 760)

        self._ultima_sucursal: int | None = None  # para Ctrl+Tab
        self._crear_menu()
        self._crear_cuerpo()
        self._crear_barra_estado()
        self._crear_atajos()
        self.cargar_contexto()
        self.pistas = Pistas(self)  # KeyTips al soltar Alt (RF-36)

        # ERS 3.3.2: tras los minutos sin uso de Configuración se pide otra vez la contraseña.
        self.vigilante = VigilanteInactividad(con, parent=self)
        self.vigilante.inactivo.connect(self.bloquear)
        if vigilar_inactividad and config.PEDIR_CONTRASENA:
            self.vigilante.iniciar()

    # --- construcción -------------------------------------------------
    def _crear_menu(self) -> None:
        self.acciones = {}
        for titulo, opciones in MENUS.items():
            menu = self.menuBar().addMenu(TITULOS_MENU[titulo])
            for opcion in opciones:
                if opcion == "Bloquear ahora" and not config.PEDIR_CONTRASENA:
                    continue
                accion = menu.addAction(TEXTOS_OPCION.get(opcion, opcion))
                if opcion == "Bloquear ahora":
                    accion.triggered.connect(self.bloquear)
                elif opcion == "Atajos de teclado":
                    accion.triggered.connect(self.mostrar_atajos)
                elif opcion in CATALOGOS:
                    accion.triggered.connect(lambda _=False, o=opcion: self.abrir_desde_menu(o))
                else:
                    accion.triggered.connect(lambda _=False, o=opcion: self._pendiente(o))
                self.acciones[opcion] = accion
        # Ctrl+E es "Exportar a Excel la vista actual" y Ctrl+1..7 los módulos (RF-36);
        # la empresa se abre con Alt+E, D y los catálogos con Alt+C y su letra.
        self.acciones["Atajos de teclado"].setShortcut(QKeySequence("F1"))
        self.acciones["Respaldar ahora"].setShortcut(QKeySequence("Ctrl+B"))
        self.acciones["Parámetros del sistema"].setShortcut(QKeySequence("Ctrl+,"))
        if "Bloquear ahora" in self.acciones:
            self.acciones["Bloquear ahora"].setShortcut(QKeySequence("Ctrl+L"))

    def _crear_cuerpo(self) -> None:
        # Barra lateral y contenido separados por un divisor que se puede arrastrar.
        central = Divisor(self.con, "lateral")
        central.setObjectName("divisorPrincipal")
        central.setHandleWidth(3)

        lateral = QWidget()
        lateral.setObjectName("panelLateral")
        lateral.setAttribute(Qt.WA_StyledBackground, True)
        lateral.setMinimumWidth(170)
        lateral.setMaximumWidth(420)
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
        self.barra_lateral.setWordWrap(True)
        self.barra_lateral.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.barra_lateral.currentItemChanged.connect(self._contexto_cambiado)
        capa_lateral.addWidget(self.barra_lateral)
        central.addWidget(lateral)

        # Página 0: pestañas de módulos. Las pantallas del menú (catálogos) se muestran
        # en su propia página, con "Volver" para regresar a los módulos.
        self.paginas = QStackedWidget()
        self.pestanas = QTabWidget()
        self.pestanas.setDocumentMode(True)
        self.paginas.addWidget(self.pestanas)
        self.pantallas: list[Pantalla] = []
        for clase in MODULOS:
            pantalla = clase(self.con)
            self._conectar(pantalla)
            self.pestanas.addTab(pantalla, pantalla.titulo)
        self._paginas_menu: dict[type, QWidget] = {}
        central.addWidget(self.paginas)
        central.setStretchFactor(1, 1)
        central.setSizes([230, 1050])
        central.recuperar()
        self.divisor = central

        self.setCentralWidget(central)

    def _crear_atajos(self) -> None:
        """Atajos de toda la ventana (RF-36). La lista completa está en ui/atajos.py."""
        for i in range(min(self.pestanas.count(), 9)):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.ir_a_modulo(i))
        QShortcut(QKeySequence("Ctrl+Tab"), self, activated=self.alternar_contexto)
        # Shift+Tab llega como Backtab según el sistema; se registran las dos formas.
        for tecla in ("Ctrl+Shift+Tab", "Ctrl+Shift+Backtab"):
            QShortcut(QKeySequence(tecla), self, activated=self.siguiente_sucursal)

    def _crear_barra_estado(self) -> None:
        self.lbl_empresa = QLabel()
        self.lbl_sucursal = QLabel()
        self.lbl_respaldo = QLabel()
        self.lbl_aviso_respaldo = QLabel()
        self.lbl_aviso_respaldo.setObjectName("avisoRespaldo")
        barra = self.statusBar()
        barra.addWidget(self.lbl_empresa)
        barra.addWidget(self.lbl_sucursal)
        barra.addPermanentWidget(self.lbl_aviso_respaldo)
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
            self._agregar_seccion("Agréguelas en Catálogos › Sucursales")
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
        if ultimo:
            ultimo = datetime.fromisoformat(ultimo).strftime("%d/%m/%Y %H:%M")
        self.lbl_respaldo.setText(f"Último respaldo: {ultimo or 'nunca'}")
        # RF-34: más de 7 días (configurable) sin respaldo fuera del equipo.
        aviso = respaldos.aviso_externo(self.con)
        self.lbl_aviso_respaldo.setText(aviso)
        self.lbl_aviso_respaldo.setVisible(bool(aviso))

    # --- pantallas ------------------------------------------------------
    def _conectar(self, pantalla: Pantalla) -> None:
        pantalla.cambiar_contexto(getattr(self, "_contexto", None))
        pantalla.datos_cambiados.connect(lambda p=pantalla: self.refrescar(p))
        pantalla.aviso.connect(lambda texto: self.statusBar().showMessage(texto, 5000))
        pantalla.abrir_corte.connect(self.ir_a_corte)
        pantalla.abrir_periodo.connect(self.ir_a_periodo)
        pantalla.abrir_opcion.connect(self.abrir_desde_menu)
        self.pantallas.append(pantalla)

    def abrir(self, opcion: str) -> Pantalla:
        """Muestra la pantalla de una opción del menú. Se crea la primera vez y se conserva."""
        clase = CATALOGOS[opcion]
        pagina = self._paginas_menu.get(clase)
        if pagina is None:
            pagina = QWidget()
            capa = QVBoxLayout(pagina)
            capa.setContentsMargins(0, 0, 0, 0)
            capa.setSpacing(0)
            barra = QWidget()
            barra.setObjectName("barraVolver")
            barra.setAttribute(Qt.WA_StyledBackground, True)
            capa_barra = QHBoxLayout(barra)
            capa_barra.setContentsMargins(20, 6, 20, 6)
            volver = QPushButton("‹  Volver a los módulos")
            volver.setObjectName("volver")
            volver.setCursor(Qt.PointingHandCursor)
            volver.clicked.connect(self.volver)
            capa_barra.addWidget(volver)
            capa_barra.addStretch()
            capa.addWidget(barra)
            pantalla = clase(self.con)
            self._conectar(pantalla)
            capa.addWidget(pantalla, 1)
            pagina.pantalla = pantalla
            self._paginas_menu[clase] = pagina
            self.paginas.addWidget(pagina)
        self.paginas.setCurrentWidget(pagina)
        return pagina.pantalla

    def abrir_desde_menu(self, opcion: str) -> Pantalla:
        """Abre la pantalla de la opción. Ctrl+B estando ya en Respaldos respalda de una vez."""
        visible = self.pantalla_visible()
        pantalla = self.abrir(opcion)
        if opcion == "Respaldar ahora" and visible is pantalla:
            pantalla.respaldar_ahora()
        elif hasattr(pantalla, "al_abrir_desde_menu"):
            pantalla.al_abrir_desde_menu(opcion)
        return pantalla

    def ir_a_corte(self, id_registro: int) -> None:
        """Abre un corte en Registro diario: elige su sucursal en la barra lateral y la pestaña."""
        r = cortes.obtener(self.con, id_registro)
        if r is None:
            return
        for i in range(self.barra_lateral.count()):
            if self.barra_lateral.item(i).data(Qt.UserRole) == r["id_sucursal"]:
                self.barra_lateral.setCurrentRow(i)
                break
        else:
            self.statusBar().showMessage(
                "La sucursal de este corte está inactiva. Actívela en Catálogos › Sucursales.", 6000)
            return
        self.volver()
        registro = next(p for p in self.pantallas if isinstance(p, RegistroDiario))
        self.pestanas.setCurrentWidget(registro)
        registro.abrir(id_registro)

    def ir_a_periodo(self, anio: int, mes: int, id_sucursal: int) -> None:
        """Abre Corte del mes en ese mes, con el contexto de la sucursal (0 = vista general)."""
        for i in range(self.barra_lateral.count()):
            item = self.barra_lateral.item(i)
            if item.flags() & Qt.ItemIsSelectable and (item.data(Qt.UserRole) or 0) == id_sucursal:
                self.barra_lateral.setCurrentRow(i)
                break
        else:
            self.statusBar().showMessage(
                "La sucursal está inactiva. Actívela en Catálogos › Sucursales.", 6000)
            return
        self.volver()
        corte = next(p for p in self.pantallas if isinstance(p, CorteMes))
        self.pestanas.setCurrentWidget(corte)
        corte.mostrar_mes(anio, mes)

    def volver(self) -> None:
        self.paginas.setCurrentIndex(0)

    # --- teclado (RF-36) -------------------------------------------------------------------
    def ir_a_modulo(self, indice: int) -> Pantalla | None:
        """Ctrl+1..7: muestra el módulo y deja el foco en su primer campo."""
        if not 0 <= indice < self.pestanas.count():
            return None
        self.volver()
        self.pestanas.setCurrentIndex(indice)
        pantalla = self.pestanas.currentWidget()
        self._enfocar_dentro(pantalla)
        return pantalla

    def _enfocar_dentro(self, pantalla: QWidget) -> None:
        """Foco al primer control de la pantalla, para que sus atajos funcionen de inmediato."""
        if pantalla.isAncestorOf(QApplication.focusWidget()):
            return
        w = pantalla.nextInFocusChain()
        while w is not pantalla and w is not None:
            if (pantalla.isAncestorOf(w) and w.isVisible() and w.isEnabled()
                    and w.focusPolicy() & Qt.TabFocus):
                w.setFocus(Qt.ShortcutFocusReason)
                return
            w = w.nextInFocusChain()
        pantalla.setFocus(Qt.ShortcutFocusReason)

    def _filas_sucursal(self) -> list[int]:
        return [i for i in range(self.barra_lateral.count())
                if self.barra_lateral.item(i).flags() & Qt.ItemIsSelectable
                and self.barra_lateral.item(i).data(Qt.UserRole) is not None]

    def alternar_contexto(self) -> None:
        """Ctrl+Tab: de Vista general a la última sucursal elegida y de regreso."""
        filas = self._filas_sucursal()
        if self._contexto is not None:
            self.barra_lateral.setCurrentRow(1)  # Vista general
            return
        if not filas:
            self.statusBar().showMessage("No hay sucursales activas. Agréguelas en Catálogos › "
                                         "Sucursales (Alt+C, S).", 6000)
            return
        fila = next((i for i in filas
                     if self.barra_lateral.item(i).data(Qt.UserRole) == self._ultima_sucursal),
                    filas[0])
        self.barra_lateral.setCurrentRow(fila)

    def siguiente_sucursal(self) -> None:
        """Ctrl+Shift+Tab: la sucursal que sigue en la barra lateral (después de la última, la primera)."""
        filas = self._filas_sucursal()
        if not filas:
            self.alternar_contexto()  # explica que no hay
            return
        actual = self.barra_lateral.currentRow()
        self.barra_lateral.setCurrentRow(next((i for i in filas if i > actual), filas[0]))

    def mostrar_atajos(self) -> None:
        """F1: la lista de atajos, con los de la pantalla abierta primero."""
        DialogoAtajos(self.pantalla_visible().titulo, self).exec()

    def pistas_raiz(self) -> list[Pista]:
        """Primer nivel de las pistas: menús, barra lateral y módulos (o la pantalla del menú)."""
        pistas = self.pistas.pistas_menus()
        actual = self.barra_lateral.currentItem()
        pistas.append(Pista(
            nombre="Barra lateral", preferida="L",
            rect=self.pistas.rect_en_ventana(
                self.barra_lateral.viewport(),
                self.barra_lateral.visualItemRect(actual) if actual else None),
            accion=lambda: self.barra_lateral.setFocus(Qt.ShortcutFocusReason), lugar="centro"))
        if self.paginas.currentWidget() is self.pestanas:
            barra = self.pestanas.tabBar()

            def nivel_pantalla() -> list[Pista]:
                return asignar_letras(self.pistas.pistas_de(self.pestanas.currentWidget(),
                                                            nivel_pantalla))

            for i in range(self.pestanas.count()):
                pistas.append(Pista(
                    nombre=self.pestanas.tabText(i), preferida=str(i + 1),
                    rect=self.pistas.rect_en_ventana(barra, barra.tabRect(i)),
                    accion=lambda i=i: self.ir_a_modulo(i), siguiente=nivel_pantalla))
        else:
            pagina = self.paginas.currentWidget()
            volver = pagina.findChild(QPushButton, "volver")
            pistas.append(Pista(nombre="Volver a los módulos", preferida="V",
                                rect=self.pistas.rect_en_ventana(volver), accion=self.volver))
            pistas += self.pistas.pistas_de(pagina.pantalla)
        return asignar_letras(pistas)

    def abrir_migracion(self) -> None:
        """Al terminar el asistente (paso 5): la pestaña Importar y exportar."""
        self.volver()
        self.pestanas.setCurrentWidget(next(p for p in self.pantallas if isinstance(p, Migracion)))

    # --- bloqueo por inactividad (ERS 3.3.2) -------------------------------------------
    def bloquear(self) -> bool:
        """Oculta el contenido y pide la contraseña. True si la escribió; si eligió salir, cierra."""
        if self.bloqueada:
            return False
        self.bloqueada = True
        self.vigilante.pausado = True
        self.centralWidget().hide()
        self.menuBar().setEnabled(False)
        try:
            desbloqueada = self.pedir_contrasena_bloqueo()
        finally:
            self.bloqueada = False
            self.vigilante.pausado = False
            self.vigilante.reiniciar()
        if desbloqueada:
            self.centralWidget().show()
            self.menuBar().setEnabled(True)
            self.cargar_contexto()  # pudo cambiar el nombre del contador o la empresa
            return True
        self.close()
        return False

    def pedir_contrasena_bloqueo(self) -> bool:
        return bool(DialogoAcceso(self.con, bloqueo=True, parent=self).exec())

    def pantalla_visible(self) -> Pantalla:
        pagina = self.paginas.currentWidget()
        return self.pestanas.currentWidget() if pagina is self.pestanas else pagina.pantalla

    def refrescar(self, origen: Pantalla | None = None) -> None:
        """Otra pantalla cambió empresa, sucursales, turnos o cajeros: todos vuelven a leer."""
        self.cargar_contexto()
        for pantalla in self.pantallas:
            if pantalla is not origen:
                pantalla.recargar()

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
        self._contexto = id_sucursal
        if id_sucursal is not None:
            self._ultima_sucursal = id_sucursal
        for pantalla in self.pantallas:
            pantalla.cambiar_contexto(id_sucursal)
        self.lbl_sucursal.setText(
            "Vista general" if id_sucursal is None else f"Sucursal: {actual.text()}"
        )
        configuracion.escribir(
            self.con, "contexto_activo", "EMPRESA" if id_sucursal is None else str(id_sucursal)
        )

    def closeEvent(self, evento) -> None:
        """Respaldo automático al cerrar, como máximo según la frecuencia configurada (RF-34)."""
        self.vigilante.detener()
        if self.con.in_transaction:  # nada debería quedar a medias; al cerrar se descartaría igual
            self.con.rollback()
        try:
            respaldos.automatico(self.con)
        except (respaldos.ErrorRespaldo, OSError, sqlite3.Error) as e:
            QMessageBox.warning(self, NOMBRE_APP, f"No se pudo crear el respaldo automático.\n\n{e}")
        super().closeEvent(evento)

    def _pendiente(self, opcion: str) -> None:
        QMessageBox.information(self, NOMBRE_APP, f"«{opcion}» todavía no está hecho.")
