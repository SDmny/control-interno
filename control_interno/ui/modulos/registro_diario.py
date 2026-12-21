"""RF-10 a RF-14 y RF-19: captura del corte diario.

Lista de cortes del mes de la sucursal a la izquierda, formulario del corte a la derecha.
La sucursal es la de la barra lateral. La lógica y las validaciones están en repos/cortes.py;
aquí solo se leen los campos, se muestra la diferencia en vivo y los mensajes.
"""
from datetime import date

from PySide6.QtCore import QDate, QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from control_interno.repos import cajeros, cierres, configuracion, cortes, sucursales, turnos
from control_interno.servicios.corte import EstadoCorte, calcular_diferencia, estado
from control_interno.servicios.dinero import formato_mxn
from control_interno.ui import tema
from control_interno.ui.widgets.campo_importe import CampoImporte
from control_interno.ui.widgets.divisor import Divisor
from control_interno.ui.widgets.selector_cajero import SelectorCajero

from .base import Pantalla, etiqueta_error, seccion

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
TEXTO_ESTADO = {EstadoCorte.CUADRA: "Cuadra", EstadoCorte.FALTANTE: "Faltante",
                EstadoCorte.SOBRANTE: "Sobrante"}
# Columnas de la lista. En la vista lateral solo se ven las de VISTA_LATERAL.
COLUMNAS = ["Fecha", "Turno", "Cajero", "Venta total", "Efectivo", "Tarjeta", "Transferencia",
            "Vale Dif", "Salidas", "Concepto", "Diferencia", "Faltante"]
COL_DIFERENCIA, COL_FALTANTE = 10, 11
COLS_IMPORTE = {3, 4, 5, 6, 7, 8, 10}
VISTA_LATERAL = {0, 1, 2, 3, 10, 11}
CLAVE_VISTA = "ui_registro_diario_vista"
MSG_OCUPADO = "Ya hay otro corte en ese turno y fecha. Elija otro o edite aquel desde la lista."
TEXTO_FALTANTE = {"POR_ATENDER": "Por atender", "ATENDIDO": "Atendido"}


