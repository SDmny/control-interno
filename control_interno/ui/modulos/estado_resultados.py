"""RF-28 y RF-29: Estado de resultados mensual.

Solo en la vista Empresa. Una fila por sucursal con ventas, costo de mercancía, gastos de
operación, utilidad neta y porcentaje, en el formato del Informe Financiero. Ventas y utilidad
llegan calculadas; si el contador las cambia, el programa confirma y las marca como manuales
(fondo turquesa claro). Igual que Registro diario, se ve con el formulario al lado o la tabla
completa con el formulario en una ventana emergente (Ctrl+T).
"""
from datetime import date
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from control_interno.informes import informe_financiero
from control_interno.informes.informe_financiero import MESES
from control_interno.repos import configuracion, corte_mes, resultados
from control_interno.repos.resultados import DatosMes
from control_interno.servicios.dinero import formato_mxn
from control_interno.servicios.resultados import porcentaje
from control_interno.ui import tema
from control_interno.ui.widgets.campo_importe import CampoImporte
from control_interno.ui.widgets.divisor import Divisor

from .base import Pantalla, etiqueta_error, seccion

COLUMNAS = ["Sucursal", "Ventas", "Costo de mercancía", "Gastos de operación", "Utilidad neta", "%"]
COL_VENTAS, COL_COSTO, COL_GASTOS, COL_UTILIDAD, COL_PCT = 1, 2, 3, 4, 5
VISTA_LATERAL = {0, 1, 4, 5}
CLAVE_VISTA = "ui_resultados_vista"
MSG_ALTERADO = ("Ha alterado un valor calculado automáticamente. "
                "¿Desea conservar la cifra manual introducida?")
MSG_ANTERIOR_GASTOS = "Está modificando los gastos de un mes anterior. ¿Confirma esta acción?"
MSG_ANTERIOR = "Está modificando datos de un mes anterior. ¿Confirma esta acción?"
FILTRO_WORD = "Documentos de Word (*.docx)"


