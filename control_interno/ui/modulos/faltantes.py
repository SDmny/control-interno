"""RF-24 a RF-27: Faltantes de caja.

Al abrir muestra solo las incidencias Por atender del mes en curso (RF-27). Lista con casillas
y selección múltiple (Ctrl/Shift + clic) para cambiar el estado de varias a la vez (RF-26), y
formulario de la incidencia elegida para cambiar su estado y nota (RF-25). Igual que Registro
diario, se puede ver con el formulario al lado o la tabla completa con el formulario en una
ventana emergente (Ctrl+T).
"""
from datetime import date

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from control_interno.informes import exportar_excel
from control_interno.repos import configuracion, empresa, faltantes, sucursales
from control_interno.repos.faltantes import ATENDIDO, ESTADOS, POR_ATENDER, Filtro
from control_interno.servicios.corte import estado
from control_interno.servicios.dinero import formato_mxn
from control_interno.servicios.periodos import quincenas
from control_interno.ui import tema
from control_interno.ui.widgets.combo_sucursal import ComboSucursal
from control_interno.ui.widgets.divisor import Divisor
from control_interno.ui.widgets.rango_fechas import RangoFechas

from .base import Pantalla, etiqueta_error, seccion

COLUMNAS = ["", "Fecha", "Sucursal", "Turno", "Cajero", "Importe", "Tipo", "Estado", "Nota"]
COL_CASILLA, COL_IMPORTE, COL_ESTADO, COL_NOTA = 0, 5, 7, 8
VISTA_LATERAL = {0, 1, 2, 3, 5, 7}
CLAVE_VISTA = "ui_faltantes_vista"
TIPOS = {None: "Faltantes y sobrantes", "faltante": "Solo faltantes", "sobrante": "Solo sobrantes"}


def _tipo(importe: int) -> str:
    return "Faltante" if importe < 0 else "Sobrante"