class RegistroDiario(Pantalla):
    titulo = "Registro diario"
    requisitos = "RF-10 a RF-14"
    descripcion = "Captura del corte por sucursal, turno y fecha."
    necesita_sucursal = True

    # --- construcción ---------------------------------------------------------
    def construir(self) -> None:
        self.id_actual: int | None = None
        hoy = date.today()
        self.mes = (hoy.year, hoy.month)

        # Aviso cuando no hay sucursal elegida en la barra lateral.
        self.marco_nota, capa_nota = seccion()
        self.nota = QLabel("Seleccione una sucursal en el panel lateral para continuar.")
        self.nota.setProperty("rol", "nota")
        self.nota.setWordWrap(True)
        capa_nota.addWidget(self.nota)
        self.cuerpo.addWidget(self.marco_nota)

        # Lista y formulario con divisor ajustable (vista lateral).
        self.contenido = Divisor(self.con, "registro_diario")
        self.contenido.addWidget(self._crear_lista())
        self.marco_form = self._crear_formulario()
        self.contenido.addWidget(self.marco_form)
        self.contenido.setStretchFactor(0, 3)
        self.contenido.setStretchFactor(1, 2)
        self.contenido.recuperar()
        self.cuerpo.addWidget(self.contenido, 1)

        # Vista de tabla: el formulario se abre en una ventana encima de la tabla.
        self.dialogo = QDialog(self)
        self.dialogo.setModal(True)
        self.dialogo.setMinimumWidth(440)
        capa_dialogo = QVBoxLayout(self.dialogo)
        capa_dialogo.setContentsMargins(0, 0, 0, 0)

        self._crear_atajos()
        self.vista_tabla = False
        self._pintar_boton_vista()
        if self.con is not None and configuracion.leer(self.con, CLAVE_VISTA) == "tabla":
            self.btn_vista.setChecked(True)  # llama a cambiar_vista
        self.al_cambiar_contexto()

    def _crear_lista(self) -> QFrame:
        marco, capa = seccion()
        barra = QHBoxLayout()
        self.btn_mes_ant = QPushButton("‹ Anterior")
        self.btn_mes_ant.setToolTip("Mes anterior (Alt+←)")
        self.btn_mes_ant.setProperty("secundario", True)
        self.btn_mes_ant.clicked.connect(lambda: self.mover_mes(-1))
        barra.addWidget(self.btn_mes_ant)
        self.lbl_mes = QLabel()
        self.lbl_mes.setProperty("rol", "titulo_seccion")
        self.lbl_mes.setAlignment(Qt.AlignCenter)
        self.lbl_mes.setMinimumWidth(150)
        barra.addWidget(self.lbl_mes)
        self.btn_mes_sig = QPushButton("Siguiente ›")
        self.btn_mes_sig.setToolTip("Mes siguiente (Alt+→)")
        self.btn_mes_sig.setProperty("secundario", True)
        self.btn_mes_sig.clicked.connect(lambda: self.mover_mes(1))
        barra.addWidget(self.btn_mes_sig)
        barra.addStretch()
        self.btn_vista = QPushButton()
        self.btn_vista.setProperty("secundario", True)
        self.btn_vista.setCheckable(True)
        self.btn_vista.setIconSize(QSize(20, 20))
        self.btn_vista.setFixedWidth(44)
        self.btn_vista.toggled.connect(self.cambiar_vista)
        barra.addWidget(self.btn_vista)
        self.btn_nuevo = QPushButton("Nuevo corte")
        self.btn_nuevo.clicked.connect(self._nuevo_desde_boton)
        self.btn_nuevo.setToolTip("Nuevo corte (Ctrl+N)")
        barra.addWidget(self.btn_nuevo)
        capa.addLayout(barra)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.verticalHeader().hide()
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(QHeaderView.ResizeToContents)
        cabecera.setSectionResizeMode(2, QHeaderView.Stretch)
        self.tabla.itemSelectionChanged.connect(self._seleccion_cambiada)
        self.tabla.cellDoubleClicked.connect(self._doble_clic)
        capa.addWidget(self.tabla, 1)
        self._columnas_visibles()
        self.lbl_conteo = QLabel()
        self.lbl_conteo.setProperty("rol", "subtitulo")
        capa.addWidget(self.lbl_conteo)
        return marco

    def _crear_formulario(self) -> QFrame:
        marco, capa = seccion()
        marco.setMinimumWidth(360)
        self.lbl_form = QLabel()
        self.lbl_form.setProperty("rol", "titulo_seccion")
        capa.addWidget(self.lbl_form)

        # RF-10: origen del corte
        origen = QFormLayout()
        origen.setLabelAlignment(Qt.AlignLeft)
        origen.setVerticalSpacing(8)
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd/MM/yyyy")
        self.fecha.dateChanged.connect(lambda _: self._revisar_duplicado())
        origen.addRow("Fecha *", self.fecha)
        self.cmb_turno = QComboBox()
        self.cmb_turno.currentIndexChanged.connect(lambda _: self._revisar_duplicado())
        origen.addRow("Turno *", self.cmb_turno)
        self.cajero = SelectorCajero(self.con)
        origen.addRow("Cajero *", self.cajero)  # RF-14
        capa.addLayout(origen)

        # Aviso de corte ya registrado (RF-10)
        self.aviso_duplicado = QWidget()
        capa_dup = QHBoxLayout(self.aviso_duplicado)
        capa_dup.setContentsMargins(0, 0, 0, 0)
        self.lbl_duplicado = QLabel("Ya hay un corte para este turno y fecha.")
        self.lbl_duplicado.setProperty("rol", "aviso")
        self.lbl_duplicado.setWordWrap(True)
        capa_dup.addWidget(self.lbl_duplicado, 1)
        self.btn_abrir_existente = QPushButton("Abrir para editar")
        self.btn_abrir_existente.setProperty("secundario", True)
        self.btn_abrir_existente.clicked.connect(self._abrir_existente)
        capa_dup.addWidget(self.btn_abrir_existente)
        self.aviso_duplicado.hide()
        capa.addWidget(self.aviso_duplicado)

        # RF-11 y RF-12: montos en dos columnas
        montos = QGridLayout()
        montos.setHorizontalSpacing(12)
        montos.setVerticalSpacing(4)
        self.txt_ventas = CampoImporte()
        self.txt_efectivo = CampoImporte()
        self.txt_tarjeta = CampoImporte()
        self.txt_transferencia = CampoImporte()
        self.txt_vale = CampoImporte(negativos=True)
        self.txt_salidas = CampoImporte(negativos=True)
        campos = [("Venta total *", self.txt_ventas), ("Efectivo", self.txt_efectivo),
                  ("Tarjeta", self.txt_tarjeta), ("Transferencia", self.txt_transferencia),
                  ("Vale Dif", self.txt_vale), ("Salida adicional", self.txt_salidas)]
        for i, (texto, campo) in enumerate(campos):
            r, c = divmod(i, 2)
            montos.addWidget(QLabel(texto), r * 2, c)
            montos.addWidget(campo, r * 2 + 1, c)
            campo.cambio.connect(self._recalcular)
        capa.addLayout(montos)
        self.txt_concepto = QLineEdit()
        self.txt_concepto.setPlaceholderText("Motivo de la salida (gasto, caducados…)")
        self.lbl_concepto = QLabel("Concepto de la salida")
        capa.addWidget(self.lbl_concepto)
        capa.addWidget(self.txt_concepto)

        # RF-13: diferencia en vivo
        caja = QFrame()
        caja.setProperty("rol", "diferencia")
        capa_caja = QGridLayout(caja)
        capa_caja.setContentsMargins(12, 8, 12, 8)
        self.lbl_recibido = QLabel()
        self.lbl_recibido.setProperty("rol", "subtitulo")
        capa_caja.addWidget(self.lbl_recibido, 0, 0)
        self.lbl_estado = QLabel()
        self.lbl_estado.setAlignment(Qt.AlignRight)
        capa_caja.addWidget(self.lbl_estado, 0, 1)
        etiqueta = QLabel("Diferencia en corte")
        etiqueta.setProperty("rol", "subtitulo")
        capa_caja.addWidget(etiqueta, 1, 0)
        self.lbl_diferencia = QLabel()
        self.lbl_diferencia.setProperty("rol", "cifra")
        self.lbl_diferencia.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        capa_caja.addWidget(self.lbl_diferencia, 1, 1)
        capa.addWidget(caja)

        self.lbl_error = etiqueta_error()
        capa.addWidget(self.lbl_error)

        botones = QHBoxLayout()
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.setToolTip("Guardar (Ctrl+S)")
        self.btn_guardar.clicked.connect(self.guardar)
        botones.addWidget(self.btn_guardar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setProperty("secundario", True)
        self.btn_cancelar.setToolTip("Cancelar (Esc)")
        self.btn_cancelar.clicked.connect(self._cancelar)
        botones.addWidget(self.btn_cancelar)
        botones.addStretch()
        self.btn_eliminar = QPushButton("Eliminar")
        self.btn_eliminar.setProperty("peligro", True)
        self.btn_eliminar.setToolTip("Eliminar este corte (Supr en la lista)")
        self.btn_eliminar.clicked.connect(self._eliminar)
        botones.addWidget(self.btn_eliminar)
        capa.addLayout(botones)
        capa.addStretch()
        return marco

    # --- contexto y lista -----------------------------------------------------
    def al_cambiar_contexto(self) -> None:
        if not hasattr(self, "contenido"):
            return
        hay = self.contexto is not None
        self.marco_nota.setVisible(not hay)
        self.contenido.setVisible(hay)
        if hay:
            self.cajero.usar_sucursal(self.contexto)
            self._cargar_turnos()
            self.recargar()
            self.nuevo()

    def recargar(self) -> None:
        if not hasattr(self, "contenido") or self.contexto is None:
            return
        if sucursales.obtener(self.con, self.contexto) is None:
            return
        self.cajero.recargar()
        self._cargar_turnos()
        anio, mes = self.mes
        self.lbl_mes.setText(f"{MESES[mes - 1].capitalize()} {anio}")
        hoy = date.today()
        self.btn_mes_sig.setEnabled((anio, mes) < (hoy.year, hoy.month))
        filas = cortes.listar_mes(self.con, self.contexto, anio, mes)
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(filas))
        for r, f in enumerate(filas):
            dif = f["diferencia_corte"]
            valores = [date.fromisoformat(f["fecha"]).strftime("%d/%m/%Y"), f["turno"],
                       f["cajero"] or "—", formato_mxn(f["total_ventas"]),
                       formato_mxn(f["total_efectivo"]), formato_mxn(f["total_tarjeta"]),
                       formato_mxn(f["total_transferencia"]), formato_mxn(f["vale_diferencia"]),
                       formato_mxn(f["salida_adicional"]), f["concepto_salida"] or "",
                       formato_mxn(dif), TEXTO_FALTANTE.get(f["estado_faltante"], "")]
            for c, valor in enumerate(valores):
                item = QTableWidgetItem(valor)
                item.setData(Qt.UserRole, f["id_registro"])
                if c in COLS_IMPORTE:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == COL_DIFERENCIA:
                    item.setForeground(QColor(tema.COLORES[estado(dif).value]))
                self.tabla.setItem(r, c, item)
        self.tabla.blockSignals(False)
        self.lbl_conteo.setText(f"{len(filas)} cortes en el mes")
        if self.id_actual is not None:
            self._seleccionar_fila(self.id_actual)

    def mover_mes(self, paso: int) -> None:
        anio, mes = self.mes
        mes += paso
        anio += (mes - 1) // 12
        mes = (mes - 1) % 12 + 1
        self.mes = (anio, mes)
        self.recargar()

    def _cargar_turnos(self) -> None:
        actual = self.cmb_turno.currentData()
        self.cmb_turno.blockSignals(True)
        self.cmb_turno.clear()
        for t in turnos.listar(self.con, self.contexto, solo_activos=True):
            self.cmb_turno.addItem(t["nombre_turno"], t["id_turno"])
        i = self.cmb_turno.findData(actual)
        self.cmb_turno.setCurrentIndex(max(i, 0))
        self.cmb_turno.blockSignals(False)

    def _seleccionar_fila(self, id_registro: int) -> None:
        self.tabla.blockSignals(True)
        self.tabla.clearSelection()
        for r in range(self.tabla.rowCount()):
            if self.tabla.item(r, 0).data(Qt.UserRole) == id_registro:
                self.tabla.selectRow(r)
        self.tabla.blockSignals(False)

    def _seleccion_cambiada(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if filas:
            self.editar(self.tabla.item(filas[0].row(), 0).data(Qt.UserRole))

    # --- formulario -----------------------------------------------------------
    def nuevo(self, fecha: date | None = None) -> None:
        """Formulario vacío. Por omisión la fecha es hoy (RF-10)."""
        if self.contexto is None:
            return
        self.id_actual = None
        self.tabla.clearSelection()
        self.lbl_form.setText("Nuevo corte")
        self._limitar_fecha()
        self.fecha.blockSignals(True)
        self.fecha.setDate(QDate(fecha or date.today()))
        self.fecha.blockSignals(False)
        self.cajero.setEditText("")
        for campo in self._montos():
            campo.setText("")
        self.txt_concepto.clear()
        self._mostrar_error("")
        self._habilitar_edicion(True)
        self.btn_eliminar.hide()
        self._revisar_duplicado()
        self._recalcular()
        self.fecha.setFocus()

    def _limitar_fecha(self, cerrado_visible: bool = False) -> None:
        """Sin fechas futuras ni anteriores al último cierre (RF-10, RF-09). Al editar un corte
        ya cerrado se deja ver su fecha (el formulario queda bloqueado)."""
        hoy = QDate.currentDate()
        abierta = None if cerrado_visible else cierres.primera_fecha_abierta(self.con)
        minimo = QDate(abierta) if abierta else QDate(2000, 1, 1)
        self.fecha.setMinimumDate(minimo if minimo <= hoy else hoy)
        self.fecha.setMaximumDate(hoy)

    def editar(self, id_registro: int) -> None:
        r = cortes.obtener(self.con, id_registro)
        if r is None:
            return
        self.id_actual = id_registro
        self.lbl_form.setText("Editar corte")
        self._limitar_fecha(cerrado_visible=True)
        self.fecha.blockSignals(True)
        self.fecha.setDate(QDate.fromString(r["fecha"], "yyyy-MM-dd"))
        self.fecha.blockSignals(False)
        self.cmb_turno.blockSignals(True)
        i = self.cmb_turno.findData(r["id_turno"])
        if i < 0:  # turno ya inactivo: se muestra para no perder el dato
            self.cmb_turno.addItem(r["turno"], r["id_turno"])
            i = self.cmb_turno.count() - 1
        self.cmb_turno.setCurrentIndex(i)
        self.cmb_turno.blockSignals(False)
        self.cajero.setEditText(r["cajero"] or "")
        self.txt_ventas.poner(r["total_ventas"])
        self.txt_efectivo.poner(r["total_efectivo"])
        self.txt_tarjeta.poner(r["total_tarjeta"])
        self.txt_transferencia.poner(r["total_transferencia"])
        self.txt_vale.poner(r["vale_diferencia"])
        self.txt_salidas.poner(r["salida_adicional"])
        self.txt_concepto.setText(r["concepto_salida"] or "")
        self._carga = r  # lo guardado, para saber si cambian fecha o turno
        self._revisar_duplicado()
        cerrado = cierres.corte_cerrado(self.con, r)
        self._mostrar_error(cortes.MSG_CERRADO if cerrado else "")
        self._habilitar_edicion(not cerrado)
        self.btn_eliminar.setVisible(not cerrado)
        self._seleccionar_fila(id_registro)
        self._recalcular()

    def datos(self) -> cortes.DatosCorte:
        """Lee el formulario (sin registrar cajeros). Lanza ValueError si un importe no es válido."""
        id_cajero = cajeros.id_por_nombre(self.con, self.cajero.nombre()) if self.cajero.nombre() else None
        return cortes.DatosCorte(
            id_sucursal=self.contexto, id_turno=self.cmb_turno.currentData(),
            fecha=self.fecha.date().toPython(), id_cajero=id_cajero,
            ventas=self.txt_ventas.valor(), efectivo=self.txt_efectivo.valor(),
            tarjeta=self.txt_tarjeta.valor(), transferencia=self.txt_transferencia.valor(),
            vale=self.txt_vale.valor(), salidas=self.txt_salidas.valor(),
            concepto=self.txt_concepto.text())

    def guardar(self) -> None:
        if self.contexto is None or not self.btn_guardar.isEnabled():
            return
        try:
            d = self.datos()
            if self.id_actual is not None and cortes.cambia_origen(self._carga, d):
                # Mover el corte a otra fecha o turno: se valida y luego se confirma.
                cortes.validar(self.con, d, self.id_actual, cajero_nuevo=d.id_cajero is None)
                if not self.confirmar(self._pregunta_mover(d), si="&Sí, cambiar",
                                      si_por_defecto=True):
                    return
            if self.cajero.nombre() and d.id_cajero is None:
                # Nombre nuevo (RF-14 con alta al vuelo): se registra solo si lo demás es válido.
                cortes.validar(self.con, d, self.id_actual, cajero_nuevo=True)
                d.id_cajero = self.cajero.id_cajero()
            resultado = cortes.guardar(self.con, d, self.id_actual)
        except cortes.CorteDuplicado as e:
            if self.id_actual is not None:
                # Al mover un corte no se abre el otro, para no perder lo que se está editando.
                self._mostrar_error(MSG_OCUPADO)
            elif self.confirmar(str(e), si_por_defecto=True):
                self.editar(e.id_registro)
            return
        except ValueError as e:
            self._mostrar_error(str(e))
            return
        self.aviso.emit(self._texto_guardado(resultado))
        era_nuevo = self.id_actual is None
        fecha = self.fecha.date().toPython()
        self.mes = (fecha.year, fecha.month)
        self.datos_cambiados.emit()  # cajero nuevo, conteo de cortes en catálogos
        self.recargar()
        if era_nuevo:
            self.nuevo(fecha)
            self._siguiente_turno_libre()
        else:
            self.editar(resultado.id_registro)
        self.dialogo.accept()  # en la vista de tabla, la ventana se cierra al guardar

    # --- apoyo ----------------------------------------------------------------
    def _pregunta_mover(self, d: cortes.DatosCorte) -> str:
        antes = date.fromisoformat(self._carga["fecha"]).strftime("%d/%m/%Y")
        despues = d.fecha.strftime("%d/%m/%Y")
        return (f"¿Cambiar este corte del {antes} {self._carga['turno']} "
                f"al {despues} {self.cmb_turno.currentText()}?\n\n"
                "Enter o S para confirmar; Esc o N para regresar.")

    # --- vistas -----------------------------------------------------------------
    def cambiar_vista(self, tabla: bool) -> None:
        """Lateral (lista + formulario) o tabla completa con el formulario en ventana emergente."""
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
        self.tabla.setFocus()  # que los atajos sigan funcionando después de cambiar la vista
        if self.con is not None:
            configuracion.escribir(self.con, CLAVE_VISTA, "tabla" if tabla else "lateral")

    def _pintar_boton_vista(self) -> None:
        """El ícono muestra la vista a la que se cambia."""
        self.btn_vista.setIcon(tema.icono_vista(not self.vista_tabla))
        self.btn_vista.setToolTip(("Ver formulario al lado" if self.vista_tabla
                                   else "Ver tabla completa") + " (Ctrl+T)")

    def _crear_atajos(self) -> None:
        """Teclado (ver docs/proceso-desarrollo.md)."""
        atajos = [("Ctrl+S", self, self.guardar), ("Ctrl+N", self, self._nuevo_desde_boton),
                  ("Ctrl+T", self, self.btn_vista.toggle),
                  ("Alt+Left", self, lambda: self.mover_mes(-1)),
                  ("Alt+Right", self, self._mes_siguiente)]
        for tecla, dueno, accion in atajos:
            # Solo con el foco en esta pantalla, para no chocar con los de la ventana emergente.
            atajo = QShortcut(QKeySequence(tecla), dueno, activated=accion)
            atajo.setContext(Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence("Ctrl+S"), self.dialogo, activated=self.guardar)
        self.dialogo.finished.connect(lambda _: self._regresar_a_tabla())
        # Esc en el formulario lateral cancela (en la ventana emergente la cierra Qt).
        esc = QShortcut(QKeySequence("Esc"), self.marco_form, activated=self._cancelar)
        esc.setContext(Qt.WidgetWithChildrenShortcut)
        # Enter o F2 sobre la tabla abre la fila seleccionada; Supr la elimina (con confirmación).
        for tecla in ("Return", "Enter", "F2"):
            a = QShortcut(QKeySequence(tecla), self.tabla, activated=self._abrir_seleccionada)
            a.setContext(Qt.WidgetShortcut)
        a = QShortcut(QKeySequence("Delete"), self.tabla, activated=self._eliminar)
        a.setContext(Qt.WidgetShortcut)
        # Botones sin "default": Enter en un campo pasa al siguiente, como en Excel.
        for boton in (self.btn_guardar, self.btn_cancelar, self.btn_abrir_existente, self.btn_eliminar):
            boton.setAutoDefault(False)
            boton.setDefault(False)
        for w in self._orden_campos():
            (w.lineEdit() if isinstance(w, QComboBox) and w.isEditable() else w).installEventFilter(self)

    def _orden_campos(self) -> list[QWidget]:
        return [self.fecha, self.cmb_turno, self.cajero, *self._montos(), self.txt_concepto]

    def eventFilter(self, obj, evento) -> bool:
        if (evento.type() == QEvent.KeyPress and evento.key() in (Qt.Key_Return, Qt.Key_Enter)
                and not evento.modifiers() & ~Qt.KeypadModifier):
            campos = self._orden_campos()
            actual = next((w for w in campos if obj is w or obj is getattr(w, "lineEdit", lambda: None)()),
                          None)
            if actual is not None:
                if actual is self.cajero and self.cajero.completer().popup().isVisible():
                    return False  # Enter elige la sugerencia del autocompletado
                if actual is campos[-1]:
                    self.guardar()  # Enter en el último campo guarda
                else:
                    self._enfocar(campos[campos.index(actual) + 1])
                return True
        return super().eventFilter(obj, evento)

    def _enfocar(self, w: QWidget) -> None:
        w.setFocus(Qt.TabFocusReason)
        if isinstance(w, QLineEdit):
            w.selectAll()
        elif isinstance(w, QComboBox) and w.isEditable():
            w.lineEdit().selectAll()
        elif isinstance(w, QDateEdit):
            w.selectAll()

    def _regresar_a_tabla(self) -> None:
        """Al cerrar la ventana emergente, el foco vuelve a la tabla (y sus atajos)."""
        self.window().activateWindow()
        self.tabla.setFocus()

    def _mes_siguiente(self) -> None:
        if self.btn_mes_sig.isEnabled():
            self.mover_mes(1)

    def _abrir_seleccionada(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if filas:
            self._doble_clic(filas[0].row(), 3)

    def _columnas_visibles(self) -> None:
        for c in range(len(COLUMNAS)):
            self.tabla.setColumnHidden(c, not getattr(self, "vista_tabla", False)
                                       and c not in VISTA_LATERAL)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(2, QHeaderView.Stretch)
        cabecera.setSectionResizeMode(9, QHeaderView.Stretch if getattr(self, "vista_tabla", False)
                                      else QHeaderView.ResizeToContents)

    def _nuevo_desde_boton(self) -> None:
        self.nuevo()
        if self.vista_tabla and self.contexto is not None:
            self._abrir_dialogo()

    def _doble_clic(self, fila: int, columna: int = 3) -> None:
        """Abre el corte con el cursor en el dato de la columna donde se hizo doble clic."""
        self.editar(self.tabla.item(fila, 0).data(Qt.UserRole))
        if self.vista_tabla:
            self._abrir_dialogo()
        campo = self._campo_de_columna(columna)
        if campo.isEnabled():
            self._enfocar(campo)
            QTimer.singleShot(0, lambda: self._enfocar(campo))  # tras mostrarse la ventana

    def _campo_de_columna(self, columna: int) -> QWidget:
        campos = {0: self.fecha, 1: self.cmb_turno, 2: self.cajero, 3: self.txt_ventas,
                  4: self.txt_efectivo, 5: self.txt_tarjeta, 6: self.txt_transferencia,
                  7: self.txt_vale, 8: self.txt_salidas, 9: self.txt_concepto}
        return campos.get(columna, self.txt_ventas)  # Diferencia y Faltante: la venta

    def _abrir_dialogo(self) -> None:
        self.dialogo.setWindowTitle(self.lbl_form.text())
        self.dialogo.open()  # ventana modal encima de la tabla; Esc la cierra sin guardar
        self.dialogo.raise_()
        self.dialogo.activateWindow()

    def abrir(self, id_registro: int, columna: int = 3) -> None:
        """Abre un corte desde otra pantalla (Corte del mes, Faltantes de caja)."""
        r = cortes.obtener(self.con, id_registro)
        if r is None or r["id_sucursal"] != self.contexto:
            return
        fecha = date.fromisoformat(r["fecha"])
        self.mes = (fecha.year, fecha.month)
        self.recargar()
        for fila in range(self.tabla.rowCount()):
            if self.tabla.item(fila, 0).data(Qt.UserRole) == id_registro:
                self._doble_clic(fila, columna)
                return

    def _eliminar(self) -> None:
        """Supr en la lista o botón Eliminar: borra el corte seleccionado tras confirmar."""
        filas = self.tabla.selectionModel().selectedRows()
        id_registro = self.tabla.item(filas[0].row(), 0).data(Qt.UserRole) if filas else self.id_actual
        if id_registro is None:
            return
        if self.eliminar_corte(id_registro):
            self.dialogo.reject()
            self.recargar()
            self.nuevo()
            self.tabla.setFocus()

    def _cancelar(self) -> None:
        """Descarta lo escrito; si se estaba capturando, conserva la fecha."""
        self.dialogo.reject()
        self.nuevo(self.fecha.date().toPython() if self.id_actual is None else None)

    def _montos(self) -> list[CampoImporte]:
        return [self.txt_ventas, self.txt_efectivo, self.txt_tarjeta, self.txt_transferencia,
                self.txt_vale, self.txt_salidas]

    def _recalcular(self) -> None:
        """RF-13: diferencia al instante, con color de estado."""
        invalido = next((c for c in self._montos() if not c.es_valido()), None)
        if invalido is not None:
            self._mostrar_error(cortes.MSG_IMPORTE)
            self._pintar_diferencia(None)
            return
        if self.lbl_error.text() == cortes.MSG_IMPORTE:
            self._mostrar_error("")
        valores = {n: c.valor() for n, c in zip(
            ("ventas", "efectivo", "tarjeta", "transferencia", "vale", "salidas"), self._montos())}
        recibido = valores["efectivo"] + valores["tarjeta"] + valores["transferencia"]
        self.lbl_recibido.setText(f"Recibido: {formato_mxn(recibido)}")
        self._pintar_diferencia(calcular_diferencia(**valores))
        con_salida = valores["salidas"] > 0
        self.lbl_concepto.setText("Concepto de la salida *" if con_salida else "Concepto de la salida")

    def _pintar_diferencia(self, diferencia: int | None) -> None:
        if diferencia is None:
            self.lbl_diferencia.setText("—")
            self.lbl_estado.setText("")
            valor = ""
        else:
            e = estado(diferencia)
            self.lbl_diferencia.setText(formato_mxn(diferencia))
            self.lbl_estado.setText(TEXTO_ESTADO[e])
            valor = e.value
        for lbl in (self.lbl_diferencia, self.lbl_estado):
            lbl.setProperty("estado", valor)
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)

    def _revisar_duplicado(self) -> None:
        """RF-10: al elegir turno y fecha avisa si ese corte ya existe (y no es el que se edita)."""
        if self.contexto is None:
            self.aviso_duplicado.hide()
            return
        id_turno = self.cmb_turno.currentData()
        existente = (cortes.buscar(self.con, self.contexto, id_turno, self.fecha.date().toPython())
                     if id_turno is not None else None)
        if existente == self.id_actual:
            existente = None
        self._id_existente = existente
        editando = self.id_actual is not None
        self.lbl_duplicado.setText(MSG_OCUPADO if editando else "Ya hay un corte para este turno y fecha.")
        self.btn_abrir_existente.setVisible(not editando)
        self.aviso_duplicado.setVisible(existente is not None)

    def _abrir_existente(self) -> None:
        if getattr(self, "_id_existente", None) is not None:
            fecha = self.fecha.date().toPython()
            self.mes = (fecha.year, fecha.month)
            self.recargar()
            self.editar(self._id_existente)

    def _siguiente_turno_libre(self) -> None:
        """Después de guardar, deja elegido el siguiente turno sin corte ese día."""
        fecha = self.fecha.date().toPython()
        for i in range(self.cmb_turno.count()):
            if cortes.buscar(self.con, self.contexto, self.cmb_turno.itemData(i), fecha) is None:
                self.cmb_turno.setCurrentIndex(i)
                return

    def _habilitar_edicion(self, si: bool) -> None:
        for w in [self.fecha, self.cmb_turno, self.cajero, self.txt_concepto, self.btn_guardar,
                  *self._montos()]:
            w.setEnabled(si)

    def _texto_guardado(self, g: cortes.Guardado) -> str:
        texto = "Corte guardado."
        if g.faltante == "creado":
            texto += f" Se registró una diferencia de {formato_mxn(g.diferencia)} en Faltantes de caja."
        elif g.faltante == "actualizado":
            texto += f" Se actualizó su incidencia en Faltantes de caja ({formato_mxn(g.diferencia)})."
        elif g.faltante == "quitado":
            texto += " Ya cuadra: se quitó su incidencia de Faltantes de caja."
        return texto

    def _mostrar_error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))