class EstadoResultados(Pantalla):
    titulo = "Estado de resultados"
    requisitos = "RF-28 y RF-29"
    descripcion = "Ventas, costo, gastos y utilidad de cada sucursal en el mes, listos para el informe."
    necesita_sucursal = False

    # --- construcción ---------------------------------------------------------
    def construir(self) -> None:
        self.filas: list[dict] = []
        self.id_actual: int | None = None
        self.manual = {"ventas": None, "utilidad": None}  # cifra manual confirmada (centavos) o None
        self._preguntando = False
        self._actualizando = False

        self.lbl_solo_empresa = QLabel(resultados.MSG_SOLO_EMPRESA)
        self.lbl_solo_empresa.setProperty("rol", "nota")
        self.lbl_solo_empresa.setWordWrap(True)
        self.cuerpo.addWidget(self.lbl_solo_empresa)

        self.panel = QFrame()
        capa = QVBoxLayout(self.panel)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(14)
        capa.addWidget(self._crear_filtros())
        self.contenido = Divisor(self.con, "resultados")
        self.contenido.addWidget(self._crear_lista())
        self.marco_form = self._crear_formulario()
        # El formulario se desplaza en ventanas bajas (1366 × 768) en vez de agrandarlas.
        self.area_form = QScrollArea()
        self.area_form.setWidgetResizable(True)
        self.area_form.setFrameShape(QFrame.NoFrame)
        self.area_form.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area_form.setFocusPolicy(Qt.NoFocus)
        self.area_form.setMinimumWidth(336)
        self.area_form.setWidget(self.marco_form)
        self.contenido.addWidget(self.area_form)
        self.contenido.setStretchFactor(0, 3)
        self.contenido.setStretchFactor(1, 2)
        self.contenido.recuperar()
        capa.addWidget(self.contenido, 1)
        self.cuerpo.addWidget(self.panel, 1)

        self.dialogo = QDialog(self)
        self.dialogo.setModal(True)
        self.dialogo.setMinimumWidth(420)
        self.dialogo.setWindowTitle("Estado de resultados de la sucursal")
        capa_dialogo = QVBoxLayout(self.dialogo)
        capa_dialogo.setContentsMargins(0, 0, 0, 0)

        self._crear_atajos()
        self.vista_tabla = False
        self._pintar_boton_vista()
        if self.con is not None and configuracion.leer(self.con, CLAVE_VISTA) == "tabla":
            self.btn_vista.setChecked(True)
        self._poner_periodo_inicial()
        self.al_cambiar_contexto()

    def _crear_filtros(self) -> QFrame:
        marco, capa = seccion()
        fila = QHBoxLayout()
        fila.setSpacing(10)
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
        self.spn_anio = QSpinBox()
        self.spn_anio.setRange(2000, 2100)
        self.cmb_mes.setToolTip("Mes del estado de resultados (Ctrl+F)")
        lbl_mes = QLabel("&Mes")
        lbl_mes.setBuddy(self.cmb_mes)
        lbl_anio = QLabel("A&ño")
        lbl_anio.setBuddy(self.spn_anio)
        for w in (lbl_mes, self.btn_anterior, self.cmb_mes, lbl_anio, self.spn_anio, self.btn_siguiente):
            fila.addWidget(w)
        fila.addStretch()
        self.btn_generar = QPushButton("&Generar documento…")
        self.btn_generar.setToolTip("Guardar el estado de resultados en Word (Ctrl+G o Ctrl+P)")
        self.btn_generar.setAutoDefault(False)
        self.btn_generar.clicked.connect(self._generar_con_dialogo)
        fila.addWidget(self.btn_generar)
        capa.addLayout(fila)
        self.lbl_estado = QLabel()
        self.lbl_estado.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_estado)
        self.cmb_mes.currentIndexChanged.connect(lambda _: self.consultar())
        self.spn_anio.valueChanged.connect(lambda _: self.consultar())
        return marco

    def _crear_lista(self) -> QFrame:
        marco, capa = seccion()
        barra = QHBoxLayout()
        self.lbl_ayuda = QLabel("Doble clic en una celda para capturarla. Fondo turquesa = cifra manual.")
        self.lbl_ayuda.setProperty("rol", "subtitulo")
        barra.addWidget(self.lbl_ayuda)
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

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.verticalHeader().hide()
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setStretchLastSection(False)
        self.tabla.itemSelectionChanged.connect(self._seleccion_cambiada)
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
        self.lbl_form = QLabel("Sucursal")
        self.lbl_form.setProperty("rol", "titulo_seccion")
        capa.addWidget(self.lbl_form)
        datos = QFormLayout()
        datos.setVerticalSpacing(8)
        self.txt_ventas = CampoImporte()
        self.txt_costo = CampoImporte()
        self.txt_gastos = CampoImporte()
        self.txt_utilidad = CampoImporte(negativos=True)
        self.lbl_calc_ventas = QLabel()
        self.lbl_calc_utilidad = QLabel()
        for lbl in (self.lbl_calc_ventas, self.lbl_calc_utilidad):
            lbl.setProperty("rol", "subtitulo")
            lbl.setWordWrap(True)
        self.lbl_porcentaje = QLabel()
        self.lbl_porcentaje.setProperty("rol", "cifra")
        datos.addRow("&Ventas", self.txt_ventas)
        datos.addRow("", self.lbl_calc_ventas)
        datos.addRow("&Costo de mercancía", self.txt_costo)
        datos.addRow("&Gastos de operación", self.txt_gastos)
        datos.addRow("&Utilidad neta", self.txt_utilidad)
        datos.addRow("", self.lbl_calc_utilidad)
        datos.addRow("% sobre ventas", self.lbl_porcentaje)
        capa.addLayout(datos)
        self.campos = [self.txt_ventas, self.txt_costo, self.txt_gastos, self.txt_utilidad]
        for i, campo in enumerate(self.campos):
            campo.cambio.connect(self._recalcular)
            if i < len(self.campos) - 1:  # Enter pasa al siguiente campo, como en Excel
                campo.returnPressed.connect(lambda c=campo: self._siguiente_campo(c))
            else:
                campo.returnPressed.connect(self.guardar)
        self.txt_ventas.editingFinished.connect(lambda: self._al_salir("ventas"))
        self.txt_utilidad.editingFinished.connect(lambda: self._al_salir("utilidad"))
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
        self.btn_restaurar = QPushButton("Restaurar")
        self.btn_restaurar.setProperty("secundario", True)
        self.btn_restaurar.setToolTip("Volver a las cifras calculadas de ventas y utilidad (Ctrl+R)")
        self.btn_restaurar.clicked.connect(self.restaurar_calculadas)
        for b in (self.btn_guardar, self.btn_cancelar, self.btn_restaurar):
            b.setAutoDefault(False)
            botones.addWidget(b)
        botones.addStretch()
        capa.addLayout(botones)
        self.lbl_sin_eleccion = QLabel("Elija una sucursal de la lista.")
        self.lbl_sin_eleccion.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_sin_eleccion)
        capa.addStretch()
        return marco

    def _crear_atajos(self) -> None:
        atajos = [("Ctrl+G", self._generar_con_dialogo), ("Ctrl+P", self._generar_con_dialogo),
                  ("Ctrl+F", self.enfocar_filtros),
                  ("Ctrl+T", self.btn_vista.toggle), ("Ctrl+S", self.guardar),
                  ("Ctrl+R", self.restaurar_calculadas),
                  ("Alt+Left", lambda: self.mover_mes(-1)), ("Alt+Right", lambda: self.mover_mes(1))]
        for tecla, accion in atajos:
            a = QShortcut(QKeySequence(tecla), self, activated=accion)
            a.setContext(Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence("Ctrl+S"), self.dialogo, activated=self.guardar)
        QShortcut(QKeySequence("Ctrl+R"), self.dialogo, activated=self.restaurar_calculadas)
        self.dialogo.finished.connect(lambda _: self._regresar_a_tabla())
        esc = QShortcut(QKeySequence("Esc"), self.marco_form, activated=self._cancelar)
        esc.setContext(Qt.WidgetWithChildrenShortcut)
        for tecla in ("Return", "Enter", "F2"):
            a = QShortcut(QKeySequence(tecla), self.tabla, activated=self._abrir_actual)
            a.setContext(Qt.WidgetShortcut)

    # --- periodo y contexto -----------------------------------------------------
    def _poner_periodo_inicial(self) -> None:
        """Abre en el último mes con cortes (el que se va a informar); sin cortes, el mes actual."""
        dia = (corte_mes.ultimo_dia(self.con, None) if self.con is not None else None) or date.today()
        self.poner_periodo(dia.year, dia.month)

    def poner_periodo(self, anio: int, mes: int) -> None:
        for w in (self.spn_anio, self.cmb_mes):
            w.blockSignals(True)
        self.spn_anio.setValue(anio)
        self.cmb_mes.setCurrentIndex(mes - 1)
        for w in (self.spn_anio, self.cmb_mes):
            w.blockSignals(False)

    @property
    def anio(self) -> int:
        return self.spn_anio.value()

    @property
    def mes(self) -> int:
        return self.cmb_mes.currentData()

    def mover_mes(self, paso: int) -> None:
        total = self.anio * 12 + self.mes - 1 + paso
        self.poner_periodo(total // 12, total % 12 + 1)
        self.consultar()

    def al_cambiar_contexto(self) -> None:
        if not hasattr(self, "panel") or self.con is None:
            return
        empresa_ = self.contexto is None
        self.panel.setVisible(empresa_)
        self.lbl_solo_empresa.setVisible(not empresa_)
        self.btn_generar.setEnabled(empresa_)
        if empresa_:
            self.consultar()

    def recargar(self) -> None:
        if hasattr(self, "panel") and self.con is not None and self.contexto is None:
            self.consultar()

    # --- consulta ---------------------------------------------------------------
    def consultar(self) -> None:
        actual = self.id_actual
        self.filas = resultados.estado_del_mes(self.con, self.anio, self.mes)
        self._pintar_tabla()
        fila = self._fila_de(actual)
        if fila is not None:
            self.tabla.selectRow(fila)
        self._mostrar_sucursal(actual if fila is not None else None)  # releer lo guardado

    def _pintar_tabla(self) -> None:
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(self.filas) + 1)
        manual = QBrush(QColor(tema.COLORES["turquesa_claro"]))
        tot = {"ventas": 0, "costo": 0, "gastos": 0, "utilidad": 0}
        for r, f in enumerate(self.filas):
            pct = porcentaje(f["utilidad"], f["ventas"]) if f["utilidad"] is not None else None
            textos = [f["sucursal"], formato_mxn(f["ventas"]), _opc(f["costo"]), _opc(f["gastos"]),
                      _opc(f["utilidad"]), "" if pct is None else f"{pct:.2f} %"]
            for c, texto in enumerate(textos):
                item = QTableWidgetItem(texto)
                if c > 0:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 0:
                    item.setData(Qt.UserRole, f["id_sucursal"])
                if (c == COL_VENTAS and f["ventas_manual"]) or (c == COL_UTILIDAD and f["utilidad_manual"]):
                    item.setBackground(manual)
                    item.setToolTip("Cifra manual (el programa calculó otra)")
                if c == COL_UTILIDAD and f["utilidad"] is not None and f["utilidad"] < 0:
                    item.setForeground(QBrush(QColor(tema.COLORES["faltante"])))
                self.tabla.setItem(r, c, item)
            for k, campo in (("ventas", "ventas"), ("costo", "costo"), ("gastos", "gastos"),
                             ("utilidad", "utilidad")):
                tot[k] += f[campo] or 0
        pct_total = porcentaje(tot["utilidad"], tot["ventas"])
        fila_total = ["Total", formato_mxn(tot["ventas"]), formato_mxn(tot["costo"]),
                      formato_mxn(tot["gastos"]), formato_mxn(tot["utilidad"]),
                      "" if pct_total is None else f"{pct_total:.2f} %"]
        r = len(self.filas)
        for c, texto in enumerate(fila_total):
            item = QTableWidgetItem(texto)
            item.setFlags(Qt.ItemIsEnabled)  # el total no se selecciona ni se edita
            fuente = item.font()
            fuente.setBold(True)
            item.setFont(fuente)
            item.setBackground(QBrush(QColor(tema.COLORES["fondo_suave"])))
            if c > 0:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabla.setItem(r, c, item)
        self.tabla.blockSignals(False)
        faltan = self.faltantes_por_capturar()
        confirmadas = sum(1 for f in self.filas if f["confirmado"])
        self.lbl_resumen.setText(f"{confirmadas} de {len(self.filas)} sucursales confirmadas")
        self.lbl_estado.setText(
            f"{MESES[self.mes - 1].capitalize()} {self.anio}: "
            + (f"falta capturar costo y gastos de {', '.join(faltan)}." if faltan
               else "todas las sucursales con ventas tienen su resultado."))
        if not self.filas:
            self.lbl_estado.setText("Primero agregue sucursales en Catálogos › Sucursales.")

    def faltantes_por_capturar(self) -> list[str]:
        return [f["sucursal"] for f in self.filas if f["ventas"] and f["utilidad"] is None]

    def _fila_de(self, id_sucursal: int | None) -> int | None:
        for r in range(len(self.filas)):
            if self.tabla.item(r, 0).data(Qt.UserRole) == id_sucursal:
                return r
        return None

    # --- formulario -------------------------------------------------------------
    def _seleccion_cambiada(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if filas and filas[0].row() < len(self.filas):
            self._mostrar_sucursal(self.tabla.item(filas[0].row(), 0).data(Qt.UserRole))
        elif not filas:
            self._mostrar_sucursal(None)

    def _fila_actual(self) -> dict | None:
        return next((f for f in self.filas if f["id_sucursal"] == self.id_actual), None)

    def _mostrar_sucursal(self, id_sucursal: int | None) -> None:
        self.id_actual = id_sucursal
        f = self._fila_actual()
        hay = f is not None
        for w in (*self.campos, self.btn_guardar, self.btn_cancelar, self.btn_restaurar):
            w.setEnabled(hay)
        self.lbl_sin_eleccion.setVisible(not hay)
        self._mostrar_error_form("")
        self._actualizando = True
        self.manual = {"ventas": None, "utilidad": None}
        if hay:
            self.lbl_form.setText(f"{f['sucursal']} · {MESES[self.mes - 1].capitalize()} {self.anio}")
            self.txt_costo.poner(f["costo"] or 0)
            self.txt_gastos.poner(f["gastos"] or 0)
            self.txt_ventas.poner(f["ventas"])
            if f["utilidad_manual"]:
                self.txt_utilidad.poner(f["utilidad"])
            if f["ventas_manual"]:
                self.manual["ventas"] = f["ventas"]
            if f["utilidad_manual"]:
                self.manual["utilidad"] = f["utilidad"]
        else:
            self.lbl_form.setText("Sucursal")
            for c in self.campos:
                c.clear()
        self._actualizando = False
        self._recalcular(None)

    def _ventas_calculadas(self) -> int:
        f = self._fila_actual()
        return f["ventas_calculadas"] if f else 0

    def _ventas_vigentes(self) -> int:
        """Lo que dice la casilla de ventas (la calculada, o la que el contador escribió)."""
        return self.txt_ventas.valor() if self.txt_ventas.es_valido() else self._ventas_calculadas()

    def _recalcular(self, origen=None) -> None:
        """Ventas y utilidad se recalculan al escribir, salvo que haya una cifra manual."""
        if self._actualizando or self._fila_actual() is None:
            return
        origen = origen or self.sender()
        self._actualizando = True
        try:
            if self.manual["ventas"] is None and origen is not self.txt_ventas:
                self.txt_ventas.poner(self._ventas_calculadas())
            ventas = self._ventas_vigentes()
            calculada = ventas - (_valor(self.txt_costo) or 0) - (_valor(self.txt_gastos) or 0)
            if self.manual["utilidad"] is None and origen is not self.txt_utilidad:
                self.txt_utilidad.poner(calculada)
            utilidad = self.manual["utilidad"] if self.manual["utilidad"] is not None else calculada
            self.lbl_calc_ventas.setText("De los cortes: " + formato_mxn(self._ventas_calculadas()))
            self.lbl_calc_utilidad.setText("Calculada: " + formato_mxn(calculada))
            pct = porcentaje(utilidad, ventas)
            self.lbl_porcentaje.setText("" if pct is None else f"{pct:.2f} %")
            for campo, clave in ((self.txt_ventas, "ventas"), (self.txt_utilidad, "utilidad")):
                es_manual = self.manual[clave] is not None
                if campo.property("manual") != es_manual:
                    campo.setProperty("manual", es_manual)
                    campo.style().unpolish(campo)
                    campo.style().polish(campo)
        finally:
            self._actualizando = False

    def _al_salir(self, clave: str) -> None:
        """RF-29: al salir de una casilla calculada que se alteró, pregunta si se conserva."""
        if self._actualizando or self._preguntando or self._fila_actual() is None:
            return
        campo = self.txt_ventas if clave == "ventas" else self.txt_utilidad
        if not campo.es_valido():
            return
        nuevo = campo.valor()
        if nuevo == self._calculada(clave):
            self.manual[clave] = None
        elif nuevo != self.manual[clave]:
            self._preguntando = True
            try:
                conserva = self.confirmar(MSG_ALTERADO, si="&Sí, conservar")
            finally:
                self._preguntando = False
            self.manual[clave] = nuevo if conserva else None  # cancelar restaura la calculada
        self._recalcular(None)
        if self.manual[clave] is None:
            campo.poner(self._calculada(clave))

    def _calculada(self, clave: str) -> int:
        if clave == "ventas":
            return self._ventas_calculadas()
        return self._ventas_vigentes() - (_valor(self.txt_costo) or 0) - (_valor(self.txt_gastos) or 0)

    def restaurar_calculadas(self) -> None:
        if self._fila_actual() is None:
            return
        self.manual = {"ventas": None, "utilidad": None}
        self._recalcular(None)
        self.txt_ventas.poner(self._ventas_calculadas())
        self._recalcular(None)

    def _siguiente_campo(self, campo) -> None:
        i = self.campos.index(campo)
        self.campos[i + 1].setFocus(Qt.TabFocusReason)
        self.campos[i + 1].selectAll()

    def datos_formulario(self) -> DatosMes:
        for campo in self.campos:
            if not campo.es_valido():
                raise ValueError(resultados.MSG_IMPORTE)
        return DatosMes(self.id_actual, costo=self.txt_costo.valor(), gastos=self.txt_gastos.valor(),
                        ventas_manual=self.manual["ventas"], utilidad_manual=self.manual["utilidad"])

    def guardar(self) -> None:
        f = self._fila_actual()
        if f is None:
            return
        try:
            datos = self.datos_formulario()
        except ValueError as e:
            self._mostrar_error_form(str(e))
            return
        if resultados.es_mes_anterior(self.anio, self.mes):
            cambia_gastos = datos.gastos != (f["gastos"] or 0)
            if not self.confirmar(MSG_ANTERIOR_GASTOS if cambia_gastos else MSG_ANTERIOR):
                return
        try:
            resultados.guardar_mes(self.con, self.anio, self.mes, [datos], hoy=date.today())
        except ValueError as e:
            self._mostrar_error_form(str(e))
            return
        self.aviso.emit("Estado de resultados guardado.")
        self.dialogo.accept()
        self.consultar()
        self.datos_cambiados.emit()
        self.tabla.setFocus()

    def _cancelar(self) -> None:
        self.dialogo.reject()
        self._mostrar_sucursal(self.id_actual)

    # --- generar documento (RF-28) ----------------------------------------------
    def generar(self, ruta: str) -> str | None:
        """Guarda el .docx. Avisa si falta capturar sucursales con ventas."""
        if self.contexto is not None:
            self.mostrar_aviso(resultados.MSG_SOLO_EMPRESA)
            return None
        faltan = self.faltantes_por_capturar()
        if faltan:
            self.mostrar_aviso(f"{resultados.MSG_INCOMPLETO}\n\nFalta: {', '.join(faltan)}.")
            return None
        try:
            informe_financiero.generar_estado_resultados(self.con, self.anio, self.mes, ruta)
        except OSError as e:
            self.mostrar_aviso(f"No se pudo guardar el documento: {e.strerror or e}")
            return None
        self.aviso.emit(f"Estado de resultados guardado en {ruta}")
        return ruta

    def _generar_con_dialogo(self) -> None:
        if self.contexto is not None:
            self.mostrar_aviso(resultados.MSG_SOLO_EMPRESA)
            return
        nombre = f"Estado de resultados {MESES[self.mes - 1].capitalize()} {self.anio}.docx"
        ruta, _ = QFileDialog.getSaveFileName(self, "Generar estado de resultados", nombre, FILTRO_WORD)
        if not ruta:
            return
        if not ruta.lower().endswith(".docx"):
            ruta += ".docx"
        if self.generar(ruta) and self.confirmar("Documento generado. ¿Desea abrirlo?", si="&Sí, abrir",
                                                  si_por_defecto=True):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(ruta))))

    # --- vistas y teclado -------------------------------------------------------
    def cambiar_vista(self, tabla: bool) -> None:
        self.vista_tabla = tabla
        self._pintar_boton_vista()
        if tabla:
            self.dialogo.layout().addWidget(self.area_form.takeWidget())
            self.area_form.hide()
        else:
            self.dialogo.reject()
            self.area_form.setWidget(self.marco_form)
            self.area_form.show()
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

    def enfocar_filtros(self) -> None:
        self.cmb_mes.setFocus(Qt.ShortcutFocusReason)

    def _abrir_actual(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if filas:
            self._doble_clic(filas[0].row(), COL_VENTAS)

    def _doble_clic(self, fila: int, columna: int = COL_VENTAS) -> None:
        """Abre la sucursal con el cursor en el dato de la celda donde se hizo doble clic."""
        if fila >= len(self.filas):
            return
        self.tabla.selectRow(fila)
        self._mostrar_sucursal(self.tabla.item(fila, 0).data(Qt.UserRole))
        if self.vista_tabla:
            self.dialogo.open()
        campo = {COL_COSTO: self.txt_costo, COL_GASTOS: self.txt_gastos,
                 COL_UTILIDAD: self.txt_utilidad}.get(columna, self.txt_ventas)
        campo.setFocus(Qt.TabFocusReason)
        QTimer.singleShot(0, lambda: (campo.setFocus(Qt.TabFocusReason), campo.selectAll()))

    def _regresar_a_tabla(self) -> None:
        self.window().activateWindow()
        self.tabla.setFocus()

    def _mostrar_error_form(self, texto: str) -> None:
        self.lbl_error_form.setText(texto)
        self.lbl_error_form.setVisible(bool(texto))


def _opc(centavos: int | None) -> str:
    return "" if centavos is None else formato_mxn(centavos)


def _valor(campo: CampoImporte) -> int | None:
    return campo.valor() if campo.es_valido() else None