class Faltantes(Pantalla):
    titulo = "Faltantes de caja"
    requisitos = "RF-24 a RF-27"
    descripcion = "Diferencias de caja por día, sucursal, turno y cajero, con su seguimiento."
    necesita_sucursal = False

    # --- construcción ---------------------------------------------------------
    def construir(self) -> None:
        self.filas: list = []
        self.id_actual: int | None = None
        self.cuerpo.addWidget(self._crear_filtros())
        self.contenido = Divisor(self.con, "faltantes")
        self.contenido.addWidget(self._crear_lista())
        self.marco_form = self._crear_formulario()
        self.contenido.addWidget(self.marco_form)
        self.contenido.setStretchFactor(0, 3)
        self.contenido.setStretchFactor(1, 2)
        self.contenido.recuperar()
        self.cuerpo.addWidget(self.contenido, 1)

        self.dialogo = QDialog(self)
        self.dialogo.setModal(True)
        self.dialogo.setMinimumWidth(420)
        self.dialogo.setWindowTitle("Incidencia")
        capa_dialogo = QVBoxLayout(self.dialogo)
        capa_dialogo.setContentsMargins(0, 0, 0, 0)

        self._crear_atajos()
        self.vista_tabla = False
        self._pintar_boton_vista()
        if self.con is not None and configuracion.leer(self.con, CLAVE_VISTA) == "tabla":
            self.btn_vista.setChecked(True)
        self.al_cambiar_contexto()

    def _crear_filtros(self) -> QFrame:
        marco, capa = seccion()
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.rango = RangoFechas()
        self.rango.cambio.connect(self.consultar)
        fila.addWidget(self.rango)
        self.btn_q1 = QPushButton("&1ª quincena")
        self.btn_q2 = QPushButton("&2ª quincena")
        self.btn_q1.setToolTip("Del 1 al 15 del mes de la fecha inicial (Alt+1)")
        self.btn_q2.setToolTip("Del 16 al fin del mes de la fecha inicial (Alt+2)")
        self.btn_q1.clicked.connect(lambda: self.quincena(0))
        self.btn_q2.clicked.connect(lambda: self.quincena(1))
        self.btn_pendientes = QPushButton("Pendientes del &mes")
        self.btn_pendientes.setToolTip("Vista predeterminada: por atender del mes en curso (Alt+M)")
        self.btn_pendientes.clicked.connect(self.predeterminado)
        for b in (self.btn_q1, self.btn_q2, self.btn_pendientes):
            b.setProperty("secundario", True)
            b.setAutoDefault(False)
            fila.addWidget(b)
        fila.addStretch()
        self.btn_exportar = QPushButton("E&xportar…")
        self.btn_exportar.setToolTip("Exportar a Excel la vista actual (Ctrl+E)")
        self.btn_exportar.setAutoDefault(False)
        self.btn_exportar.clicked.connect(self._exportar_con_dialogo)
        fila.addWidget(self.btn_exportar)
        capa.addLayout(fila)

        fila2 = QHBoxLayout()
        fila2.setSpacing(10)
        lbl_estado = QLabel("Es&tado")
        self.cmb_estado = QComboBox()
        self.cmb_estado.addItem("Por atender", POR_ATENDER)
        self.cmb_estado.addItem("Atendido", ATENDIDO)
        self.cmb_estado.addItem("Todos", None)
        lbl_estado.setBuddy(self.cmb_estado)
        lbl_tipo = QLabel("Ti&po")
        self.cmb_tipo = QComboBox()
        for clave, texto in TIPOS.items():
            self.cmb_tipo.addItem(texto, clave)
        lbl_tipo.setBuddy(self.cmb_tipo)
        self.lbl_sucursal = QLabel("&Sucursal")
        self.cmb_sucursal = ComboSucursal(self.con, "Todas las sucursales")
        self.lbl_sucursal.setBuddy(self.cmb_sucursal)
        for cmb in (self.cmb_estado, self.cmb_tipo, self.cmb_sucursal):
            cmb.currentIndexChanged.connect(lambda _: self.consultar())
        for w in (lbl_estado, self.cmb_estado, lbl_tipo, self.cmb_tipo, self.lbl_sucursal,
                  self.cmb_sucursal):
            fila2.addWidget(w)
        fila2.addStretch()
        capa.addLayout(fila2)
        self.lbl_error = etiqueta_error()
        capa.addWidget(self.lbl_error)
        return marco

    def _crear_lista(self) -> QFrame:
        marco, capa = seccion()
        barra = QHBoxLayout()
        self.btn_atendido = QPushButton("Marcar como atendido")
        self.btn_atendido.setToolTip("Las incidencias marcadas o seleccionadas (Ctrl+M)")
        self.btn_atendido.clicked.connect(lambda: self.marcar(ATENDIDO))
        self.btn_por_atender = QPushButton("Marcar como por atender")
        self.btn_por_atender.setProperty("secundario", True)
        self.btn_por_atender.setToolTip("Las incidencias marcadas o seleccionadas (Ctrl+Shift+M)")
        self.btn_por_atender.clicked.connect(lambda: self.marcar(POR_ATENDER))
        for b in (self.btn_atendido, self.btn_por_atender):
            b.setAutoDefault(False)
            barra.addWidget(b)
        self.lbl_seleccion = QLabel()
        self.lbl_seleccion.setProperty("rol", "subtitulo")
        barra.addWidget(self.lbl_seleccion)
        barra.addStretch()
        self.btn_vista = QPushButton()
        self.btn_vista.setProperty("secundario", True)
        self.btn_vista.setCheckable(True)
        self.btn_vista.setIconSize(QSize(20, 20))
        self.btn_vista.setFixedWidth(44)
        self.btn_vista.setAutoDefault(False)
        self.btn_vista.toggled.connect(self.cambiar_vista)
        barra.addWidget(self.btn_vista)
        capa.addLayout(barra)

        self.lbl_vacio = QLabel()
        self.lbl_vacio.setProperty("rol", "nota")
        self.lbl_vacio.setWordWrap(True)
        self.lbl_vacio.hide()
        capa.addWidget(self.lbl_vacio)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.ExtendedSelection)  # Ctrl/Shift + clic
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.verticalHeader().hide()
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabla.itemSelectionChanged.connect(self._seleccion_cambiada)
        self.tabla.itemChanged.connect(lambda _: self._contar_seleccion())
        self.tabla.cellDoubleClicked.connect(self._doble_clic)
        capa.addWidget(self.tabla, 1)
        self.lbl_resumen = QLabel()
        self.lbl_resumen.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_resumen)
        self._columnas_visibles()
        return marco

    def _crear_formulario(self) -> QFrame:
        marco, capa = seccion()
        marco.setMinimumWidth(320)
        self.lbl_form = QLabel("Incidencia")
        self.lbl_form.setProperty("rol", "titulo_seccion")
        capa.addWidget(self.lbl_form)
        datos = QFormLayout()
        datos.setVerticalSpacing(8)
        self.lbl_fecha = QLabel()
        self.lbl_origen = QLabel()
        self.lbl_cajero = QLabel()
        self.lbl_importe = QLabel()
        self.lbl_importe.setProperty("rol", "cifra")
        datos.addRow("Fecha", self.lbl_fecha)
        datos.addRow("Sucursal y turno", self.lbl_origen)
        datos.addRow("Cajero", self.lbl_cajero)
        datos.addRow("Importe", self.lbl_importe)
        self.cmb_estado_form = QComboBox()
        for clave, texto in ESTADOS.items():
            self.cmb_estado_form.addItem(texto, clave)
        datos.addRow("Estado", self.cmb_estado_form)
        self.txt_nota = QLineEdit()
        self.txt_nota.setPlaceholderText("Ej. se descontó en nómina, se repuso…")
        self.txt_nota.returnPressed.connect(self.guardar)  # Enter en el último campo guarda
        datos.addRow("Nota", self.txt_nota)
        capa.addLayout(datos)
        self.lbl_error_form = etiqueta_error()
        capa.addWidget(self.lbl_error_form)
        botones = QHBoxLayout()
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.setToolTip("Guardar (Ctrl+S)")
        self.btn_guardar.clicked.connect(self.guardar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setProperty("secundario", True)
        self.btn_cancelar.setToolTip("Cancelar (Esc)")
        self.btn_cancelar.clicked.connect(self._cancelar)
        self.btn_corte = QPushButton("Ver el corte")
        self.btn_corte.setProperty("secundario", True)
        self.btn_corte.setToolTip("Abrir el corte en Registro diario (Ctrl+O)")
        self.btn_corte.clicked.connect(self.ver_corte)
        for b in (self.btn_guardar, self.btn_cancelar):
            b.setAutoDefault(False)
            botones.addWidget(b)
        botones.addStretch()
        self.btn_corte.setAutoDefault(False)
        botones.addWidget(self.btn_corte)
        capa.addLayout(botones)
        self.lbl_sin_eleccion = QLabel("Elija una incidencia de la lista.")
        self.lbl_sin_eleccion.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_sin_eleccion)
        capa.addStretch()
        return marco

    def _crear_atajos(self) -> None:
        """Teclado (ver docs/proceso-desarrollo.md y RF-36)."""
        atajos = [("Ctrl+E", self._exportar_con_dialogo), ("Ctrl+F", self.enfocar_filtros),
                  ("Ctrl+T", self.btn_vista.toggle), ("Ctrl+M", lambda: self.marcar(ATENDIDO)),
                  ("Ctrl+Shift+M", lambda: self.marcar(POR_ATENDER)),
                  ("Ctrl+S", self.guardar), ("Ctrl+O", self.ver_corte),
                  ("Alt+Left", lambda: self.rango.mover_mes(-1)),
                  ("Alt+Right", lambda: self.rango.mover_mes(1))]
        for tecla, accion in atajos:
            a = QShortcut(QKeySequence(tecla), self, activated=accion)
            a.setContext(Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence("Ctrl+S"), self.dialogo, activated=self.guardar)
        QShortcut(QKeySequence("Ctrl+O"), self.dialogo, activated=self.ver_corte)
        self.dialogo.finished.connect(lambda _: self._regresar_a_tabla())
        esc = QShortcut(QKeySequence("Esc"), self.marco_form, activated=self._cancelar)
        esc.setContext(Qt.WidgetWithChildrenShortcut)
        for tecla, accion in (("Return", self._abrir_actual), ("Enter", self._abrir_actual),
                              ("F2", self._abrir_actual), ("Space", self.alternar_casillas)):
            a = QShortcut(QKeySequence(tecla), self.tabla, activated=accion)
            a.setContext(Qt.WidgetShortcut)

    # --- contexto y consulta --------------------------------------------------
    def al_cambiar_contexto(self) -> None:
        if not hasattr(self, "contenido") or self.con is None:
            return
        for w in (self.lbl_sucursal, self.cmb_sucursal):
            w.setVisible(self.contexto is None)
        self.predeterminado()

    def recargar(self) -> None:
        if not hasattr(self, "contenido") or self.con is None:
            return
        self.cmb_sucursal.recargar()
        self.consultar()

    def predeterminado(self) -> None:
        """RF-27: Por atender del mes en curso."""
        f = faltantes.filtro_predeterminado()
        self.rango.poner(f.desde, f.hasta)
        for cmb, valor in ((self.cmb_estado, POR_ATENDER), (self.cmb_tipo, None)):
            cmb.blockSignals(True)
            cmb.setCurrentIndex(cmb.findData(valor))
            cmb.blockSignals(False)
        self.cmb_sucursal.elegir(None, avisar=False)
        self.consultar()

    def quincena(self, cual: int) -> None:
        desde = self.rango.valores()[0]
        self.rango.poner(*quincenas(desde.year, desde.month)[cual])
        self.consultar()

    def filtro_actual(self) -> Filtro:
        desde, hasta = self.rango.valores()
        id_sucursal = self.contexto if self.contexto is not None else self.cmb_sucursal.id_sucursal()
        return Filtro(desde, hasta, id_sucursal, self.cmb_estado.currentData(),
                      self.cmb_tipo.currentData())

    def consultar(self) -> None:
        f = self.filtro_actual()
        try:
            self.filas = faltantes.listar(self.con, f)
        except ValueError as e:
            self.filas = []
            self._mostrar_error(str(e))
            self._pintar_tabla()
            self.lbl_vacio.hide()
            self.lbl_resumen.setText("")
            return
        self._mostrar_error("")
        self._pintar_tabla()
        self.lbl_vacio.setText(faltantes.mensaje_vacio(f))
        self.lbl_vacio.setVisible(not self.filas)
        r = faltantes.resumen(self.filas)
        n = r["incidencias"]
        self.lbl_resumen.setText(
            f"{n} incidencia{'s' if n != 1 else ''} · Faltantes {formato_mxn(r['faltante'])} · "
            f"Sobrantes {formato_mxn(r['sobrante'])} · Neto {formato_mxn(r['neto'])}")

    def _pintar_tabla(self) -> None:
        anterior = self.id_actual
        self.tabla.blockSignals(True)
        self.tabla.clearSelection()
        self.tabla.setRowCount(len(self.filas))
        for r, f in enumerate(self.filas):
            casilla = QTableWidgetItem()
            casilla.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            casilla.setCheckState(Qt.Unchecked)
            casilla.setData(Qt.UserRole, f["id_faltante"])
            self.tabla.setItem(r, 0, casilla)
            valores = [date.fromisoformat(f["fecha"]).strftime("%d/%m/%Y"), f["sucursal"], f["turno"],
                       f["cajero"] or "—", formato_mxn(f["importe"]), _tipo(f["importe"]),
                       ESTADOS[f["estado"]], f["nota"] or ""]
            for c, valor in enumerate(valores, start=1):
                item = QTableWidgetItem(valor)
                item.setData(Qt.UserRole, f["id_faltante"])
                if c == COL_IMPORTE:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    item.setForeground(QColor(tema.COLORES[estado(f["importe"]).value]))
                self.tabla.setItem(r, c, item)
        self.tabla.blockSignals(False)
        self.id_actual = None
        if anterior is not None and self._fila_de(anterior) is not None:
            self.tabla.selectRow(self._fila_de(anterior))
        else:
            self._mostrar_incidencia(None)
        self._contar_seleccion()

    def _fila_de(self, id_faltante: int) -> int | None:
        for r in range(self.tabla.rowCount()):
            if self.tabla.item(r, 0).data(Qt.UserRole) == id_faltante:
                return r
        return None

    # --- selección y cambio masivo (RF-26) --------------------------------------
    def marcadas(self) -> list[int]:
        """Las de casilla marcada; si no hay ninguna, las filas seleccionadas."""
        con_casilla = [self.tabla.item(r, 0).data(Qt.UserRole) for r in range(self.tabla.rowCount())
                       if self.tabla.item(r, 0).checkState() == Qt.Checked]
        if con_casilla:
            return con_casilla
        return [self.tabla.item(i.row(), 0).data(Qt.UserRole)
                for i in sorted(self.tabla.selectionModel().selectedRows(), key=lambda i: i.row())]

    def alternar_casillas(self) -> None:
        """Espacio: marca o desmarca las casillas de las filas seleccionadas."""
        filas = [i.row() for i in self.tabla.selectionModel().selectedRows()]
        if not filas:
            return
        marcar = any(self.tabla.item(r, 0).checkState() != Qt.Checked for r in filas)
        for r in filas:
            self.tabla.item(r, 0).setCheckState(Qt.Checked if marcar else Qt.Unchecked)

    def _contar_seleccion(self) -> None:
        n = len(self.marcadas())
        self.lbl_seleccion.setText(f"{n} elegida{'s' if n != 1 else ''}" if n else "")
        for b in (self.btn_atendido, self.btn_por_atender):
            b.setEnabled(n > 0)

    def marcar(self, nuevo: str) -> int:
        """Cambia el estado de las elegidas en una transacción, tras confirmar cuántas son."""
        ids = self.marcadas()
        if not ids:
            return 0
        texto = ESTADOS[nuevo]
        n = len(ids)
        pregunta = (f"¿Marcar {n} incidencia{'s' if n != 1 else ''} como {texto}?\n\n"
                    "Enter o S para confirmar; Esc o N para regresar.")
        if not self.confirmar(pregunta, si="&Sí, marcar", si_por_defecto=True):
            return 0
        try:
            cambiadas = faltantes.cambiar_estado(self.con, ids, nuevo)
        except ValueError as e:
            self.mostrar_aviso(str(e))
            return 0
        self.aviso.emit(f"Se actualizaron {cambiadas} incidencia{'s' if cambiadas != 1 else ''}.")
        self.datos_cambiados.emit()
        self.consultar()
        self.tabla.setFocus()
        return cambiadas

    # --- formulario (RF-25) ---------------------------------------------------
    def _seleccion_cambiada(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        self._mostrar_incidencia(self.tabla.item(filas[0].row(), 0).data(Qt.UserRole)
                                 if len(filas) == 1 else None)
        self._contar_seleccion()

    def _mostrar_incidencia(self, id_faltante: int | None) -> None:
        f = faltantes.obtener(self.con, id_faltante) if id_faltante is not None else None
        self.id_actual = f["id_faltante"] if f else None
        for w in (self.cmb_estado_form, self.txt_nota, self.btn_guardar, self.btn_cancelar,
                  self.btn_corte):
            w.setEnabled(f is not None)
        self.lbl_sin_eleccion.setVisible(f is None)
        self._mostrar_error_form("")
        if f is None:
            for lbl in (self.lbl_fecha, self.lbl_origen, self.lbl_cajero, self.lbl_importe):
                lbl.setText("—")
            self.lbl_form.setText("Incidencia")
            self.txt_nota.clear()
            self._pintar_estado(self.lbl_importe, "")
            return
        self.lbl_form.setText(_tipo(f["importe"]))
        self.lbl_fecha.setText(date.fromisoformat(f["fecha"]).strftime("%d/%m/%Y"))
        self.lbl_origen.setText(f"{f['sucursal']} · {f['turno']}")
        self.lbl_cajero.setText(f["cajero"] or "—")
        self.lbl_importe.setText(formato_mxn(f["importe"]))
        self._pintar_estado(self.lbl_importe, estado(f["importe"]).value)
        self.cmb_estado_form.setCurrentIndex(self.cmb_estado_form.findData(f["estado"]))
        self.txt_nota.setText(f["nota"] or "")

    def guardar(self) -> None:
        if self.id_actual is None:
            return
        try:
            faltantes.actualizar(self.con, self.id_actual, self.cmb_estado_form.currentData(),
                                 self.txt_nota.text())
        except ValueError as e:
            self._mostrar_error_form(str(e))
            return
        self.aviso.emit("Incidencia actualizada.")
        self.dialogo.accept()
        self.datos_cambiados.emit()
        self.consultar()
        self.tabla.setFocus()

    def _cancelar(self) -> None:
        self.dialogo.reject()
        self._mostrar_incidencia(self.id_actual)

    def ver_corte(self) -> None:
        if self.id_actual is None:
            return
        f = faltantes.obtener(self.con, self.id_actual)
        self.dialogo.reject()
        self.abrir_corte.emit(f["id_registro"])

    # --- vistas y teclado -----------------------------------------------------
    def cambiar_vista(self, tabla: bool) -> None:
        self.vista_tabla = tabla
        self._pintar_boton_vista()
        if tabla:
            self.dialogo.layout().addWidget(self.marco_form)
        else:
            self.dialogo.reject()
            self.contenido.insertWidget(1, self.marco_form)
            self.contenido.recuperar()
        self.marco_form.show()
        self._columnas_visibles()
        self.tabla.setFocus()
        if self.con is not None:
            configuracion.escribir(self.con, CLAVE_VISTA, "tabla" if tabla else "lateral")

    def _pintar_boton_vista(self) -> None:
        self.btn_vista.setIcon(tema.icono_vista(not self.vista_tabla))
        self.btn_vista.setToolTip(("Ver formulario al lado" if self.vista_tabla
                                   else "Ver tabla completa") + " (Ctrl+T)")

    def _columnas_visibles(self) -> None:
        tabla = getattr(self, "vista_tabla", False)
        for c in range(len(COLUMNAS)):
            self.tabla.setColumnHidden(c, not tabla and c not in VISTA_LATERAL)
        self.tabla.horizontalHeader().setSectionResizeMode(
            COL_NOTA if tabla else 2, QHeaderView.Stretch)
        self.tabla.horizontalHeader().setSectionResizeMode(
            2 if tabla else COL_NOTA, QHeaderView.ResizeToContents)

    def enfocar_filtros(self) -> None:
        self.rango.desde.setFocus(Qt.ShortcutFocusReason)

    def _abrir_actual(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if filas:
            self._doble_clic(filas[0].row(), COL_ESTADO)

    def _doble_clic(self, fila: int, columna: int = COL_ESTADO) -> None:
        """Abre la incidencia con el cursor en la nota (si se hizo doble clic ahí) o en el estado."""
        self.tabla.selectRow(fila)
        self._mostrar_incidencia(self.tabla.item(fila, 0).data(Qt.UserRole))
        if self.vista_tabla:
            self.dialogo.setWindowTitle(self.lbl_form.text())
            self.dialogo.open()
        campo = self.txt_nota if columna == COL_NOTA else self.cmb_estado_form
        campo.setFocus(Qt.TabFocusReason)
        QTimer.singleShot(0, lambda: campo.setFocus(Qt.TabFocusReason))

    def _regresar_a_tabla(self) -> None:
        self.window().activateWindow()
        self.tabla.setFocus()

    # --- exportar -------------------------------------------------------------
    def exportar(self, ruta: str) -> str:
        columnas = ["Fecha", "Sucursal", "Turno", "Cajero", "Importe", "Tipo", "Estado", "Nota"]
        filas = [[date.fromisoformat(f["fecha"]), f["sucursal"], f["turno"], f["cajero"] or "",
                  f["importe"], _tipo(f["importe"]), ESTADOS[f["estado"]], f["nota"] or ""]
                 for f in self.filas]
        r = faltantes.resumen(self.filas)
        f = self.filtro_actual()
        sucursal = (sucursales.obtener(self.con, f.id_sucursal)["nombre"]
                    if f.id_sucursal is not None else "Todas las sucursales")
        subtitulo = (f"Faltantes de caja del {f.desde:%d/%m/%Y} al {f.hasta:%d/%m/%Y} · {sucursal} · "
                     f"{self.cmb_estado.currentText()} · {self.cmb_tipo.currentText()}")
        datos = empresa.obtener(self.con)
        exportar_excel.exportar_vista(datos["nombre"] if datos else "Control Interno", subtitulo,
                                      columnas, filas, ruta,
                                      ["Neto", "", "", "", r["neto"], "", "", ""], {4})
        self.aviso.emit(f"Vista exportada a {ruta}")
        return ruta

    def _exportar_con_dialogo(self) -> None:
        f = self.filtro_actual()
        ruta = self.pedir_ruta_excel("Exportar faltantes de caja",
                                     f"Faltantes {f.desde:%d-%m-%Y} a {f.hasta:%d-%m-%Y}.xlsx")
        if ruta:
            self.exportar(ruta)

    # --- apoyo ----------------------------------------------------------------
    def _pintar_estado(self, lbl: QLabel, valor: str) -> None:
        lbl.setProperty("estado", valor)
        lbl.style().unpolish(lbl)
        lbl.style().polish(lbl)

    def _mostrar_error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    def _mostrar_error_form(self, texto: str) -> None:
        self.lbl_error_form.setText(texto)
        self.lbl_error_form.setVisible(bool(texto))
