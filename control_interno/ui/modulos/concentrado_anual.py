"""RF-20 a RF-23: Concentrado anual.

Matriz de enero a diciembre con total anual (columna) y total por mes (fila). Se adapta a la
barra lateral: en Vista general, una fila por sucursal; en una sucursal, su desglose por turno.
Vistas: Ventas totales, Ventas netas, Ventas netas (%) y Gastos de operación.

Las celdas calculadas no se editan: doble clic (o Enter / F2) en un mes abre el Corte del mes de
ese periodo, y si es un mes anterior antes advierte (RF-23). En la vista de gastos, la celda
se captura directo y un mes anterior pide confirmación (RF-22).
"""
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from control_interno.informes import exportar_excel
from control_interno.repos import concentrado, corte_mes, empresa, resultados
from control_interno.repos.concentrado import MESES, VISTAS
from control_interno.ui import tema
from control_interno.ui.widgets.dialogo_importe import DialogoImporte

from .base import Pantalla, seccion

MSG_ANTERIOR_GASTOS = "Está modificando los gastos de un mes anterior. ¿Confirma esta acción?"
MSG_ANTERIOR = "Va a modificar datos de un mes anterior. Los totales del año se recalcularán. ¿Continuar?"
MSG_TOTAL = "Las celdas de totales se calculan solas y no se editan."
MSG_SIN_DATO = "Esta vista solo se puede capturar en Gastos de operación; aquí se calcula."
COL_TOTAL = 13  # columna 0 = sucursal o turno, 1..12 = meses, 13 = total anual


def _pesos(centavos: int | None) -> str:
    return "—" if centavos is None else f"{centavos / 100:,.2f}"


def _porcentaje(valor: float | None) -> str:
    return "—" if valor is None else f"{valor:.2f} %"


