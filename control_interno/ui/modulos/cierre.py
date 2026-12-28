"""RF-09: cierre de ejercicio (o de mes).

A la izquierda, los cierres hechos y el detalle por sucursal del elegido. A la derecha, el
periodo a cerrar (hasta el fin del mes elegido) con lo que se va a consolidar y el botón de
cierre: advierte, pide la contraseña del contador (o escribir CERRAR si el programa se usa sin
contraseña), hace el respaldo previo y cierra.
"""
from datetime import date, datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from control_interno import NOMBRE_APP, config
from control_interno.repos import cierres
from control_interno.servicios import contrasenas, respaldos
from control_interno.servicios.dinero import formato_mxn
from control_interno.servicios.periodos import mover_mes
from control_interno.ui import tema
from control_interno.ui.widgets.dialogo_contrasena import DialogoContrasena
from control_interno.ui.widgets.divisor import Divisor

from .base import Pantalla, etiqueta_error, seccion
from .registro_diario import MESES

MSG_CONTRASENA = "La contraseña no es correcta."
PALABRA_CIERRE = "CERRAR"
MSG_PALABRA = f"Escriba {PALABRA_CIERRE} para confirmar."
MSG_SIN_CONTRASENA = ("Para cerrar un periodo hace falta la contraseña del contador. Cierre y "
                      "vuelva a abrir el programa para crearla.")
COLUMNAS_CIERRES = ["Periodo", "Cortes", "Ventas", "Diferencia", "Hecho el"]
COLUMNAS_DETALLE = ["Sucursal", "Cortes", "Ventas", "Diferencia"]


