"""RF-15 a RF-18: Corte del mes.

Tabla de los cortes del periodo con encabezado y fila de totales fijos. Se adapta a la
barra lateral (RF-17): en Vista general muestra todas las sucursales (con filtro por
sucursal); en una sucursal, su mes completo con filtro por turno. Solo consulta: doble clic,
Enter o F2 abren el corte en Registro diario para editarlo.
"""
from datetime import date

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
)

from control_interno.informes import exportar_excel
from control_interno.repos import corte_mes, empresa, sucursales, turnos
from control_interno.repos.corte_mes import (
    DESGLOSES_EMPRESA,
    DESGLOSES_SUCURSAL,
    Filtro,
)
from control_interno.servicios.corte import estado
from control_interno.servicios.dinero import formato_mxn
from control_interno.servicios.periodos import rango_mes
from control_interno.ui import tema
from control_interno.ui.widgets.combo_sucursal import ComboSucursal
from control_interno.ui.widgets.rango_fechas import RangoFechas

from .base import Pantalla, etiqueta_error, seccion

# RF-18: Fecha | Turno / Sucursal | importes | Diferencia en corte. Se agregan Tarjeta y
# Vale Dif porque así cobra el cliente, y Cajero / Cortes según el desglose.
COLUMNAS = [  # encabezado, campo de la consulta
    ("Fecha", "fecha"),
    ("Sucursal / Turno", "etiqueta"),
    ("Cajero", "cajero"),
    ("Efectivo", "total_efectivo"),
    ("Tarjeta", "total_tarjeta"),
    ("Transferencia", "total_transferencia"),
    ("Vale Dif", "vale_diferencia"),
    ("Venta total", "total_ventas"),
    ("Salida adicional", "salida_adicional"),
    ("Diferencia en corte", "diferencia_corte"),
    ("Cortes", "cortes"),
]
COL_CAJERO, COL_DIFERENCIA, COL_CORTES = 2, 9, 10
COLS_IMPORTE = set(range(3, 10))
BLOQUE = 200  # filas que se agregan a la vista cada vez (carga por bloques, RF-15)


def _fecha(valor: str | None) -> str:
    return date.fromisoformat(valor).strftime("%d/%m/%Y") if valor else "—"