class ConcentradoAnual(Pantalla):
    titulo = "Concentrado anual"
    requisitos = "RF-20 a RF-23"
    descripcion = ("Ventas, ventas netas y gastos por mes. Doble clic en un mes abre su detalle "
                   "(en gastos, lo captura).")
    necesita_sucursal = False

    # --- construcción ---------------------------------------------------------
    def construir(self) -> None:
        self.matriz: concentrado.Matriz | None = None
        self.cuerpo.addWidget(self._crear_filtros())
        self.cuerpo.addWidget(self._crear_tabla(), 1)
        self._crear_atajos()
        self.al_cambiar_contexto()

    def _crear_filtros(self):
        marco, capa = seccion()
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.btn_anterior = QPushButton("‹")
        self.btn_anterior.setToolTip("Año anterior (Alt+←)")
        self.btn_siguiente = QPushButton("›")
        self.btn_siguiente.setToolTip("Año siguiente (Alt+→)")
        for b in (self.btn_anterior, self.btn_siguiente):
            b.setProperty("secundario", True)
            b.setFixedWidth(36)
            b.setStyleSheet("padding: 7px 0;")
            b.setAutoDefault(False)
        self.btn_anterior.clicked.connect(lambda: self.mover_anio(-1))
        self.btn_siguiente.clicked.connect(lambda: self.mover_anio(1))
        self.spn_anio = QSpinBox()
        self.spn_anio.setRange(2000, 2100)
        self.spn_anio.setValue(date.today().year)
        self.spn_anio.setToolTip("Año del concentrado (Ctrl+F)")
        self.spn_anio.valueChanged.connect(lambda _: self.consultar())
        lbl_anio = QLabel("&Año")
        lbl_anio.setBuddy(self.spn_anio)
        self.cmb_vista = QComboBox()
        for clave, texto in VISTAS.items():
            self.cmb_vista.addItem(texto, clave)
        self.cmb_vista.currentIndexChanged.connect(lambda _: self.consultar())
        lbl_vista = QLabel("&Ver")
        lbl_vista.setBuddy(self.cmb_vista)
        for w in (lbl_anio, self.btn_anterior, self.spn_anio, self.btn_siguiente, lbl_vista,
                  self.cmb_vista):
            fila.addWidget(w)
        fila.addStretch()
        self.btn_exportar = QPushButton("E&xportar…")
        self.btn_exportar.setToolTip("Exportar a Excel la vista actual (Ctrl+E)")
        self.btn_exportar.setAutoDefault(False)
        self.btn_exportar.clicked.connect(self._exportar_con_dialogo)
        fila.addWidget(self.btn_exportar)
        capa.addLayout(fila)
        self.lbl_contexto = QLabel()
        self.lbl_contexto.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_contexto)
        return marco

    def _crear_tabla(self):
        marco, capa = seccion()
        self.tabla = QTableWidget(0, COL_TOTAL + 1)
        self.tabla.setHorizontalHeaderLabels(["Sucursal"] + MESES + ["Total"])
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)  # celdas calculadas: no se editan
        self.tabla.setShowGrid(False)
        self.tabla.verticalHeader().hide()
        self.tabla.cellDoubleClicked.connect(self.activar_celda)
        capa.addWidget(self.tabla, 1)
        self.lbl_nota = QLabel()
        self.lbl_nota.setProperty("rol", "subtitulo")
        self.lbl_nota.setWordWrap(True)
        capa.addWidget(self.lbl_nota)
        return marco

    def _crear_atajos(self) -> None:
        atajos = [("Ctrl+E", self._exportar_con_dialogo), ("Ctrl+F", self.enfocar_filtros),
                  ("Alt+Left", lambda: self.mover_anio(-1)), ("Alt+Right", lambda: self.mover_anio(1))]
        for tecla, accion in atajos:
            a = QShortcut(QKeySequence(tecla), self, activated=accion)
            a.setContext(Qt.WidgetWithChildrenShortcut)
        for tecla in ("Return", "Enter", "F2"):
            a = QShortcut(QKeySequence(tecla), self.tabla, activated=self._activar_actual)
            a.setContext(Qt.WidgetShortcut)

    # --- datos ----------------------------------------------------------------
    def al_cambiar_contexto(self) -> None:
        if not hasattr(self, "tabla") or self.con is None:
            return
        self.tabla.horizontalHeaderItem(0).setText("Sucursal" if self.contexto is None else "Turno")
        self.consultar()

    def recargar(self) -> None:
        if hasattr(self, "tabla") and self.con is not None:
            self.consultar()

    @property
    def anio(self) -> int:
        return self.spn_anio.value()

    @property
    def vista(self) -> str:
        return self.cmb_vista.currentData()

    def consultar(self) -> None:
        m = concentrado.matriz(self.con, self.vista, self.anio, self.contexto)
        if self.contexto is not None and self.vista == "ventas":
            self.tabla.horizontalHeaderItem(0).setText("Turno")
        elif self.contexto is not None:
            self.tabla.horizontalHeaderItem(0).setText("Sucursal")
        self.matriz = m
        self._pintar(m)

    def _pintar(self, m: concentrado.Matriz) -> None:
        self.tabla.setRowCount(len(m.filas))
        formato = _porcentaje if m.porcentaje else _pesos
        for r, fila in enumerate(m.filas):
            textos = [fila.etiqueta] + [formato(v) for v in fila.valores] + [formato(fila.total)]
            for c, texto in enumerate(textos):
                item = QTableWidgetItem(texto)
                if c > 0:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                valor = fila.valores[c - 1] if 1 <= c <= 12 else fila.total if c == COL_TOTAL else None
                if c > 0 and valor is not None and valor < 0:
                    item.setForeground(QBrush(QColor(tema.COLORES["faltante"])))
                if fila.es_total or c == COL_TOTAL:
                    fuente = item.font()
                    fuente.setBold(True)
                    item.setFont(fuente)
                    item.setBackground(QBrush(QColor(tema.COLORES["fondo_suave"])))
                self.tabla.setItem(r, c, item)
        self.tabla.resizeColumnsToContents()
        self.tabla.setColumnWidth(0, max(self.tabla.columnWidth(0), 150))
        for c in range(1, COL_TOTAL + 1):
            self.tabla.setColumnWidth(c, max(self.tabla.columnWidth(c), 92))
        pie = {"ventas": "Cifras en pesos. Doble clic en un mes abre su Corte del mes.",
               "netas": "Venta neta = ventas − costo de mercancía − gastos de operación. “—” = sin gastos "
                        "ni costo capturados. Doble clic en un mes abre su Corte del mes.",
               "netas_pct": ("Porcentaje de lo que cada sucursal aporta al neto de la empresa."
                             if self.contexto is None else
                             "Porcentaje de la venta neta sobre las ventas totales de la sucursal."),
               "gastos": "Doble clic (o Enter) en un mes para capturar el gasto; un mes anterior "
                         "pide confirmación."}[m.vista]
        self.lbl_nota.setText(pie)
        self.lbl_contexto.setText("Todas las sucursales" if self.contexto is None
                                  else "Sucursal elegida en la barra lateral")

    # --- acciones -------------------------------------------------------------
    def mover_anio(self, paso: int) -> None:
        self.spn_anio.setValue(self.anio + paso)

    def enfocar_filtros(self) -> None:
        self.spn_anio.setFocus(Qt.ShortcutFocusReason)

    def _activar_actual(self) -> None:
        r, c = self.tabla.currentRow(), self.tabla.currentColumn()
        if r >= 0 and c >= 0:
            self.activar_celda(r, c)

    def activar_celda(self, r: int, c: int) -> None:
        """Doble clic: en gastos captura la celda; en las demás vistas abre el mes (RF-23)."""
        fila = self.matriz.filas[r]
        if fila.es_total or c == COL_TOTAL:
            self.aviso.emit(MSG_TOTAL)
            return
        if c == 0:
            return
        if self.vista == "gastos":
            self.capturar_gasto(fila.id_sucursal, c)
        else:
            self.abrir_mes(c, fila.id_sucursal)

    def abrir_mes(self, mes: int, id_sucursal: int | None) -> bool:
        """RF-23: avisa si el mes es anterior y abre el Corte del mes. True si lo abrió."""
        if resultados.mes_cerrado(self.con, self.anio, mes):
            self.mostrar_aviso(resultados.MSG_CERRADO)
            return False
        if resultados.es_mes_anterior(self.anio, mes) and not self.confirmar(
                MSG_ANTERIOR, si="&Sí, continuar"):
            return False
        destino = self.contexto if self.contexto is not None else id_sucursal
        self.abrir_periodo.emit(self.anio, mes, destino or 0)
        return True

    def capturar_gasto(self, id_sucursal: int, mes: int) -> bool:
        """RF-22: pide el importe de la celda y lo guarda. Cancelar deja la celda como estaba."""
        actual = resultados.gastos_de(self.con, self.anio, mes, id_sucursal)
        nombre = next(f.etiqueta for f in self.matriz.filas if f.id_sucursal == id_sucursal)
        dialogo = DialogoImporte(
            "Gastos de operación", f"Gastos de {nombre}, {MESES[mes - 1]} {self.anio} (pesos)",
            actual, self)
        if not dialogo.exec():
            return False
        return self.guardar_gasto(id_sucursal, mes, dialogo.valor())

    def guardar_gasto(self, id_sucursal: int, mes: int, monto: int) -> bool:
        if resultados.mes_cerrado(self.con, self.anio, mes):  # RF-23: ni se pregunta
            self.mostrar_aviso(resultados.MSG_CERRADO)
            return False
        if resultados.es_mes_anterior(self.anio, mes) and not self.confirmar(MSG_ANTERIOR_GASTOS):
            return False
        try:
            resultados.guardar_gasto(self.con, self.anio, mes, id_sucursal, monto, hoy=date.today())
        except ValueError as e:
            self.mostrar_aviso(str(e))
            return False
        self.aviso.emit("Gasto guardado; las ventas netas se recalcularon.")
        self.consultar()
        self.datos_cambiados.emit()
        return True

    # --- exportar -------------------------------------------------------------
    def exportar(self, ruta: str) -> str | None:
        m = self.matriz
        if m is None:
            return None
        filas = [[f.etiqueta] + f.valores + [f.total] for f in m.filas if not f.es_total]
        total = m.filas[-1]
        totales = [total.etiqueta] + total.valores + [total.total] if total.es_total else None
        importes = set() if m.porcentaje else set(range(1, COL_TOTAL + 1))
        datos = empresa.obtener(self.con)
        subtitulo = f"Concentrado anual {self.anio} · {VISTAS[m.vista]} · " + (
            "Todas las sucursales" if self.contexto is None else "Sucursal")
        if m.porcentaje:  # los porcentajes van como texto "12.50 %"
            filas = [[f[0]] + [_porcentaje(v) for v in f[1:]] for f in filas]
            totales = [totales[0]] + [_porcentaje(v) for v in totales[1:]] if totales else None
        exportar_excel.exportar_vista(
            datos["nombre"] if datos else "Control Interno", subtitulo,
            [self.tabla.horizontalHeaderItem(c).text() for c in range(COL_TOTAL + 1)],
            filas, ruta, totales, importes)
        self.aviso.emit(f"Vista exportada a {ruta}")
        return ruta

    def _exportar_con_dialogo(self) -> None:
        ruta = self.pedir_ruta_excel("Exportar concentrado anual",
                                     f"Concentrado {self.anio} {VISTAS[self.vista]}.xlsx")
        if ruta:
            self.exportar(ruta)
