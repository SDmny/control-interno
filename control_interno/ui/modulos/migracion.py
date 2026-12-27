"""RF-32 y RF-33: importar los libros de Excel (actuales o plantilla) y exportar cortes.

Arriba, importar: lista de archivos a la izquierda y vista previa del elegido a la derecha
(filas válidas, filas con error, cortes que ya existen y columnas sin asignar).
Abajo, exportar: cortes de un periodo con el formato del libro actual, o la plantilla vacía;
o los catálogos (sucursales, turnos y cajeros) con su propia plantilla.

La lógica vive en importacion/proceso.py; aquí solo se muestra y se piden confirmaciones.
Los métodos agregar(), importar(), exportar_errores(), exportar() y descargar_plantilla()
reciben las rutas ya elegidas para poder probarlos sin diálogos.
"""
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from control_interno import NOMBRE_APP
from control_interno.importacion import excel_catalogos, excel_cortes, proceso
from control_interno.informes import exportar_excel
from control_interno.repos import mapeos
from control_interno.ui import tema

from .base import Pantalla, etiqueta_error, seccion

FILTRO_EXCEL = "Libros de Excel (*.xlsx)"


def _tabla(columnas: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setShowGrid(False)
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(len(columnas) - 1, QHeaderView.Stretch)
    return t


class Migracion(Pantalla):
    titulo = "Importar y exportar"
    requisitos = "RF-32 y RF-33"
    descripcion = ("Traiga sus libros de Excel actuales o una plantilla llena, y exporte los cortes "
                   "con el mismo formato o los catálogos para corregirlos y volver a importarlos.")

    def construir(self) -> None:
        self.archivos: list[proceso.Archivo] = []
        # Todo va dentro de un área con desplazamiento para que quepa en ventanas bajas.
        contenido = QWidget()
        contenido.setObjectName("contenidoDesplazable")
        self.capa = QVBoxLayout(contenido)
        self.capa.setContentsMargins(0, 0, 4, 0)
        self.capa.setSpacing(14)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(contenido)
        area.viewport().setAutoFillBackground(False)
        contenido.setAutoFillBackground(False)
        self.cuerpo.addWidget(area, 1)
        self._construir_importar()
        self._construir_exportar()
        self._pintar_lista()

    # --- construcción -----------------------------------------------------------
    def _construir_importar(self) -> None:
        fila = QHBoxLayout()
        fila.setSpacing(14)

        marco_lista, capa_lista = seccion("1. Archivos a importar")
        self.lista = QListWidget()
        self.lista.currentRowChanged.connect(lambda _: self._pintar_detalle())
        capa_lista.addWidget(self.lista, 1)
        botones = QHBoxLayout()
        self.btn_agregar = QPushButton("Agregar archivos…")
        self.btn_agregar.clicked.connect(self._elegir_archivos)
        botones.addWidget(self.btn_agregar)
        self.btn_quitar = QPushButton("Quitar")
        self.btn_quitar.setProperty("secundario", True)
        self.btn_quitar.clicked.connect(self.quitar)
        botones.addWidget(self.btn_quitar)
        botones.addStretch()
        capa_lista.addLayout(botones)
        izquierda = QVBoxLayout()
        izquierda.setSpacing(14)
        izquierda.addWidget(marco_lista, 1)
        fila.addLayout(izquierda, 2)

        marco_det, capa_det = seccion("2. Vista previa")
        marco_det.setMinimumWidth(420)
        self.lbl_detalle = QLabel()
        self.lbl_detalle.setWordWrap(True)
        self.lbl_detalle.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        capa_det.addWidget(self.lbl_detalle)
        self.lbl_problema = etiqueta_error()
        capa_det.addWidget(self.lbl_problema)
        self.tabla_errores = _tabla(["Hoja", "Fila", "Sucursal", "Turno", "Error"])
        self.tabla_errores.setMinimumHeight(110)
        capa_det.addWidget(self.tabla_errores, 1)

        # Mapeo de columnas que no se reconocieron (RF-33)
        self.caja_mapeo = QVBoxLayout()
        self.lbl_mapeo = QLabel("Columnas que no se reconocieron. Indique a qué campo corresponden; "
                                "el mapeo se guarda para los demás archivos.")
        self.lbl_mapeo.setWordWrap(True)
        self.lbl_mapeo.setProperty("rol", "subtitulo")
        self.caja_mapeo.addWidget(self.lbl_mapeo)
        self.tabla_mapeo = _tabla(["Encabezado en Excel", "Campo del sistema"])
        self.tabla_mapeo.setMinimumHeight(110)
        self.tabla_mapeo.setMaximumHeight(170)
        self.tabla_mapeo.verticalHeader().setDefaultSectionSize(38)
        self.caja_mapeo.addWidget(self.tabla_mapeo)
        fila_mapeo = QHBoxLayout()
        self.btn_mapeo = QPushButton("Guardar mapeo y volver a leer")
        self.btn_mapeo.setProperty("secundario", True)
        self.btn_mapeo.clicked.connect(self.guardar_mapeo)
        fila_mapeo.addWidget(self.btn_mapeo)
        fila_mapeo.addStretch()
        self.caja_mapeo.addLayout(fila_mapeo)
        capa_det.addLayout(self.caja_mapeo)
        capa_det.addStretch()  # sin tabla visible, el texto queda arriba
        fila.addWidget(marco_det, 3)
        self.capa.addLayout(fila)

        marco_conf, capa_conf = seccion("3. Confirmar")
        self.lbl_existentes = QLabel()
        self.lbl_existentes.setWordWrap(True)
        capa_conf.addWidget(self.lbl_existentes)
        opciones = QVBoxLayout()
        self.rb_omitir = QRadioButton("Omitir los cortes que ya existen")
        self.rb_reemplazar = QRadioButton("Reemplazarlos con los del archivo")
        self.rb_omitir.setChecked(True)
        grupo = QButtonGroup(self)
        grupo.addButton(self.rb_omitir)
        grupo.addButton(self.rb_reemplazar)
        opciones.addWidget(self.rb_omitir)
        opciones.addWidget(self.rb_reemplazar)
        capa_conf.addLayout(opciones)
        acciones = QHBoxLayout()
        self.btn_importar = QPushButton("Importar")
        self.btn_importar.clicked.connect(self.importar)
        acciones.addWidget(self.btn_importar)
        self.btn_errores = QPushButton("Exportar filas con error…")
        self.btn_errores.setProperty("secundario", True)
        self.btn_errores.clicked.connect(self._elegir_salida_errores)
        acciones.addWidget(self.btn_errores)
        acciones.addStretch()
        capa_conf.addLayout(acciones)
        self.lbl_resultado = QLabel()
        self.lbl_resultado.setWordWrap(True)
        capa_conf.addWidget(self.lbl_resultado)
        self.lbl_error = etiqueta_error()
        capa_conf.addWidget(self.lbl_error)
        izquierda.addWidget(marco_conf)

    def _construir_exportar(self) -> None:
        marco, capa = seccion("Exportar")
        form = QFormLayout()
        form.setHorizontalSpacing(12)
        hoy = date.today()
        self.cmb_tabla = QComboBox()
        self.cmb_tabla.addItem("Cortes de caja (formato del libro actual)", proceso.CORTES)
        self.cmb_tabla.addItem("Catálogos (sucursales, turnos y cajeros)", proceso.CATALOGOS)
        self.cmb_tabla.currentIndexChanged.connect(lambda _: self._ajustar_exportar())
        form.addRow("Datos", self.cmb_tabla)
        periodo = QHBoxLayout()
        self.spn_anio = QSpinBox()
        self.spn_anio.setRange(2000, 2100)
        self.spn_anio.setValue(hoy.year)
        self.spn_anio.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spn_anio.setFixedWidth(80)
        periodo.setSpacing(8)
        periodo.addWidget(self.spn_anio)
        self.cmb_desde = QComboBox()
        self.cmb_hasta = QComboBox()
        for cmb in (self.cmb_desde, self.cmb_hasta):
            cmb.addItems(exportar_excel.MESES)
            cmb.setCurrentIndex(hoy.month - 1)
        periodo.addWidget(QLabel("de"))
        periodo.addWidget(self.cmb_desde)
        periodo.addWidget(QLabel("a"))
        periodo.addWidget(self.cmb_hasta)
        periodo.addStretch()
        self.lbl_periodo = QLabel("Periodo")
        form.addRow(self.lbl_periodo, periodo)
        self._periodo = [self.lbl_periodo, self.spn_anio, self.cmb_desde, self.cmb_hasta]
        capa.addLayout(form)
        botones = QHBoxLayout()
        self.btn_exportar = QPushButton("Exportar…")
        self.btn_exportar.clicked.connect(self._elegir_salida_exportar)
        botones.addWidget(self.btn_exportar)
        self.btn_plantilla = QPushButton("Descargar plantilla vacía…")
        self.btn_plantilla.setProperty("secundario", True)
        self.btn_plantilla.clicked.connect(self._elegir_salida_plantilla)
        botones.addWidget(self.btn_plantilla)
        botones.addStretch()
        capa.addLayout(botones)
        self.lbl_error_exportar = etiqueta_error()
        capa.addWidget(self.lbl_error_exportar)
        self.capa.addWidget(marco)
        self.capa.addStretch()
        self._ajustar_exportar()

    def exporta_catalogos(self) -> bool:
        return self.cmb_tabla.currentData() == proceso.CATALOGOS

    def _ajustar_exportar(self) -> None:
        """Los catálogos no tienen periodo; cada tipo explica su plantilla."""
        catalogos = self.exporta_catalogos()
        for w in self._periodo:
            w.setEnabled(not catalogos)
        if catalogos:
            self.btn_exportar.setToolTip("Sucursales, turnos y cajeros actuales, en la plantilla "
                                         "de catálogos (se puede corregir y volver a importar).")
            self.btn_plantilla.setToolTip("Hojas Sucursales, Turnos y Cajeros vacías, con listas "
                                          "desplegables e instrucciones de llenado.")
        else:
            self.btn_exportar.setToolTip("Cortes del periodo con el formato del libro actual.")
            self.btn_plantilla.setToolTip("Un mes (el de «de») con sus sucursales y turnos, sin "
                                          "datos, e instrucciones de llenado.")

    # --- importar -------------------------------------------------------------
    def agregar(self, rutas: list[str | Path]) -> None:
        mapeo = mapeos.obtener(self.con)
        ya = {a.ruta for a in self.archivos}
        nuevas = [r for r in dict.fromkeys(map(Path, rutas)) if r not in ya]
        with self._progreso("Leyendo los archivos…") as avanzar:
            for i, ruta in enumerate(nuevas):
                avanzar(i, len(nuevas))
                self.archivos.append(proceso.analizar(self.con, ruta, mapeo))
        self.lbl_resultado.clear()
        self._mostrar_error("")
        self._pintar_lista()
        if self.archivos:
            self.lista.setCurrentRow(len(self.archivos) - 1)

    def quitar(self) -> None:
        fila = self.lista.currentRow()
        if 0 <= fila < len(self.archivos):
            del self.archivos[fila]
            self._pintar_lista()

    def releer(self) -> None:
        """Vuelve a analizar todo (cambió el mapeo o la base)."""
        actual = self.lista.currentRow()
        mapeo = mapeos.obtener(self.con)
        self.archivos = [proceso.analizar(self.con, a.ruta, mapeo) for a in self.archivos]
        self._pintar_lista()
        if 0 <= actual < len(self.archivos):
            self.lista.setCurrentRow(actual)

    def guardar_mapeo(self) -> None:
        asignaciones = {}
        for r in range(self.tabla_mapeo.rowCount()):
            combo = self.tabla_mapeo.cellWidget(r, 1)
            if combo.currentData():
                asignaciones[self.tabla_mapeo.item(r, 0).text()] = combo.currentData()
        if not asignaciones:
            self._mostrar_error("Elija el campo de al menos una columna.")
            return
        mapeos.guardar(self.con, asignaciones)
        self.aviso.emit("Mapeo guardado.")
        self._mostrar_error("")
        self.releer()

    def importar(self) -> proceso.Resumen | None:
        aceptados = [a for a in self.archivos if not a.rechazado]
        if not aceptados:
            self._mostrar_error("No hay archivos que se puedan importar.")
            return None
        reemplazar = self.rb_reemplazar.isChecked()
        existentes = sum(a.existentes for a in aceptados)
        if reemplazar and existentes and not self.confirmar(
                f"Cortes que se reemplazarán con los del archivo: {existentes}. ¿Continuar?"):
            return None
        try:
            with self._progreso("Importando los registros…") as avanzar:
                resumen = proceso.importar(self.con, self.archivos, reemplazar, avanzar)
        except ValueError as e:  # ej. falta registrar la empresa
            self._mostrar_error(f"{e} No se modificó ningún registro.")
            return None
        except Exception as e:  # cualquier otro fallo: la transacción ya se deshizo
            self._mostrar_error(f"No se pudo importar: {e}. No se modificó ningún registro.")
            return None
        self._mostrar_error("")
        self.lbl_resultado.setText(resumen.texto)
        self.aviso.emit("Importación terminada.")
        self.datos_cambiados.emit()
        # Se quedan en la lista solo los que tienen errores, para exportarlos y corregirlos.
        self.archivos = [a for a in self.archivos if a.rechazado or a.errores]
        self.releer()
        return resumen

    def exportar_errores(self, ruta: str | Path) -> Path | None:
        con_error = [a for a in self.archivos if a.errores or a.problema]
        if not con_error:
            self._mostrar_error("No hay filas con error.")
            return None
        salida = proceso.exportar_errores(con_error, ruta)
        self.aviso.emit(f"Filas con error guardadas en {salida.name}.")
        return salida

    # --- exportar -------------------------------------------------------------
    def meses_elegidos(self) -> list[int]:
        desde, hasta = self.cmb_desde.currentIndex() + 1, self.cmb_hasta.currentIndex() + 1
        return list(range(desde, hasta + 1))

    def exportar(self, ruta: str | Path) -> Path | None:
        if self.exporta_catalogos():
            self.lbl_error_exportar.hide()
            salida = excel_catalogos.escribir(self.con, ruta, con_datos=True)
            self.aviso.emit(f"Catálogos exportados a {salida.name}.")
            return salida
        meses = self.meses_elegidos()
        if not meses:
            self.lbl_error_exportar.setText("El mes inicial no puede ser posterior al mes final.")
            self.lbl_error_exportar.show()
            return None
        self.lbl_error_exportar.hide()
        salida = exportar_excel.exportar_cortes(self.con, self.spn_anio.value(), meses, ruta)
        self.aviso.emit(f"Cortes exportados a {salida.name}.")
        return salida

    def descargar_plantilla(self, ruta: str | Path) -> Path:
        if self.exporta_catalogos():
            salida = excel_catalogos.escribir(self.con, ruta)
        else:
            salida = exportar_excel.plantilla_cortes(
                self.con, self.spn_anio.value(), self.cmb_desde.currentIndex() + 1, ruta)
        self.aviso.emit(f"Plantilla guardada en {salida.name}.")
        return salida

    @contextmanager
    def _progreso(self, texto: str):
        """Barra de progreso (ERS 3.3.1); solo aparece si el trabajo tarda más de medio segundo.
        Entrega la función avanzar(hechos, total)."""
        barra = QProgressDialog(texto, "", 0, 0, self)
        barra.setWindowTitle(NOMBRE_APP)
        barra.setCancelButton(None)  # la importación es una sola transacción: se hace completa
        barra.setWindowModality(Qt.WindowModal)
        barra.setMinimumDuration(500)

        def avanzar(hechos: int, total: int) -> None:
            barra.setMaximum(max(total, 1))
            barra.setValue(hechos)

        try:
            yield avanzar
        finally:
            barra.close()
            barra.deleteLater()

    # --- diálogos ---------------------------------------------------------------
    def _elegir_archivos(self) -> None:
        rutas, _ = QFileDialog.getOpenFileNames(self, "Elegir libros de Excel", "", FILTRO_EXCEL)
        if rutas:
            self.agregar(rutas)

    def _guardar_como(self, titulo: str, nombre: str) -> str:
        ruta, _ = QFileDialog.getSaveFileName(self, titulo, nombre, FILTRO_EXCEL)
        if ruta and not ruta.lower().endswith(".xlsx"):
            ruta += ".xlsx"
        return ruta

    def _elegir_salida_errores(self) -> None:
        ruta = self._guardar_como("Guardar filas con error", "errores de importacion.xlsx")
        if ruta:
            self.exportar_errores(ruta)

    def _elegir_salida_exportar(self) -> None:
        nombre = ("Catálogos.xlsx" if self.exporta_catalogos()
                  else f"Cortes {self.spn_anio.value()}.xlsx")
        ruta = self._guardar_como("Exportar cortes", nombre)
        if ruta:
            self.exportar(ruta)

    def _elegir_salida_plantilla(self) -> None:
        mes = exportar_excel.MESES[self.cmb_desde.currentIndex()]
        nombre = ("Plantilla catálogos.xlsx" if self.exporta_catalogos()
                  else f"Plantilla cortes {mes} {self.spn_anio.value()}.xlsx")
        ruta = self._guardar_como("Guardar plantilla", nombre)
        if ruta:
            self.descargar_plantilla(ruta)

    # --- pintar ---------------------------------------------------------------
    def _pintar_lista(self) -> None:
        self.lista.blockSignals(True)
        self.lista.clear()
        for a in self.archivos:
            if a.rechazado:
                estado, color = "rechazado", tema.COLORES["faltante"]
            elif a.errores:
                estado, color = f"{a.validos} válidas · {len(a.errores)} con error", tema.COLORES["faltante"]
            else:
                estado, color = f"{a.validos} válidas", tema.COLORES["cuadra"]
            item = QListWidgetItem(f"{a.nombre}\n{a.descripcion} · {estado}")
            item.setForeground(QColor(color) if a.rechazado else QColor(tema.COLORES["texto"]))
            item.setToolTip(str(a.ruta))
            self.lista.addItem(item)
        self.lista.blockSignals(False)
        hay = bool(self.archivos)
        self.btn_quitar.setEnabled(hay)
        self.btn_importar.setEnabled(any(not a.rechazado for a in self.archivos))
        self.btn_errores.setEnabled(any(a.errores or a.problema for a in self.archivos))
        existentes = sum(a.existentes for a in self.archivos if not a.rechazado)
        self.lbl_existentes.setText(
            f"Cortes que ya existen en el programa (misma sucursal, turno y fecha): {existentes}."
            if existentes else "Ningún corte de los archivos existe todavía en el programa.")
        self._pintar_detalle()

    def archivo_actual(self) -> proceso.Archivo | None:
        fila = self.lista.currentRow()
        return self.archivos[fila] if 0 <= fila < len(self.archivos) else None

    def _pintar_detalle(self) -> None:
        a = self.archivo_actual()
        self.tabla_errores.setRowCount(0)
        self.tabla_mapeo.setRowCount(0)
        if a is None:
            self.lbl_detalle.setText("Agregue uno o varios archivos .xlsx: el libro de cortes, el "
                                     "concentrado de ventas anual o una plantilla de Control Interno "
                                     "(cortes o catálogos).")
            self.lbl_problema.hide()
            self.tabla_errores.hide()
            self._mostrar_mapeo(False)
            return
        lineas = [f"<b>{a.nombre}</b> — {a.descripcion}"]
        if a.cortes:
            fechas = sorted({c.fecha for c in a.cortes.cortes})
            sucursales = sorted({c.sucursal for c in a.cortes.cortes})
            lineas.append(f"Cortes válidos: {a.validos} · Filas con error: {len(a.errores)} · "
                          f"Ya existen: {a.existentes}")
            if fechas:
                lineas.append(f"Del {fechas[0]:%d/%m/%Y} al {fechas[-1]:%d/%m/%Y} · "
                              f"{len(sucursales)} sucursales: {', '.join(sucursales)}.")
            if a.es_plantilla:
                lineas.append("Plantilla oficial: si alguna fila tiene error se rechaza completa.")
        elif a.catalogos and a.catalogos.conteos:
            for hoja, c in a.catalogos.conteos.items():
                lineas.append(f"{hoja}: {c.texto}.")
            lineas.append("Plantilla oficial: si alguna fila tiene error se rechaza completa. "
                          "Nada se borra; una celda vacía conserva el dato actual.")
        elif a.concentrado:
            anios = sorted({v.anio for v in a.concentrado.ventas})
            lineas.append(f"{len(a.concentrado.ventas)} ventas mensuales y "
                          f"{len(a.concentrado.utilidades)} utilidades de {', '.join(map(str, anios))}.")
        self.lbl_detalle.setText("<br>".join(lineas))
        self.lbl_problema.setText(a.problema or "")
        self.lbl_problema.setVisible(bool(a.problema))

        self.tabla_errores.setVisible(bool(a.errores))
        self.tabla_errores.setRowCount(len(a.errores))
        for r, e in enumerate(a.errores):
            for c, valor in enumerate([e.hoja, e.fila, e.sucursal, e.turno, e.mensaje]):
                self.tabla_errores.setItem(r, c, QTableWidgetItem(str(valor)))

        pendientes = a.cortes.no_reconocidas if a.cortes else []
        self.tabla_mapeo.setRowCount(len(pendientes))
        for r, encabezado in enumerate(pendientes):
            self.tabla_mapeo.setItem(r, 0, QTableWidgetItem(encabezado))
            combo = QComboBox()
            combo.addItem("Elegir…", None)
            for clave, texto in excel_cortes.CAMPOS_MAPEO.items():
                combo.addItem(texto, clave)
            self.tabla_mapeo.setCellWidget(r, 1, combo)
        self._mostrar_mapeo(bool(pendientes))

    def _mostrar_mapeo(self, visible: bool) -> None:
        for w in (self.lbl_mapeo, self.tabla_mapeo, self.btn_mapeo):
            w.setVisible(visible)

    def _mostrar_error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))