class ModeloCorte(QAbstractTableModel):
    """Filas de la consulta. La vista pide más con fetchMore conforme se desplaza."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.filas: list = []
        self.cargadas = 0
        self.etiqueta_vacia = "Todas las sucursales"

    def poner(self, filas: list, etiqueta_vacia: str) -> None:
        self.beginResetModel()
        self.filas = filas
        self.cargadas = min(BLOQUE, len(filas))
        self.etiqueta_vacia = etiqueta_vacia
        self.endResetModel()

    def rowCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else self.cargadas

    def columnCount(self, parent=None) -> int:
        return len(COLUMNAS)

    def canFetchMore(self, parent=None) -> bool:
        return not (parent is not None and parent.isValid()) and self.cargadas < len(self.filas)

    def fetchMore(self, parent=None) -> None:
        nuevas = min(BLOQUE, len(self.filas) - self.cargadas)
        self.beginInsertRows(QModelIndex(), self.cargadas, self.cargadas + nuevas - 1)
        self.cargadas += nuevas
        self.endInsertRows()

    def headerData(self, seccion_, orientacion, rol=Qt.DisplayRole):
        if orientacion == Qt.Horizontal and rol == Qt.DisplayRole:
            return COLUMNAS[seccion_][0]
        return None

    def texto(self, fila, columna: int) -> str:
        campo = COLUMNAS[columna][1]
        valor = fila[campo]
        if columna in COLS_IMPORTE:
            return formato_mxn(valor or 0)  # RF-18: nulo = $0.00
        if campo == "fecha":
            return _fecha(valor)
        if campo == "etiqueta":
            return valor or self.etiqueta_vacia
        if campo == "cajero":
            return valor or "—"
        return str(valor)

    def data(self, indice: QModelIndex, rol=Qt.DisplayRole):
        if not indice.isValid():
            return None
        fila = self.filas[indice.row()]
        c = indice.column()
        if rol == Qt.DisplayRole:
            return self.texto(fila, c)
        if rol == Qt.TextAlignmentRole and (c in COLS_IMPORTE or c == COL_CORTES):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if rol == Qt.ForegroundRole and c == COL_DIFERENCIA:
            return QColor(tema.COLORES[estado(fila["diferencia_corte"] or 0).value])
        if rol == Qt.UserRole:
            return fila
        return None


class TablaTotales(QTableWidget):
    """Renglón de totales fijo debajo de la tabla; sigue el ancho y el desplazamiento de sus columnas."""

    def __init__(self, vista: QTableView):
        super().__init__(1, len(COLUMNAS))
        self.vista = vista
        self.horizontalHeader().hide()
        self.verticalHeader().hide()
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setShowGrid(False)
        self.setObjectName("filaTotales")
        cabecera = vista.horizontalHeader()
        cabecera.sectionResized.connect(lambda i, _a, nuevo: self.setColumnWidth(i, nuevo))
        vista.horizontalScrollBar().valueChanged.connect(self.horizontalScrollBar().setValue)

    def sincronizar(self) -> None:
        for c in range(self.columnCount()):
            self.setColumnHidden(c, self.vista.isColumnHidden(c))
            self.setColumnWidth(c, self.vista.columnWidth(c))
        self.setFixedHeight(self.rowHeight(0) + 2)

    def poner(self, valores: list[str]) -> None:
        for c, texto in enumerate(valores):
            item = QTableWidgetItem(texto)
            fuente = item.font()
            fuente.setBold(True)
            item.setFont(fuente)
            if c in COLS_IMPORTE or c == COL_CORTES:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(0, c, item)


class CorteMes(Pantalla):
    titulo = "Corte del mes"
    requisitos = "RF-15 a RF-18"
    descripcion = "Cortes del periodo con totales. Doble clic o Enter abre el corte para editarlo."
    necesita_sucursal = False

    consulta_hecha = Signal()  # para pruebas

    # --- construcción ---------------------------------------------------------
    def construir(self) -> None:
        self.filtro: Filtro | None = None
        self.filas: list = []
        self.cuerpo.addWidget(self._crear_filtros())
        self.cuerpo.addWidget(self._crear_tabla(), 1)
        self._crear_atajos()
        self.al_cambiar_contexto()

    def _crear_filtros(self):
        marco, capa = seccion()
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.rango = RangoFechas()
        self.rango.cambio.connect(self.consultar)
        fila.addWidget(self.rango)
        self.btn_ultimo = QPushButton("Ú&ltimo día")
        self.btn_ultimo.setToolTip("Último día con cortes registrados (Alt+L)")
        self.btn_ultimo.clicked.connect(self.ultimo_dia)
        self.btn_mes = QPushButton("&Mes completo")
        self.btn_mes.setToolTip("Todo el mes de la fecha inicial (Alt+M)")
        self.btn_mes.clicked.connect(self.rango.mes_completo)
        for b in (self.btn_ultimo, self.btn_mes):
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
        fila = QHBoxLayout()
        fila.setSpacing(10)

        # RF-17: en Empresa se filtra por sucursal; en una sucursal, por turno.
        self.lbl_sucursal = QLabel("&Sucursal")
        self.cmb_sucursal = ComboSucursal(self.con, "Todas las sucursales")
        self.cmb_sucursal.currentIndexChanged.connect(self._sucursal_elegida)
        self.lbl_sucursal.setBuddy(self.cmb_sucursal)
        self.lbl_turno = QLabel("&Turno")
        self.cmb_turno = QComboBox()
        self.cmb_turno.currentIndexChanged.connect(lambda _: self.consultar())
        self.lbl_turno.setBuddy(self.cmb_turno)
        lbl_desglose = QLabel("Des&glose")
        self.cmb_desglose = QComboBox()
        self.cmb_desglose.currentIndexChanged.connect(lambda _: self.consultar())
        lbl_desglose.setBuddy(self.cmb_desglose)
        for w in (self.lbl_sucursal, self.cmb_sucursal, self.lbl_turno, self.cmb_turno,
                  lbl_desglose, self.cmb_desglose):
            fila.addWidget(w)
        fila.addStretch()
        capa.addLayout(fila)
        self.lbl_error = etiqueta_error()
        capa.addWidget(self.lbl_error)
        return marco

    def _crear_tabla(self):
        marco, capa = seccion()
        capa.setSpacing(0)
        self.modelo = ModeloCorte(self)
        self.tabla = QTableView()
        self.tabla.setModel(self.modelo)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.setAlternatingRowColors(False)
        self.tabla.verticalHeader().hide()
        self.tabla.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(QHeaderView.Interactive)
        cabecera.setStretchLastSection(False)
        self.tabla.doubleClicked.connect(lambda i: self.abrir_fila(i.row()))
        self.lbl_vacio = QLabel()
        self.lbl_vacio.setProperty("rol", "nota")
        self.lbl_vacio.setWordWrap(True)
        self.lbl_vacio.hide()
        capa.addWidget(self.lbl_vacio)
        capa.addSpacing(6)
        capa.addWidget(self.tabla, 1)
        self.totales = TablaTotales(self.tabla)
        capa.addWidget(self.totales)
        capa.addSpacing(6)
        self.lbl_conteo = QLabel()
        self.lbl_conteo.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_conteo)
        return marco

    def _crear_atajos(self) -> None:
        """Teclado (ver docs/proceso-desarrollo.md y RF-36)."""
        atajos = [("Ctrl+E", self._exportar_con_dialogo), ("Ctrl+F", self.enfocar_filtros),
                  ("Alt+Left", lambda: self.rango.mover_mes(-1)),
                  ("Alt+Right", lambda: self.rango.mover_mes(1))]
        for tecla, accion in atajos:
            a = QShortcut(QKeySequence(tecla), self, activated=accion)
            a.setContext(Qt.WidgetWithChildrenShortcut)
        for tecla, accion in (("Return", self._abrir_actual), ("Enter", self._abrir_actual),
                              ("F2", self._abrir_actual), ("Delete", self._eliminar_actual)):
            a = QShortcut(QKeySequence(tecla), self.tabla, activated=accion)
            a.setContext(Qt.WidgetShortcut)

    # --- contexto -------------------------------------------------------------
    def al_cambiar_contexto(self) -> None:
        if not hasattr(self, "tabla") or self.con is None:
            return
        empresa_ = self.contexto is None
        for w in (self.lbl_sucursal, self.cmb_sucursal):
            w.setVisible(empresa_)
        for w in (self.lbl_turno, self.cmb_turno):
            w.setVisible(not empresa_)
        self._llenar_desgloses(DESGLOSES_EMPRESA if empresa_ else DESGLOSES_SUCURSAL)
        self._llenar_turnos()
        self.cmb_sucursal.elegir(None, avisar=False)
        f = corte_mes.filtro_inicial(self.con, self.contexto)  # RF-16
        self.rango.poner(f.desde, f.hasta)
        self.consultar()

    def recargar(self) -> None:
        """Otra pantalla cambió datos (un corte, sucursales…): se vuelve a consultar."""
        if not hasattr(self, "tabla") or self.con is None:
            return
        if self.contexto is not None and sucursales.obtener(self.con, self.contexto) is None:
            return
        self.cmb_sucursal.recargar()
        self._llenar_turnos()
        self.consultar()

    def _llenar_desgloses(self, opciones: dict) -> None:
        self.cmb_desglose.blockSignals(True)
        self.cmb_desglose.clear()
        for clave, texto in opciones.items():
            self.cmb_desglose.addItem(texto, clave)
        self.cmb_desglose.blockSignals(False)

    def _llenar_turnos(self) -> None:
        actual = self.cmb_turno.currentData()
        self.cmb_turno.blockSignals(True)
        self.cmb_turno.clear()
        self.cmb_turno.addItem("Todos los turnos", None)
        if self.contexto is not None:
            for t in turnos.listar(self.con, self.contexto):
                self.cmb_turno.addItem(t["nombre_turno"], t["id_turno"])
        self.cmb_turno.setCurrentIndex(max(self.cmb_turno.findData(actual), 0))
        self.cmb_turno.blockSignals(False)

    def _sucursal_elegida(self) -> None:
        """RF-16: al elegir una sucursal se muestra su mes completo."""
        if self.cmb_sucursal.id_sucursal() is not None:
            self.rango.mes_completo()  # ya consulta
        else:
            self.consultar()

    # --- consulta -------------------------------------------------------------
    def filtro_actual(self) -> Filtro:
        desde, hasta = self.rango.valores()
        if self.contexto is None:
            id_sucursal, id_turno = self.cmb_sucursal.id_sucursal(), None
        else:
            id_sucursal, id_turno = self.contexto, self.cmb_turno.currentData()
        return Filtro(desde, hasta, id_sucursal, id_turno, self.cmb_desglose.currentData() or "corte")

    def consultar(self) -> None:
        f = self.filtro_actual()
        try:
            filas = corte_mes.consultar(self.con, f)
            suma = corte_mes.totales(self.con, f)
        except ValueError as e:
            self.filtro, self.filas = None, []
            self.modelo.poner([], "")
            self._mostrar_error(str(e))
            self.lbl_vacio.hide()
            self.totales.poner([""] * len(COLUMNAS))
            self.lbl_conteo.setText("")
            self.consulta_hecha.emit()
            return
        self._mostrar_error("")
        self.filtro, self.filas = f, filas
        if f.id_sucursal is not None:
            s = sucursales.obtener(self.con, f.id_sucursal)
            vacia = s["nombre"] if s else ""
        else:
            vacia = "Todas las sucursales"
        self.modelo.poner(filas, vacia)
        detalle = f.desglose == "corte"
        self.tabla.setColumnHidden(COL_CAJERO, not detalle)
        self.tabla.setColumnHidden(COL_CORTES, detalle)
        self.tabla.setColumnHidden(0, f.desglose in ("sucursal", "turno"))
        self.tabla.resizeColumnsToContents()
        self.tabla.setColumnWidth(1, max(self.tabla.columnWidth(1), 170))
        valores = self.valores_totales(suma)
        negrita = self.totales.font()
        negrita.setBold(True)
        medida = QFontMetrics(negrita)
        for c, texto in enumerate(valores):  # que los totales (más largos) quepan completos
            self.tabla.setColumnWidth(c, max(self.tabla.columnWidth(c),
                                             medida.horizontalAdvance(texto) + 24))
        self.totales.poner(valores)
        self.totales.sincronizar()
        self.lbl_vacio.setText(corte_mes.MSG_SIN_DATOS)
        self.lbl_vacio.setVisible(not filas)
        cortes_ = suma["cortes"]
        self.lbl_conteo.setText(f"{cortes_} corte{'s' if cortes_ != 1 else ''} del "
                                f"{f.desde:%d/%m/%Y} al {f.hasta:%d/%m/%Y}")
        self.consulta_hecha.emit()

    def valores_totales(self, suma: dict) -> list[str]:
        valores = ["", "", ""]
        valores += [formato_mxn(suma[campo]) for _, campo in COLUMNAS[3:10]]
        valores.append(str(suma["cortes"]))
        primera = next(c for c in range(len(COLUMNAS)) if not self.tabla.isColumnHidden(c))
        valores[primera] = "Total"
        return valores

    def mostrar_mes(self, anio: int, mes: int) -> None:
        """Muestra el mes completo (lo usa el Concentrado anual al abrir una celda)."""
        self.rango.poner(*rango_mes(date(anio, mes, 1)))
        self.cmb_desglose.blockSignals(True)
        self.cmb_desglose.setCurrentIndex(0)
        self.cmb_desglose.blockSignals(False)
        self.consultar()
        self.tabla.setFocus()

    def ultimo_dia(self) -> None:
        dia = corte_mes.ultimo_dia(self.con, self.filtro_actual().id_sucursal) or date.today()
        self.rango.poner(dia, dia)
        self.consultar()

    # --- acciones -------------------------------------------------------------
    def enfocar_filtros(self) -> None:
        self.rango.desde.setFocus(Qt.ShortcutFocusReason)

    def fila_actual(self) -> int | None:
        filas = self.tabla.selectionModel().selectedRows()
        return filas[0].row() if filas else None

    def _abrir_actual(self) -> None:
        r = self.fila_actual()
        if r is not None:
            self.abrir_fila(r)

    def abrir_fila(self, r: int) -> None:
        """Un corte se abre en Registro diario; un total agrupado muestra su detalle."""
        fila = self.filas[r]
        if fila["id_registro"] is not None:
            self.abrir_corte.emit(fila["id_registro"])
            return
        desglose = self.filtro.desglose
        if desglose == "dia":
            dia = date.fromisoformat(fila["fecha"])
            self.rango.poner(dia, dia)
        elif desglose == "sucursal":
            self.cmb_sucursal.elegir(fila["id_sucursal"], avisar=False)
        elif desglose == "turno":
            self.cmb_turno.blockSignals(True)
            self.cmb_turno.setCurrentIndex(max(self.cmb_turno.findData(fila["id_turno"]), 0))
            self.cmb_turno.blockSignals(False)
        self.cmb_desglose.setCurrentIndex(0)  # "Cada corte": consulta
        self.consultar()
        self.tabla.setFocus()

    def _eliminar_actual(self) -> None:
        r = self.fila_actual()
        if (r is not None and self.filas[r]["id_registro"] is not None
                and self.eliminar_corte(self.filas[r]["id_registro"])):
            self.consultar()

    def exportar(self, ruta: str) -> str | None:
        """RF-18: la vista actual (columnas visibles, filas y totales) a Excel."""
        if self.filtro is None:
            return None
        visibles = [c for c in range(len(COLUMNAS)) if not self.tabla.isColumnHidden(c)]
        filas = []
        for fila in self.filas:
            valores = []
            for c in visibles:
                campo = COLUMNAS[c][1]
                if c in COLS_IMPORTE or campo == "cortes":
                    valores.append(fila[campo] or 0)
                elif campo == "fecha" and fila[campo]:
                    valores.append(date.fromisoformat(fila[campo]))
                else:
                    valores.append(self.modelo.texto(fila, c))
            filas.append(valores)
        suma = corte_mes.totales(self.con, self.filtro)
        totales = []
        for c in visibles:
            campo = COLUMNAS[c][1]
            totales.append(suma[campo] if (c in COLS_IMPORTE or campo == "cortes")
                           else ("Total" if c == visibles[0] else ""))
        datos = empresa.obtener(self.con)
        f = self.filtro
        subtitulo = (f"Corte del mes del {f.desde:%d/%m/%Y} al {f.hasta:%d/%m/%Y} · "
                     f"{self.modelo.etiqueta_vacia} · {self.cmb_desglose.currentText()}")
        importes = {i for i, c in enumerate(visibles) if c in COLS_IMPORTE}
        exportar_excel.exportar_vista(datos["nombre"] if datos else "Control Interno", subtitulo,
                                      [COLUMNAS[c][0] for c in visibles], filas, ruta, totales,
                                      importes)
        self.aviso.emit(f"Vista exportada a {ruta}")
        return ruta

    def _exportar_con_dialogo(self) -> None:
        if self.filtro is None:
            return
        f = self.filtro
        ruta = self.pedir_ruta_excel("Exportar corte del mes",
                                     f"Corte del mes {f.desde:%d-%m-%Y} a {f.hasta:%d-%m-%Y}.xlsx")
        if ruta:
            self.exportar(ruta)

    def _mostrar_error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))
