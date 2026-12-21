"""Tabla de llenado tipo Excel para los formularios de reportes (RF-31).

* Se escribe directo en la celda (doble clic, F2 o empezar a teclear).
* Enter guarda la celda y pasa a la de la derecha; en la última columna, al renglón siguiente.
* Siempre hay un renglón vacío al final para seguir capturando (Ctrl+N lleva a él).
* Supr quita los renglones seleccionados.
* Importe y fecha se validan al escribir: la celda inválida se pinta de rojo claro.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QAbstractItemDelegate, QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from control_interno.informes.secciones import Seccion
from control_interno.repos import datos_reporte
from control_interno.repos.datos_reporte import ErrorCampo
from control_interno.servicios.dinero import a_centavos
from control_interno.ui import tema


class TablaLlenado(QTableWidget):
    cambio = Signal()  # el contador cambió algo

    def __init__(self, seccion: Seccion, parent=None):
        col = seccion.columnas
        self.campos = [("concepto", col.concepto)] + [
            (campo, titulo) for campo, titulo in (("fecha", col.fecha), ("importe", col.importe),
                                                  ("nota", col.nota)) if titulo]
        super().__init__(0, len(self.campos), parent)
        self.seccion = seccion
        self._cargando = False
        self.setHorizontalHeaderLabels([t for _, t in self.campos])
        self.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                             | QAbstractItemView.AnyKeyPressed)
        self.setTabKeyNavigation(False)  # Tab sale de la tabla, como en el resto del programa
        self.verticalHeader().setDefaultSectionSize(28)
        cabecera = self.horizontalHeader()
        for i, (campo, _) in enumerate(self.campos):
            modo = QHeaderView.Stretch if campo in ("concepto", "nota") else QHeaderView.ResizeToContents
            cabecera.setSectionResizeMode(i, modo)
        cabecera.setMinimumSectionSize(110)
        self.itemChanged.connect(self._al_cambiar)

    # --- datos ------------------------------------------------------------------
    def columna(self, campo: str) -> int | None:
        return next((i for i, (c, _) in enumerate(self.campos) if c == campo), None)

    def cargar(self, filas) -> None:
        """Pone los renglones guardados (filas de datos_reporte.listar) y un renglón vacío."""
        self._cargando = True
        self.setRowCount(0)
        for f in filas:
            self._agregar_fila({
                "concepto": f["concepto"], "nota": f["nota"] or "",
                "importe": datos_reporte.importe_a_texto(f["importe"]),
                "fecha": datos_reporte.fecha_a_texto(f["fecha"]),
            })
        self._agregar_fila({})
        self._cargando = False

    def _agregar_fila(self, textos: dict[str, str]) -> None:
        r = self.rowCount()
        self.insertRow(r)
        for c, (campo, _) in enumerate(self.campos):
            item = QTableWidgetItem(textos.get(campo, ""))
            if campo in ("importe", "fecha"):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(r, c, item)

    def textos(self) -> list[dict[str, str]]:
        """Lo que hay en pantalla, un dict por renglón (incluye vacíos; validar los ignora)."""
        return [{campo: (self.item(r, c).text() if self.item(r, c) else "")
                 for c, (campo, _) in enumerate(self.campos)} for r in range(self.rowCount())]

    def renglones_con_datos(self) -> int:
        return sum(1 for t in self.textos() if any(v.strip() for v in t.values()))

    def _fila_vacia(self, r: int) -> bool:
        return all(not (self.item(r, c) and self.item(r, c).text().strip()) for c in range(self.columnCount()))

    # --- validación -------------------------------------------------------------
    def marcar_errores(self, errores: list[ErrorCampo]) -> None:
        malos = {(e.fila, e.campo): e.mensaje for e in errores}
        rojo = QBrush(QColor(tema.COLORES["error_claro"]))
        self._cargando = True
        for r in range(self.rowCount()):
            for c, (campo, _) in enumerate(self.campos):
                item = self.item(r, c)
                if item is None:
                    continue
                mensaje = malos.get((r, campo))
                item.setBackground(rojo if mensaje else QBrush())
                item.setToolTip(mensaje or "")
        self._cargando = False

    def _al_cambiar(self, item: QTableWidgetItem) -> None:
        if self._cargando:
            return
        self._cargando = True
        try:
            campo = self.campos[item.column()][0]
            texto = item.text().strip()
            if campo == "importe" and texto:  # deja el importe como 1,234.50
                try:
                    centavos = a_centavos(texto)
                    if centavos >= 0:
                        item.setText(datos_reporte.importe_a_texto(centavos))
                except ValueError:
                    pass
            elif campo == "fecha" and texto:
                try:
                    item.setText(datos_reporte.fecha_a_texto(datos_reporte.fecha_desde_texto(texto)))
                except ValueError:
                    pass
            if item.row() == self.rowCount() - 1 and not self._fila_vacia(item.row()):
                self._agregar_fila({})
        finally:
            self._cargando = False
        self.cambio.emit()

    # --- teclado ----------------------------------------------------------------
    def ir_a_nuevo(self) -> None:
        """Ctrl+N: al renglón vacío del final, en el concepto."""
        if self.rowCount() == 0 or not self._fila_vacia(self.rowCount() - 1):
            self._agregar_fila({})
        self.setCurrentCell(self.rowCount() - 1, 0)
        self.setFocus(Qt.ShortcutFocusReason)

    def quitar_seleccionados(self) -> int:
        filas = sorted({i.row() for i in self.selectedIndexes()} or {self.currentRow()}, reverse=True)
        quitados = 0
        for r in filas:
            if 0 <= r < self.rowCount() and not (r == self.rowCount() - 1 and self._fila_vacia(r)):
                self.removeRow(r)
                quitados += 1
        if self.rowCount() == 0 or not self._fila_vacia(self.rowCount() - 1):
            self._agregar_fila({})
        if quitados:
            self.cambio.emit()
        return quitados

    def _siguiente(self) -> None:
        r, c = self.currentRow(), self.currentColumn()
        if c < self.columnCount() - 1:
            self.setCurrentCell(r, c + 1)
        elif r < self.rowCount() - 1:
            self.setCurrentCell(r + 1, 0)

    def closeEditor(self, editor, hint) -> None:
        """Enter dentro de una celda: guarda y pasa a la siguiente, como en Excel."""
        if hint == QAbstractItemDelegate.SubmitModelCache:
            super().closeEditor(editor, QAbstractItemDelegate.NoHint)
            self._siguiente()
            return
        super().closeEditor(editor, hint)

    def keyPressEvent(self, evento) -> None:
        if self.state() != QAbstractItemView.EditingState:
            if evento.key() in (Qt.Key_Return, Qt.Key_Enter) and self.currentItem() is not None:
                self.editItem(self.currentItem())
                return
            if evento.key() == Qt.Key_Delete:
                self.quitar_seleccionados()
                return
        super().keyPressEvent(evento)