def _fecha(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def _tabla(columnas: list[str]) -> QTableWidget:
    tabla = QTableWidget(0, len(columnas))
    tabla.setHorizontalHeaderLabels(columnas)
    tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
    tabla.setSelectionMode(QAbstractItemView.SingleSelection)
    tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tabla.setShowGrid(False)
    tabla.verticalHeader().hide()
    tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    return tabla


def _celda(texto: str, numero: bool = False, centavos: int | None = None) -> QTableWidgetItem:
    item = QTableWidgetItem(texto)
    if numero:
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if centavos:
        item.setForeground(QColor(tema.COLORES["faltante" if centavos < 0 else "sobrante"]))
    return item


def llenar_detalle(tabla: QTableWidget, sucursales: list[dict], totales: dict) -> None:
    """Una fila por sucursal y la fila de totales (sirve para la vista previa y para un cierre hecho)."""
    filas = sucursales + [{"nombre": "Total", **totales, "es_total": True}] if sucursales else []
    tabla.setRowCount(len(filas))
    for i, s in enumerate(filas):
        historicas = sum((s.get("meses_historicos") or {}).values())
        ventas = s.get("ventas", 0) + (historicas if not s.get("es_total") else totales.get("ventas_historicas", 0))
        valores = [_celda(s["nombre"]), _celda(str(s.get("cortes", 0)), True),
                   _celda(formato_mxn(ventas), True),
                   _celda(formato_mxn(s.get("diferencia", 0)), True, s.get("diferencia", 0))]
        for j, item in enumerate(valores):
            if s.get("es_total"):
                fuente = item.font()
                fuente.setBold(True)
                item.setFont(fuente)
            tabla.setItem(i, j, item)


class PantallaCierre(Pantalla):
    titulo = "Cierre de ejercicio"
    requisitos = "RF-09"
    descripcion = ("Cierra un periodo hasta el fin de un mes: sus cortes, gastos y datos de reportes "
                   "quedan solo para consulta.")

    def construir(self) -> None:
        fila = Divisor(self.con, "cierre")

        izquierda = QWidget()
        capa_izq = QVBoxLayout(izquierda)
        capa_izq.setContentsMargins(0, 0, 0, 0)
        capa_izq.setSpacing(14)
        marco_lista, capa_lista = seccion("Cierres realizados")
        self.tabla_cierres = _tabla(COLUMNAS_CIERRES)
        cabecera = self.tabla_cierres.horizontalHeader()
        cabecera.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        cabecera.setStretchLastSection(True)
        self.tabla_cierres.itemSelectionChanged.connect(self._cierre_elegido)
        capa_lista.addWidget(self.tabla_cierres, 1)
        self.lbl_sin_cierres = QLabel("Todavía no hay cierres.")
        self.lbl_sin_cierres.setProperty("rol", "subtitulo")
        capa_lista.addWidget(self.lbl_sin_cierres)
        capa_izq.addWidget(marco_lista, 1)
        marco_det, capa_det = seccion("Detalle por sucursal")
        self.lbl_detalle = QLabel()
        self.lbl_detalle.setProperty("rol", "subtitulo")
        self.lbl_detalle.setWordWrap(True)
        capa_det.addWidget(self.lbl_detalle)
        self.tabla_detalle = _tabla(COLUMNAS_DETALLE)
        capa_det.addWidget(self.tabla_detalle, 1)
        capa_izq.addWidget(marco_det, 1)
        fila.addWidget(izquierda)

        marco_nuevo, capa_nuevo = seccion("Nuevo cierre")
        marco_nuevo.setMinimumWidth(360)
        self.lbl_estado = QLabel()
        self.lbl_estado.setProperty("rol", "nota")
        self.lbl_estado.setWordWrap(True)
        capa_nuevo.addWidget(self.lbl_estado)

        periodo = QHBoxLayout()
        lbl_hasta = QLabel("Cerrar &hasta el fin de")
        self.btn_anterior = QPushButton("‹")
        self.btn_anterior.setToolTip("Mes anterior (Alt+←)")
        self.btn_siguiente = QPushButton("›")
        self.btn_siguiente.setToolTip("Mes siguiente (Alt+→)")
        for b in (self.btn_anterior, self.btn_siguiente):
            b.setProperty("secundario", True)
            b.setFixedWidth(36)
            b.setStyleSheet("padding: 7px 0;")
            b.setAutoDefault(False)
        self.btn_anterior.clicked.connect(lambda: self.mover_mes(-1))
        self.btn_siguiente.clicked.connect(lambda: self.mover_mes(1))
        self.cmb_mes = QComboBox()
        for i, nombre in enumerate(MESES, start=1):
            self.cmb_mes.addItem(nombre.capitalize(), i)
        lbl_hasta.setBuddy(self.cmb_mes)
        self.spn_anio = QSpinBox()
        self.spn_anio.setRange(2000, 2100)
        for w in (lbl_hasta, self.btn_anterior, self.cmb_mes, self.spn_anio, self.btn_siguiente):
            periodo.addWidget(w)
        periodo.addStretch()
        capa_nuevo.addLayout(periodo)
        self.cmb_mes.currentIndexChanged.connect(lambda _: self.actualizar_vista_previa())
        self.spn_anio.valueChanged.connect(lambda _: self.actualizar_vista_previa())

        self.lbl_periodo = QLabel()
        self.lbl_periodo.setProperty("rol", "titulo_seccion")
        capa_nuevo.addWidget(self.lbl_periodo)
        self.tabla_previa = _tabla(COLUMNAS_DETALLE)
        capa_nuevo.addWidget(self.tabla_previa, 1)
        self.lbl_faltantes = QLabel()
        self.lbl_faltantes.setProperty("rol", "aviso")
        self.lbl_faltantes.setWordWrap(True)
        capa_nuevo.addWidget(self.lbl_faltantes)
        self.lbl_error = etiqueta_error()
        capa_nuevo.addWidget(self.lbl_error)
        self.btn_cerrar = QPushButton("C&errar periodo…")
        self.btn_cerrar.setToolTip("Advierte, pide confirmar, respalda y cierra (Ctrl+Enter)")
        self.btn_cerrar.clicked.connect(self.cerrar)
        capa_nuevo.addWidget(self.btn_cerrar, 0, Qt.AlignRight)
        fila.addWidget(marco_nuevo)
        fila.setStretchFactor(0, 1)
        fila.setStretchFactor(1, 1)
        fila.recuperar()
        self.cuerpo.addWidget(fila, 1)

        for tecla, accion in (("Alt+Left", lambda: self.mover_mes(-1)),
                              ("Alt+Right", lambda: self.mover_mes(1)),
                              ("Ctrl+Return", self.cerrar), ("Ctrl+Enter", self.cerrar),
                              ("Ctrl+F", self.cmb_mes.setFocus)):
            atajo = QShortcut(QKeySequence(tecla), self, activated=accion)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)

        anterior = mover_mes(date.today(), -1)
        self.poner_periodo(anterior.year, anterior.month)
        self.recargar()

    # --- periodo -----------------------------------------------------------------
    @property
    def anio(self) -> int:
        return self.spn_anio.value()

    @property
    def mes(self) -> int:
        return self.cmb_mes.currentData()

    def poner_periodo(self, anio: int, mes: int) -> None:
        for w in (self.spn_anio, self.cmb_mes):
            w.blockSignals(True)
        self.spn_anio.setValue(anio)
        self.cmb_mes.setCurrentIndex(mes - 1)
        for w in (self.spn_anio, self.cmb_mes):
            w.blockSignals(False)
        self.actualizar_vista_previa()

    def mover_mes(self, paso: int) -> None:
        nuevo = mover_mes(date(self.anio, self.mes, 1), paso)
        self.poner_periodo(nuevo.year, nuevo.month)

    def al_abrir_desde_menu(self, _opcion: str) -> None:
        self.cmb_mes.setFocus()

    # --- datos -----------------------------------------------------------------------
    def recargar(self) -> None:
        self.cierres = cierres.listar(self.con)
        self.tabla_cierres.setRowCount(len(self.cierres))
        for i, c in enumerate(self.cierres):
            t = c["totales"]
            ventas = t.get("ventas", 0) + t.get("ventas_historicas", 0)
            hecho = datetime.fromisoformat(c["fecha_ejecucion"]).strftime("%d/%m/%Y")
            valores = [_celda(f"{_fecha(c['fecha_inicio'])} al {_fecha(c['fecha_cierre'])}"),
                       _celda(str(t.get("cortes", 0)), True), _celda(formato_mxn(ventas), True),
                       _celda(formato_mxn(t.get("diferencia", 0)), True, t.get("diferencia", 0)),
                       _celda(hecho)]
            for j, item in enumerate(valores):
                item.setToolTip(f"Respaldo previo: {c['ruta_respaldo']}")
                self.tabla_cierres.setItem(i, j, item)
        self.lbl_sin_cierres.setVisible(not self.cierres)
        ultimo = cierres.ultimo_cierre(self.con)
        if ultimo:
            self.lbl_estado.setText(
                f"Último cierre: {ultimo:%d/%m/%Y}. Se puede capturar desde el "
                f"{cierres.primera_fecha_abierta(self.con):%d/%m/%Y}.")
        else:
            self.lbl_estado.setText("Todavía no hay cierres: todas las fechas están abiertas.")
        if self.cierres and not self.tabla_cierres.selectionModel().selectedRows():
            self.tabla_cierres.selectRow(0)
        self._cierre_elegido()
        self.actualizar_vista_previa()

    def _cierre_elegido(self) -> None:
        filas = self.tabla_cierres.selectionModel().selectedRows()
        if not filas:
            self.lbl_detalle.setText("Elija un cierre para ver sus totales por sucursal.")
            self.tabla_detalle.setRowCount(0)
            return
        c = self.cierres[filas[0].row()]
        self.lbl_detalle.setText(f"Del {_fecha(c['fecha_inicio'])} al {_fecha(c['fecha_cierre'])}. "
                                 f"Respaldo previo: {c['ruta_respaldo']}")
        llenar_detalle(self.tabla_detalle, c["sucursales"], c["totales"])

    def actualizar_vista_previa(self) -> cierres.Resumen | None:
        self._error("")
        try:
            r = cierres.validar(self.con, self.anio, self.mes)
        except ValueError as e:
            r = None
            self._error(str(e))
        hasta = cierres.fin_de_mes(self.anio, self.mes)
        if r is None:
            self.lbl_periodo.setText(f"Hasta el {hasta:%d/%m/%Y}")
            self.tabla_previa.setRowCount(0)
            self.lbl_faltantes.hide()
        else:
            self.lbl_periodo.setText(f"Del {r.desde:%d/%m/%Y} al {r.hasta:%d/%m/%Y}")
            llenar_detalle(self.tabla_previa, r.sucursales, r.totales)
            self.lbl_faltantes.setText(
                f"Hay {r.faltantes_por_atender} faltantes por atender en el periodo. Podrá seguir "
                "cambiando su estado después del cierre.")
            self.lbl_faltantes.setVisible(r.faltantes_por_atender > 0)
        self.btn_cerrar.setEnabled(r is not None)
        self.btn_cerrar.setText(f"C&errar hasta el {hasta:%d/%m/%Y}…")
        return r

    def _error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    # --- cierre ------------------------------------------------------------------------
    def pedir_confirmacion_final(self) -> bool:
        """RF-09: el cierre se confirma con la contraseña del contador (RF-01) o, si el programa se
        usa sin contraseña, escribiendo CERRAR, porque no se puede deshacer."""
        if not config.PEDIR_CONTRASENA:
            dialogo = DialogoContrasena(
                "Cierre de ejercicio", f"El cierre no se puede deshacer. {MSG_PALABRA}",
                lambda t: "" if t.strip().upper() == PALABRA_CIERRE else MSG_PALABRA,
                ocultar=False, aceptar="C&errar", parent=self)
            return bool(dialogo.exec())
        if not contrasenas.hay_contrasena(self.con):
            self.mostrar_aviso(MSG_SIN_CONTRASENA)
            return False
        dialogo = DialogoContrasena(
            "Cierre de ejercicio", "Escriba su contraseña para confirmar el cierre.",
            lambda t: "" if contrasenas.verificar_contador(self.con, t) else MSG_CONTRASENA,
            aceptar="C&errar", parent=self)
        return bool(dialogo.exec())

    def cerrar(self) -> cierres.Cierre | None:
        r = self.actualizar_vista_previa()
        if r is None:
            return None
        ventas = r.totales.get("ventas", 0) + r.totales.get("ventas_historicas", 0)
        pregunta = (f"Va a cerrar del {r.desde:%d/%m/%Y} al {r.hasta:%d/%m/%Y}: {r.cortes} cortes, "
                    f"ventas por {formato_mxn(ventas)}.\n\nDespués no se podrán capturar, editar ni "
                    "borrar cortes, gastos ni datos de reportes de esas fechas. Antes se hará un "
                    "respaldo automático.")
        if r.faltantes_por_atender:
            pregunta += f"\n\nQuedan {r.faltantes_por_atender} faltantes por atender en el periodo."
        pregunta += "\n\n¿Continuar? S para seguir; Esc o N para regresar."
        if not self.confirmar(pregunta, si="&Sí, continuar"):
            return None
        if not self.pedir_confirmacion_final():
            return None
        try:
            hecho = cierres.cerrar(
                self.con, self.anio, self.mes,
                lambda: respaldos.crear(self.con, respaldos.carpeta_automatica(self.con), "PREVIO"))
        except ValueError as e:
            self._error(str(e))
            self.mostrar_aviso(str(e))
            return None
        self.recargar()
        self.datos_cambiados.emit()
        self.aviso.emit(f"Periodo cerrado hasta el {r.hasta:%d/%m/%Y}.")
        self.mostrar_resultado(
            f"Cierre realizado del {r.desde:%d/%m/%Y} al {r.hasta:%d/%m/%Y}.\n\n"
            f"Cortes archivados: {r.cortes}\nVentas: {formato_mxn(ventas)}\n"
            f"Diferencia neta: {formato_mxn(r.totales.get('diferencia', 0))}\n\n"
            f"Respaldo previo:\n{hecho.ruta_respaldo}")
        return hecho

    def mostrar_resultado(self, texto: str) -> None:
        QMessageBox.information(self, NOMBRE_APP, texto)
