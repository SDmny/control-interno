"""RF-30 y RF-31: Reportes.

Arriba se elige el tipo de reporte y el mes. A la izquierda, el formulario de llenado de ese
reporte (cuentas por cobrar y por pagar, sueldos, otros informes), con una pestaña por sección
y celdas que se escriben como en Excel. A la derecha, con los íconos de la esquina, las
gráficas del periodo o el historial de documentos generados. "Generar reporte" (Ctrl+G) guarda
lo capturado, avisa si al periodo le faltan datos y arma el Word.
"""
from datetime import date, datetime, timezone
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from control_interno.informes import graficas, informe_financiero
from control_interno.informes.informe_financiero import MESES
from control_interno.informes.secciones import TIPOS, TIPOS_POR_CLAVE, TipoReporte
from control_interno.repos import configuracion, corte_mes, datos_reporte, reportes, resultados
from control_interno.ui import tema
from control_interno.ui.widgets.divisor import Divisor
from control_interno.ui.widgets.tabla_llenado import TablaLlenado

from .base import Pantalla, etiqueta_error, seccion

FILTRO_WORD = "Documentos de Word (*.docx)"
CLAVE_PANEL = "ui_reportes_panel"
CLAVE_CARPETA = "ui_reportes_carpeta"
CLAVE_TIPO = "ui_reportes_tipo"
MSG_SIN_GUARDAR = "Hay cambios sin guardar en los datos del reporte. ¿Desea guardarlos?"
MSG_DESCARTAR = "¿Descartar los cambios que no se han guardado?"
MSG_SIN_SUCURSALES = "Primero agregue sucursales en Catálogos › Sucursales."
MSG_SIN_LLENADO = ("Este reporte no necesita datos de llenado: sale de los cortes diarios y del "
                   "estado de resultados.")
MSG_NO_EXISTE = "El archivo ya no existe en esa ubicación. Puede generarlo otra vez."
PANEL_GRAFICAS, PANEL_HISTORIAL = 0, 1


class Reportes(Pantalla):
    titulo = "Reportes"
    requisitos = "RF-30 y RF-31"
    descripcion = "Informe financiero en Word, formularios de llenado y gráficas del periodo."
    necesita_sucursal = False

    # --- construcción ---------------------------------------------------------
    def construir(self) -> None:
        self.tablas: dict[str, TablaLlenado] = {}
        self.sucio = False
        self.secciones_sucias: set[str] = set()
        self._periodo_cargado: tuple[int, int] | None = None
        self._tipo_cargado: str | None = None
        self.ultimo_generado: str | None = None

        self.cuerpo.addWidget(self._crear_filtros())
        self.contenido = Divisor(self.con, "reportes")
        self.contenido.addWidget(self._crear_llenado())
        self.contenido.addWidget(self._crear_panel())
        self.contenido.setStretchFactor(0, 3)
        self.contenido.setStretchFactor(1, 2)
        self.contenido.recuperar()
        self.cuerpo.addWidget(self.contenido, 1)
        self._crear_atajos()

        if self.con is None:
            return
        guardado = configuracion.leer(self.con, CLAVE_TIPO)
        if guardado in TIPOS_POR_CLAVE:
            self.cmb_tipo.setCurrentIndex([t.clave for t in TIPOS].index(guardado))
        dia = corte_mes.ultimo_dia(self.con, None) or date.today()
        self.poner_periodo(dia.year, dia.month)
        self.mostrar_panel(PANEL_HISTORIAL if configuracion.leer(self.con, CLAVE_PANEL) == "historial"
                           else PANEL_GRAFICAS)
        self.cargar()

    def _crear_filtros(self) -> QFrame:
        marco, capa = seccion()
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.cmb_tipo = QComboBox()
        for t in TIPOS:
            self.cmb_tipo.addItem(t.nombre, t.clave)
        self.cmb_tipo.setToolTip("Tipo de reporte (Ctrl+F)")
        lbl_tipo = QLabel("&Tipo de reporte")
        lbl_tipo.setBuddy(self.cmb_tipo)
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
        lbl_mes = QLabel("&Mes")
        lbl_mes.setBuddy(self.cmb_mes)
        lbl_anio = QLabel("A&ño")
        lbl_anio.setBuddy(self.spn_anio)
        for w in (lbl_tipo, self.cmb_tipo, lbl_mes, self.btn_anterior, self.cmb_mes, lbl_anio,
                  self.spn_anio, self.btn_siguiente):
            fila.addWidget(w)
        fila.addStretch()
        self.btn_generar = QPushButton("&Generar reporte…")
        self.btn_generar.setToolTip("Guardar el reporte en Word (Ctrl+G o Ctrl+P)")
        self.btn_generar.setAutoDefault(False)
        self.btn_generar.clicked.connect(self.generar_con_dialogo)
        fila.addWidget(self.btn_generar)
        capa.addLayout(fila)

        # Portada del cliente (solo para el informe completo)
        self.fila_plantilla = QWidget()
        fp = QHBoxLayout(self.fila_plantilla)
        fp.setContentsMargins(0, 0, 0, 0)
        self.lbl_plantilla = QLabel()
        self.lbl_plantilla.setProperty("rol", "subtitulo")
        self.btn_plantilla = QPushButton("&Portada…")
        self.btn_plantilla.setToolTip("Elegir el Word del cliente cuya portada se usa en el informe completo")
        self.btn_quitar_plantilla = QPushButton("Quitar portada")
        for b in (self.btn_plantilla, self.btn_quitar_plantilla):
            b.setProperty("secundario", True)
            b.setAutoDefault(False)
        self.btn_plantilla.clicked.connect(self._elegir_plantilla)
        self.btn_quitar_plantilla.clicked.connect(lambda: self.poner_plantilla(None))
        fp.addWidget(self.lbl_plantilla, 1)
        fp.addWidget(self.btn_plantilla)
        fp.addWidget(self.btn_quitar_plantilla)
        capa.addWidget(self.fila_plantilla)

        self.lbl_estado = QLabel()
        self.lbl_estado.setProperty("rol", "subtitulo")
        self.lbl_estado.setWordWrap(True)
        capa.addWidget(self.lbl_estado)

        self.cmb_tipo.currentIndexChanged.connect(lambda _: self._al_cambiar_seleccion())
        self.cmb_mes.currentIndexChanged.connect(lambda _: self._al_cambiar_seleccion())
        self.spn_anio.valueChanged.connect(lambda _: self._al_cambiar_seleccion())
        return marco

    def _crear_llenado(self) -> QFrame:
        marco, capa = seccion("Datos de llenado")
        marco.setMinimumWidth(380)
        self.lbl_sin_llenado = QLabel(MSG_SIN_LLENADO)
        self.lbl_sin_llenado.setProperty("rol", "nota")
        self.lbl_sin_llenado.setWordWrap(True)
        capa.addWidget(self.lbl_sin_llenado)
        self.pestanas = QTabWidget()
        self.pestanas.setDocumentMode(True)
        capa.addWidget(self.pestanas, 1)
        self.lbl_ayuda = QLabel()
        self.lbl_ayuda.setProperty("rol", "subtitulo")
        self.lbl_ayuda.setWordWrap(True)
        capa.addWidget(self.lbl_ayuda)
        self.lbl_error = etiqueta_error()
        capa.addWidget(self.lbl_error)

        botones = QHBoxLayout()
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.setToolTip("Guardar los datos de todas las pestañas (Ctrl+S)")
        self.btn_guardar.clicked.connect(self.guardar)
        self.btn_descartar = QPushButton("Descartar")
        self.btn_descartar.setToolTip("Volver a lo guardado (Esc)")
        self.btn_agregar = QPushButton("&Agregar")
        self.btn_agregar.setToolTip("Agregar un renglón: va al renglón vacío del final (Ctrl+N)")
        self.btn_quitar = QPushButton("&Quitar")
        self.btn_quitar.setToolTip("Quitar los renglones seleccionados (Supr)")
        self.btn_copiar = QPushButton("&Copiar mes anterior")
        self.btn_copiar.setToolTip("Traer los renglones del mes anterior a esta pestaña (Ctrl+Shift+C)")
        for b in (self.btn_descartar, self.btn_agregar, self.btn_quitar, self.btn_copiar):
            b.setProperty("secundario", True)
        for b in (self.btn_guardar, self.btn_descartar, self.btn_agregar, self.btn_quitar, self.btn_copiar):
            b.setAutoDefault(False)
            botones.addWidget(b)
        botones.addStretch()
        self.btn_descartar.clicked.connect(self.descartar)
        self.btn_agregar.clicked.connect(lambda: self.tabla_actual() and self.tabla_actual().ir_a_nuevo())
        self.btn_quitar.clicked.connect(lambda: self.tabla_actual() and self.tabla_actual().quitar_seleccionados())
        self.btn_copiar.clicked.connect(self.copiar_mes_anterior)
        self.botones_llenado = [self.btn_guardar, self.btn_descartar, self.btn_agregar,
                                self.btn_quitar, self.btn_copiar]
        capa.addLayout(botones)
        self.pestanas.currentChanged.connect(lambda _: self._pintar_ayuda())
        return marco

    def _crear_panel(self) -> QFrame:
        marco, capa = seccion()
        marco.setMinimumWidth(340)
        barra = QHBoxLayout()
        self.lbl_panel = QLabel()
        self.lbl_panel.setProperty("rol", "titulo_seccion")
        barra.addWidget(self.lbl_panel)
        barra.addStretch()
        self.grupo_panel = QButtonGroup(self)
        self.grupo_panel.setExclusive(True)
        self.btn_graficas = QPushButton()
        self.btn_graficas.setIcon(tema.icono_grafica())
        self.btn_graficas.setToolTip("Ver gráficas (Ctrl+Shift+G)")
        self.btn_historial = QPushButton()
        self.btn_historial.setIcon(tema.icono_historial())
        self.btn_historial.setToolTip("Ver documentos generados (Ctrl+H)")
        for i, b in enumerate((self.btn_graficas, self.btn_historial)):
            b.setProperty("secundario", True)
            b.setCheckable(True)
            b.setIconSize(QSize(20, 20))
            b.setFixedWidth(44)
            b.setAutoDefault(False)
            self.grupo_panel.addButton(b, i)
            barra.addWidget(b)
        self.grupo_panel.idClicked.connect(self.mostrar_panel)
        capa.addLayout(barra)

        self.paneles = QStackedWidget()
        self.paneles.addWidget(self._crear_graficas())
        self.paneles.addWidget(self._crear_historial())
        capa.addWidget(self.paneles, 1)
        return marco

    def _crear_graficas(self) -> QWidget:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

        self._Lienzo = FigureCanvasQTAgg
        w = QWidget()
        capa = QVBoxLayout(w)
        capa.setContentsMargins(0, 0, 0, 0)
        fila = QHBoxLayout()
        self.cmb_grafica = QComboBox()
        for clave, nombre in graficas.TIPOS:
            self.cmb_grafica.addItem(nombre, clave)
        lbl = QLabel("G&ráfica")
        lbl.setBuddy(self.cmb_grafica)
        self.btn_imagen = QPushButton("Guardar &imagen…")
        self.btn_imagen.setProperty("secundario", True)
        self.btn_imagen.setAutoDefault(False)
        self.btn_imagen.setToolTip("Guardar la gráfica como imagen PNG")
        self.btn_imagen.clicked.connect(self._guardar_imagen)
        fila.addWidget(lbl)
        fila.addWidget(self.cmb_grafica, 1)
        fila.addWidget(self.btn_imagen)
        capa.addLayout(fila)
        self.capa_lienzo = QVBoxLayout()
        capa.addLayout(self.capa_lienzo, 1)
        self.lienzo = None
        self.figura = None
        self.cmb_grafica.currentIndexChanged.connect(lambda _: self.pintar_grafica())
        return w

    def _crear_historial(self) -> QWidget:
        w = QWidget()
        capa = QVBoxLayout(w)
        capa.setContentsMargins(0, 0, 0, 0)
        self.tabla_historial = QTableWidget(0, 4)
        self.tabla_historial.setHorizontalHeaderLabels(["Generado", "Reporte", "Periodo", "Archivo"])
        self.tabla_historial.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla_historial.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla_historial.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla_historial.setShowGrid(False)
        self.tabla_historial.verticalHeader().hide()
        cab = self.tabla_historial.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeToContents)
        cab.setStretchLastSection(True)
        self.tabla_historial.cellDoubleClicked.connect(lambda r, _c: self.abrir_documento(r))
        capa.addWidget(self.tabla_historial, 1)
        fila = QHBoxLayout()
        self.btn_abrir = QPushButton("A&brir documento")
        self.btn_abrir.setToolTip("Abrir el documento seleccionado (Enter)")
        self.btn_carpeta = QPushButton("Abrir carpe&ta")
        for b in (self.btn_abrir, self.btn_carpeta):
            b.setProperty("secundario", True)
            b.setAutoDefault(False)
            fila.addWidget(b)
        fila.addStretch()
        self.btn_abrir.clicked.connect(lambda: self.abrir_documento(self.tabla_historial.currentRow()))
        self.btn_carpeta.clicked.connect(lambda: self.abrir_documento(self.tabla_historial.currentRow(),
                                                                      carpeta=True))
        capa.addLayout(fila)
        return w

    def _crear_atajos(self) -> None:
        atajos = [("Ctrl+G", self.generar_con_dialogo), ("Ctrl+P", self.generar_con_dialogo),
                  ("Ctrl+F", self.enfocar_filtros),
                  ("Ctrl+S", self.guardar), ("Ctrl+N", lambda: self.btn_agregar.click()),
                  ("Ctrl+Shift+C", self.copiar_mes_anterior),
                  ("Ctrl+Shift+G", lambda: self.mostrar_panel(PANEL_GRAFICAS)),
                  ("Ctrl+H", lambda: self.mostrar_panel(PANEL_HISTORIAL)),
                  ("Ctrl+PgDown", lambda: self._mover_pestana(1)),
                  ("Ctrl+PgUp", lambda: self._mover_pestana(-1)),
                  ("Alt+Left", lambda: self.mover_mes(-1)), ("Alt+Right", lambda: self.mover_mes(1))]
        for tecla, accion in atajos:
            a = QShortcut(QKeySequence(tecla), self, activated=accion)
            a.setContext(Qt.WidgetWithChildrenShortcut)
        esc = QShortcut(QKeySequence("Esc"), self.pestanas, activated=self.descartar)
        esc.setContext(Qt.WidgetWithChildrenShortcut)
        for tecla in ("Return", "Enter"):
            a = QShortcut(QKeySequence(tecla), self.tabla_historial,
                          activated=lambda: self.abrir_documento(self.tabla_historial.currentRow()))
            a.setContext(Qt.WidgetShortcut)

    # --- periodo y tipo ---------------------------------------------------------
    @property
    def anio(self) -> int:
        return self.spn_anio.value()

    @property
    def mes(self) -> int:
        return self.cmb_mes.currentData()

    @property
    def tipo(self) -> TipoReporte:
        return TIPOS_POR_CLAVE[self.cmb_tipo.currentData()]

    @property
    def periodo(self) -> str:
        return datos_reporte.periodo(self.anio, self.mes)

    def poner_periodo(self, anio: int, mes: int) -> None:
        for w in (self.spn_anio, self.cmb_mes):
            w.blockSignals(True)
        self.spn_anio.setValue(anio)
        self.cmb_mes.setCurrentIndex(mes - 1)
        for w in (self.spn_anio, self.cmb_mes):
            w.blockSignals(False)

    def elegir_tipo(self, clave: str) -> None:
        self.cmb_tipo.setCurrentIndex([t.clave for t in TIPOS].index(clave))

    def mover_mes(self, paso: int) -> None:
        total = self.anio * 12 + self.mes - 1 + paso
        anio, mes = total // 12, total % 12 + 1
        if not self._puede_dejar():
            return
        self.poner_periodo(anio, mes)
        self.cargar()

    def _al_cambiar_seleccion(self) -> None:
        """Cambió el tipo, el mes o el año desde los controles."""
        if self._periodo_cargado is None:
            return
        if not self._puede_dejar():
            self._regresar_seleccion()
            return
        self.cargar()

    def _regresar_seleccion(self) -> None:
        anio, mes = self._periodo_cargado
        self.poner_periodo(anio, mes)
        self.cmb_tipo.blockSignals(True)
        self.elegir_tipo(self._tipo_cargado)
        self.cmb_tipo.blockSignals(False)

    def _puede_dejar(self) -> bool:
        """Antes de cambiar de periodo o de tipo: si hay cambios, pregunta si se guardan."""
        if not self.sucio:
            return True
        if self.confirmar(MSG_SIN_GUARDAR, si="&Sí, guardar", si_por_defecto=True):
            return self.guardar()
        self.sucio = False
        return True

    def al_cambiar_contexto(self) -> None:
        if self.con is not None and self._periodo_cargado is not None:
            self.pintar_grafica()

    def recargar(self) -> None:
        if self.con is not None and self._periodo_cargado is not None:
            self._pintar_estado()
            self.pintar_grafica()
            self.cargar_historial()

    # --- carga ------------------------------------------------------------------
    def cargar(self) -> None:
        """Lee los datos del tipo y el periodo elegidos: formulario, estado, gráfica e historial."""
        tipo = self.tipo
        self._periodo_cargado = (self.anio, self.mes)
        self._tipo_cargado = tipo.clave
        configuracion.escribir(self.con, CLAVE_TIPO, tipo.clave)
        actual = self.pestanas.tabText(self.pestanas.currentIndex()) if self.pestanas.count() else None
        self.pestanas.clear()
        self.tablas = {}
        for s in tipo.de_llenado():
            tabla = TablaLlenado(s)
            tabla.cargar(datos_reporte.listar(self.con, self.periodo, s.clave))
            tabla.cambio.connect(self._al_editar)
            self.tablas[s.clave] = tabla
            self.pestanas.addTab(tabla, s.titulo)
            if s.titulo == actual:
                self.pestanas.setCurrentWidget(tabla)
        hay = bool(self.tablas)
        self.pestanas.setVisible(hay)
        self.lbl_sin_llenado.setVisible(not hay)
        self.lbl_ayuda.setVisible(hay)
        cerrado = resultados.mes_cerrado(self.con, self.anio, self.mes)
        for b in self.botones_llenado:
            b.setEnabled(hay and not cerrado)
        for t in self.tablas.values():
            if cerrado:
                t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sucio = False
        self.secciones_sucias: set[str] = set()
        self._mostrar_error("")
        self._pintar_ayuda()
        self.fila_plantilla.setVisible(tipo.completo)
        self._pintar_plantilla()
        self._pintar_estado()
        self.pintar_grafica()
        self.cargar_historial()

    def _pintar_ayuda(self) -> None:
        tabla = self.tabla_actual()
        if tabla is None:
            self.lbl_ayuda.setText("")
            return
        texto = tabla.seccion.ayuda
        if resultados.mes_cerrado(self.con, self.anio, self.mes):
            texto = resultados.MSG_CERRADO
        self.lbl_ayuda.setText(texto + " Escriba en la celda; Enter pasa a la siguiente.")

    def faltantes(self) -> dict[int, list[str]]:
        return reportes.meses_faltantes(self.con, self.anio, self.mes, self.tipo.secciones)

    def _pintar_estado(self) -> None:
        nombre_mes = f"{MESES[self.mes - 1].capitalize()} {self.anio}"
        if not self._hay_sucursales():
            self.lbl_estado.setText(MSG_SIN_SUCURSALES)
            return
        faltan = self.faltantes()
        if faltan:
            meses = ", ".join(MESES[m - 1].capitalize() for m in faltan)
            texto = f"{nombre_mes}: faltan datos en {meses}. El reporte los resaltará."
        else:
            texto = f"{nombre_mes}: el periodo está completo."
        if self.contexto is not None:
            texto += " El reporte siempre incluye todas las sucursales; las gráficas muestran la sucursal elegida."
        self.lbl_estado.setText(texto)

    def _hay_sucursales(self) -> bool:
        return self.con.execute("SELECT 1 FROM sucursal WHERE activa = 1 LIMIT 1").fetchone() is not None

    # --- formulario de llenado (RF-31) ------------------------------------------
    def tabla_actual(self) -> TablaLlenado | None:
        w = self.pestanas.currentWidget()
        return w if isinstance(w, TablaLlenado) else None

    def _mover_pestana(self, paso: int) -> None:
        if self.pestanas.count():
            self.pestanas.setCurrentIndex((self.pestanas.currentIndex() + paso) % self.pestanas.count())
            self.pestanas.currentWidget().setFocus(Qt.ShortcutFocusReason)

    def _al_editar(self) -> None:
        self.sucio = True
        tabla = self.sender()
        if isinstance(tabla, TablaLlenado):
            self.secciones_sucias.add(tabla.seccion.clave)
            _, errores = datos_reporte.validar(tabla.textos())
            tabla.marcar_errores(errores)
            self._mostrar_error(errores[0].mensaje if errores else "")
        self._pintar_titulos()

    def _pintar_titulos(self) -> None:
        for i in range(self.pestanas.count()):
            tabla = self.pestanas.widget(i)
            marca = " •" if tabla.seccion.clave in self.secciones_sucias else ""
            self.pestanas.setTabText(i, tabla.seccion.titulo + marca)

    def validar_todo(self) -> dict[str, list] | None:
        """Renglones listos para guardar, o None si alguna pestaña tiene errores (se marca)."""
        salida = {}
        for clave, tabla in self.tablas.items():
            renglones, errores = datos_reporte.validar(tabla.textos())
            tabla.marcar_errores(errores)
            if errores:
                self.pestanas.setCurrentWidget(tabla)
                e = errores[0]
                tabla.setCurrentCell(e.fila, tabla.columna(e.campo) or 0)
                tabla.setFocus()
                self._mostrar_error(e.mensaje)
                return None
            salida[clave] = renglones
        return salida

    def guardar(self) -> bool:
        """Ctrl+S: guarda todas las pestañas del reporte en una transacción."""
        if not self.tablas:
            return True
        if resultados.mes_cerrado(self.con, self.anio, self.mes):
            self.mostrar_aviso(resultados.MSG_CERRADO)
            return False
        datos = self.validar_todo()
        if datos is None:
            return False
        try:
            datos_reporte.guardar_secciones(self.con, self.periodo, datos)
        except Exception:  # noqa: BLE001 - cualquier fallo de la base deja todo como estaba
            self._mostrar_error("No se pudieron guardar los datos. Intente nuevamente.")
            return False
        self.sucio = False
        self.secciones_sucias.clear()
        self._mostrar_error("")
        self._pintar_titulos()
        self.aviso.emit(f"Datos del reporte guardados ({MESES[self.mes - 1].capitalize()} {self.anio}).")
        return True

    def descartar(self) -> None:
        if not self.sucio or not self.confirmar(MSG_DESCARTAR, si="&Sí, descartar"):
            return
        self.cargar()

    def copiar_mes_anterior(self) -> None:
        tabla = self.tabla_actual()
        if tabla is None or resultados.mes_cerrado(self.con, self.anio, self.mes):
            return
        origen = datos_reporte.periodo_anterior(self.periodo)
        filas = datos_reporte.listar(self.con, origen, tabla.seccion.clave)
        if not filas:
            self.mostrar_aviso(f"El mes anterior no tiene datos en {tabla.seccion.titulo}.")
            return
        actuales = tabla.renglones_con_datos()
        if actuales and not self.confirmar(
                f"Se reemplazarán los {actuales} renglones de {tabla.seccion.titulo} con los "
                f"{len(filas)} del mes anterior. ¿Continuar?"):
            return
        tabla.cargar(filas)
        self.sucio = True
        self.secciones_sucias.add(tabla.seccion.clave)
        self._pintar_titulos()
        self.aviso.emit(f"{len(filas)} renglones copiados del mes anterior. Revise y guarde (Ctrl+S).")

    def _mostrar_error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))

    # --- portada del cliente ----------------------------------------------------
    def _pintar_plantilla(self) -> None:
        ruta = configuracion.leer(self.con, "plantilla_informe")
        if ruta and Path(ruta).exists():
            self.lbl_plantilla.setText(f"Portada: {Path(ruta).name}")
        elif ruta:
            self.lbl_plantilla.setText(f"No se encuentra la portada {Path(ruta).name}; se usará una sencilla.")
        else:
            self.lbl_plantilla.setText("Portada sencilla. Elija el Word del cliente para usar su portada.")
        self.btn_quitar_plantilla.setEnabled(bool(ruta))

    def poner_plantilla(self, ruta: str | None) -> None:
        configuracion.escribir(self.con, "plantilla_informe", ruta or "")
        self._pintar_plantilla()

    def _elegir_plantilla(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Portada del informe", "", FILTRO_WORD)
        if ruta:
            self.poner_plantilla(ruta)

    # --- generar (RF-30) --------------------------------------------------------
    def preparar(self) -> bool:
        """Antes de generar: datos obligatorios y llenado guardado."""
        if not self._hay_sucursales():
            self.mostrar_aviso(MSG_SIN_SUCURSALES)
            return False
        if self.sucio and not self.guardar():
            return False
        return True

    def generar(self, ruta: str, avisar_incompleto: bool = True) -> str | None:
        """Guarda el .docx en ruta. Si faltan datos pregunta si se genera resaltándolos."""
        if not self.preparar():
            return None
        faltan = self.faltantes()
        if faltan and avisar_incompleto:
            detalle = "\n".join(f"• {MESES[m - 1].capitalize()}: {'; '.join(d)}" for m, d in faltan.items())
            if not self.confirmar(f"{reportes.MSG_INCOMPLETO}\n\n{detalle}\n\n¿Desea continuar?",
                                  si="&Sí, generar", si_por_defecto=True):
                return None
        try:
            informe_financiero.generar(self.con, self.anio, self.mes, ruta, tipo=self.tipo)
        except PermissionError:
            self.mostrar_aviso("No se pudo guardar el documento. Si está abierto en Word, ciérrelo e "
                               "intente de nuevo.")
            return None
        except OSError as e:
            self.mostrar_aviso(f"No se pudo guardar el documento: {e.strerror or e}")
            return None
        configuracion.escribir(self.con, CLAVE_CARPETA, str(Path(ruta).parent))
        self.ultimo_generado = ruta
        self.cargar_historial()
        self.aviso.emit(f"Reporte guardado en {ruta}")
        return ruta

    def nombre_sugerido(self) -> str:
        return f"{self.tipo.nombre} {MESES[self.mes - 1].capitalize()} {self.anio}.docx"

    def generar_con_dialogo(self) -> None:
        if not self.preparar():
            return
        carpeta = configuracion.leer(self.con, CLAVE_CARPETA) or ""
        inicial = str(Path(carpeta) / self.nombre_sugerido()) if carpeta else self.nombre_sugerido()
        ruta, _ = QFileDialog.getSaveFileName(self, "Generar reporte", inicial, FILTRO_WORD)
        if not ruta:
            return
        if not ruta.lower().endswith(".docx"):
            ruta += ".docx"
        if self.generar(ruta) and self.confirmar("Documento generado. ¿Desea abrirlo?", si="&Sí, abrir",
                                                  si_por_defecto=True):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(ruta))))

    # --- panel derecho: gráficas e historial ------------------------------------
    def mostrar_panel(self, indice: int) -> None:
        self.paneles.setCurrentIndex(indice)
        self.grupo_panel.button(indice).setChecked(True)
        self.lbl_panel.setText("Gráficas" if indice == PANEL_GRAFICAS else "Documentos generados")
        if self.con is not None:
            configuracion.escribir(self.con, CLAVE_PANEL,
                                   "historial" if indice == PANEL_HISTORIAL else "graficas")
        destino = self.cmb_grafica if indice == PANEL_GRAFICAS else self.tabla_historial
        if self.isVisible():
            destino.setFocus(Qt.ShortcutFocusReason)

    def pintar_grafica(self) -> None:
        if self.con is None:
            return
        nombre = "la empresa"
        if self.contexto is not None:
            fila = self.con.execute("SELECT nombre FROM sucursal WHERE id_sucursal = ?",
                                    (self.contexto,)).fetchone()
            nombre = fila[0] if fila else nombre
        self.figura = graficas.construir(self.con, self.cmb_grafica.currentData(), self.anio, self.mes,
                                         self.contexto, nombre)
        if self.lienzo is not None:
            self.capa_lienzo.removeWidget(self.lienzo)
            self.lienzo.setParent(None)  # que desaparezca ya, sin esperar al ciclo de eventos
            self.lienzo.deleteLater()
        self.lienzo = self._Lienzo(self.figura)
        self.lienzo.setMinimumHeight(170)  # cabe en 1366 × 768
        self.capa_lienzo.addWidget(self.lienzo)

    def _guardar_imagen(self) -> None:
        if self.figura is None:
            return
        nombre = f"{self.cmb_grafica.currentText()} {MESES[self.mes - 1].capitalize()} {self.anio}.png"
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar gráfica", nombre, "Imagen PNG (*.png)")
        if ruta:
            if not ruta.lower().endswith(".png"):
                ruta += ".png"
            self.figura.savefig(ruta, dpi=200, facecolor="white")
            self.aviso.emit(f"Gráfica guardada en {ruta}")

    def cargar_historial(self) -> None:
        filas = reportes.historial(self.con)
        self.tabla_historial.setRowCount(len(filas))
        for r, f in enumerate(filas):
            tipo = TIPOS_POR_CLAVE.get(f["tipo"])
            anio, mes = int(f["periodo"][:4]), int(f["periodo"][5:7])
            ruta = Path(f["ruta_archivo"])
            textos = [_fecha_local(f["fecha"]), tipo.nombre if tipo else f["tipo"],
                      f"{MESES[mes - 1].capitalize()} {anio}", ruta.name]
            for c, texto in enumerate(textos):
                item = QTableWidgetItem(texto)
                if c == 0:
                    item.setData(Qt.UserRole, str(ruta))
                if c == 3:
                    item.setToolTip(str(ruta))
                    if not ruta.exists():
                        item.setText(f"{ruta.name} (no se encuentra)")
                        item.setForeground(QBrush(QColor(tema.COLORES["texto_suave"])))
                self.tabla_historial.setItem(r, c, item)
        if filas:
            self.tabla_historial.selectRow(0)

    def abrir_documento(self, fila: int, carpeta: bool = False) -> bool:
        if fila < 0 or fila >= self.tabla_historial.rowCount():
            return False
        ruta = Path(self.tabla_historial.item(fila, 0).data(Qt.UserRole))
        destino = ruta.parent if carpeta else ruta
        if not destino.exists():
            self.mostrar_aviso(MSG_NO_EXISTE)
            return False
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(destino)))
        return True

    def enfocar_filtros(self) -> None:
        self.cmb_tipo.setFocus(Qt.ShortcutFocusReason)


def _fecha_local(texto: str) -> str:
    """La base guarda la hora en UTC (CURRENT_TIMESTAMP); se muestra en la hora de la computadora."""
    try:
        utc = datetime.fromisoformat(texto).replace(tzinfo=timezone.utc)
    except ValueError:
        return texto
    return utc.astimezone().strftime("%d/%m/%Y %H:%M")

