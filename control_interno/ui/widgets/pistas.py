"""Pistas de teclado por niveles, como las KeyTips de Excel (RF-36).

Al presionar y soltar Alt (sin otra tecla en medio) aparece sobre cada menú, módulo y botón
visible una etiqueta turquesa con su letra:

* nivel 1: menús (su letra subrayada), módulos (1 a 7, igual que Ctrl+1..7), L = barra lateral
  y, en una pantalla del menú, V = volver y los botones de esa pantalla;
* nivel 2: al elegir un módulo, los botones, casillas, pestañas y filtros de esa pantalla.

La letra de un botón es su letra subrayada (Alt+letra) si la tiene; si no, la primera libre de
su texto. Si no alcanzan las letras se usan dos (la primera queda reservada como prefijo).
Esc regresa un nivel; Alt otra vez, un clic o cambiar de ventana las ocultan. Lo que está
deshabilitado se ve atenuado y al elegirlo se explica en la barra de estado.

El controlador vive en la ventana principal y escucha el teclado con un filtro de eventos
de la aplicación, solo para los widgets de esa ventana.
"""
from __future__ import annotations

import string
import unicodedata
import weakref
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLabel,
    QMainWindow,
    QTabBar,
    QWidget,
)

from control_interno.ui import tema

LETRAS = string.ascii_uppercase


@dataclass
class Pista:
    nombre: str                   # para avisos ("Guardar")
    rect: QRect                   # en coordenadas de la ventana
    accion: Callable[[], None]
    letras: str = ""              # se asigna al armar el nivel
    preferida: str = ""           # letra subrayada o número fijo
    candidatas: str = ""          # letras del texto, en orden de preferencia
    habilitada: bool = True
    motivo: str = ""              # por qué no está disponible
    siguiente: Callable[[], list[Pista]] | None = None  # si abre otro nivel
    lugar: str = "abajo"          # abajo (al centro del borde), izquierda (abajo a la izquierda) o centro


def sin_acentos(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper()


def letra_subrayada(texto: str) -> str:
    """La letra que sigue a & (no &&), en mayúscula sin acento. Vacío si no hay."""
    i = 0
    while i < len(texto) - 1:
        if texto[i] == "&":
            if texto[i + 1] == "&":
                i += 2
                continue
            letra = sin_acentos(texto[i + 1])
            return letra if letra.isalnum() else ""
        i += 1
    return ""


def candidatas(texto: str) -> str:
    """Letras de un texto en orden: iniciales de cada palabra y luego las demás."""
    limpio = sin_acentos(texto.replace("&", ""))
    palabras = ["".join(c for c in p if c.isalnum()) for p in limpio.split()]
    palabras = [p for p in palabras if p]
    orden = [p[0] for p in palabras] + [c for p in palabras for c in p[1:]]
    vistas = []
    for c in orden:
        if c in LETRAS and c not in vistas:
            vistas.append(c)
    return "".join(vistas)


def asignar_letras(pistas: list[Pista], reservadas: set[str] = frozenset()) -> list[Pista]:
    """Pone letras únicas en el nivel. Ninguna pista es prefijo de otra."""
    usadas = set(reservadas)
    for p in pistas:  # primero las fijas y las subrayadas
        if p.preferida and p.preferida not in usadas:
            p.letras = p.preferida
            usadas.add(p.letras)
    faltan = [p for p in pistas if not p.letras]
    libres = [c for c in LETRAS if c not in usadas]
    prefijo = ""
    if len(faltan) > len(libres):
        # No alcanzan: la última libre queda como prefijo de las pistas de dos letras.
        prefijo = libres.pop() if libres else "Z"
    sencillas, dobles = (faltan[:len(libres)], faltan[len(libres):]) if prefijo else (faltan, [])
    for p in sencillas:
        letra = next((c for c in p.candidatas if c in libres), None) or libres[0]
        libres.remove(letra)
        p.letras = letra
    for i, p in enumerate(dobles):
        segunda = (string.digits[1:] + LETRAS)[i % 35]
        p.letras = prefijo + segunda
    return pistas


class CapaPistas(QWidget):
    """Capa transparente sobre la ventana que dibuja las etiquetas."""

    def __init__(self, ventana: QWidget):
        super().__init__(ventana)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setObjectName("capaPistas")
        self.pistas: list[Pista] = []
        self.tecleado = ""
        self.hide()

    def mostrar(self, pistas: list[Pista], tecleado: str = "") -> None:
        self.pistas = pistas
        self.tecleado = tecleado
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self.update()

    def etiquetas(self) -> list[tuple[Pista, QRect]]:
        """Dónde va cada etiqueta visible (las que empiezan con lo tecleado)."""
        fuente = self._fuente()
        medidas = QFontMetrics(fuente)
        salida = []
        for p in self.pistas:
            if not p.letras.startswith(self.tecleado):
                continue
            ancho = max(medidas.horizontalAdvance(p.letras) + 10, 20)
            alto = medidas.height() + 4
            x = p.rect.left() + 4 if p.lugar == "izquierda" else p.rect.center().x() - ancho // 2
            y = p.rect.center().y() - alto // 2 if p.lugar == "centro" else p.rect.bottom() - alto // 2
            x = max(0, min(x, self.width() - ancho))
            y = max(0, min(y, self.height() - alto))
            salida.append((p, QRect(x, y, ancho, alto)))
        return salida

    def _fuente(self) -> QFont:
        fuente = QFont(self.font())
        fuente.setBold(True)
        fuente.setPointSizeF(max(fuente.pointSizeF() * 0.9, 8))
        return fuente

    def paintEvent(self, _evento) -> None:
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing)
        pintor.setFont(self._fuente())
        for p, caja in self.etiquetas():
            if p.habilitada:
                fondo, borde, texto = (tema.COLORES["turquesa"], tema.COLORES["turquesa_oscuro"],
                                       tema.COLORES["texto"])
            else:
                fondo, borde, texto = (tema.COLORES["fondo_suave"], tema.COLORES["borde"],
                                       tema.COLORES["texto_suave"])
            pintor.setPen(QPen(QColor(borde), 1))
            pintor.setBrush(QColor(fondo))
            pintor.drawRoundedRect(caja.adjusted(0, 0, -1, -1), 3, 3)
            pintor.setPen(QColor(texto))
            pintor.drawText(caja, Qt.AlignCenter, p.letras)
        pintor.end()


def _dentro_de_otro_control(w: QWidget, hasta: QWidget) -> bool:
    """Botones internos de tablas, pestañas, listas o campos de fecha: no llevan pista."""
    padre = w.parentWidget()
    while padre is not None and padre is not hasta:
        if isinstance(padre, (QAbstractItemView, QTabBar, QAbstractSpinBox, QComboBox)):
            return True
        padre = padre.parentWidget()
    return False


def _texto_de(w: QWidget) -> str:
    texto = w.text() if hasattr(w, "text") else ""
    if not any(c.isalnum() for c in texto):  # "‹", "›" o solo ícono: se usa el tooltip
        texto = w.toolTip().split("(")[0].strip() or w.accessibleName()
    return texto


def _se_ve(w: QWidget) -> bool:
    return w.isVisible() and not w.visibleRegion().isEmpty()


class _Despachador(QObject):
    """Un solo filtro de eventos para toda la aplicación que reparte a las ventanas con pistas
    (así no se suma un filtro por cada ventana que se abre)."""

    TIPOS = frozenset({QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride,
                       QEvent.MouseButtonPress, QEvent.Wheel, QEvent.WindowDeactivate,
                       QEvent.Resize})
    _unico: _Despachador | None = None

    def __init__(self):
        super().__init__(QApplication.instance())
        self.controles: weakref.WeakSet[Pistas] = weakref.WeakSet()
        QApplication.instance().installEventFilter(self)

    @classmethod
    def registrar(cls, control: Pistas) -> None:
        if cls._unico is None:
            cls._unico = cls()
        cls._unico.controles.add(control)

    @classmethod
    def quitar(cls, control: Pistas) -> None:
        if cls._unico is not None:
            cls._unico.controles.discard(control)

    def eventFilter(self, obj, evento) -> bool:
        if evento.type() not in self.TIPOS or not self.controles:
            return False
        for control in list(self.controles):
            try:
                if control.filtrar(obj, evento):
                    return True
            except RuntimeError:  # su ventana ya se destruyó
                self.controles.discard(control)
        return False


class Pistas(QObject):
    """Controlador de las pistas de una ventana principal (ver doc del módulo)."""

    def __init__(self, ventana: QMainWindow):
        super().__init__(ventana)
        self.ventana = ventana
        self.capa = CapaPistas(ventana)
        self.nivel: list[Pista] = []
        self._armar: Callable[[], list[Pista]] | None = None
        self._pila: list[Callable[[], list[Pista]]] = []
        self.tecleado = ""
        self._alt_solo = False
        _Despachador.registrar(self)
        ventana.destroyed.connect(lambda: _Despachador.quitar(self))

    # --- estado -----------------------------------------------------------------------
    @property
    def activas(self) -> bool:
        return self.capa.isVisible()

    def mostrar(self) -> None:
        """Nivel 1: menús, módulos, barra lateral (y la pantalla del menú si hay una abierta)."""
        self._pila.clear()
        self._ir_a(self.ventana.pistas_raiz)

    def ocultar(self) -> None:
        self.capa.hide()
        self.nivel = []
        self._armar = None
        self._pila.clear()
        self.tecleado = ""

    def atras(self) -> None:
        if self._pila:
            self._ir_a(self._pila.pop(), apilar=False)
        else:
            self.ocultar()

    def teclear(self, texto: str) -> bool:
        """Una letra o número del usuario. False si ninguna pista empieza así."""
        texto = sin_acentos(texto)
        if not texto or not texto.isalnum():
            return False
        posible = self.tecleado + texto
        coinciden = [p for p in self.nivel if p.letras.startswith(posible)]
        if not coinciden:
            QApplication.beep()
            return False
        exacta = next((p for p in coinciden if p.letras == posible), None)
        if exacta is None:
            self.tecleado = posible
            self.capa.mostrar(self.nivel, self.tecleado)
            return True
        self.tecleado = ""
        self.elegir(exacta)
        return True

    def elegir(self, p: Pista) -> None:
        if not p.habilitada:
            motivo = p.motivo or f"«{p.nombre}» no está disponible en este momento."
            self.ventana.statusBar().showMessage(motivo, 6000)
            self.capa.mostrar(self.nivel, self.tecleado)
            return
        if p.siguiente is not None:
            p.accion()
            # Una pestaña dentro de la misma pantalla rearma el nivel sin apilarlo.
            self._ir_a(p.siguiente, apilar=p.siguiente is not self._armar)
            return
        self.ocultar()
        p.accion()

    def _ir_a(self, armar: Callable[[], list[Pista]], apilar: bool = True) -> None:
        if apilar and self._armar is not None:
            self._pila.append(self._armar)
        self._armar = armar
        self.tecleado = ""
        self.nivel = armar()
        if not self.nivel:
            self.ventana.statusBar().showMessage("No hay pistas en esta pantalla.", 4000)
            self.ocultar()
            return
        self.capa.mostrar(self.nivel)

    def _rearmar(self) -> None:
        """La ventana cambió de tamaño: recalcula las posiciones del mismo nivel."""
        if self._armar is not None:
            self.nivel = self._armar()
            self.capa.mostrar(self.nivel, self.tecleado)

    # --- armado de niveles ---------------------------------------------------------------
    def rect_en_ventana(self, w: QWidget, rect: QRect | None = None) -> QRect:
        rect = rect if rect is not None else w.rect()
        return QRect(w.mapTo(self.ventana, rect.topLeft()), rect.size())

    def pistas_de(self, raiz: QWidget, al_cambiar_pestana: Callable[[], list[Pista]] | None = None
                  ) -> list[Pista]:
        """Botones, casillas, pestañas y campos con etiqueta (&) visibles dentro de raiz."""
        pistas: list[Pista] = []
        for b in raiz.findChildren(QAbstractButton):
            if not _se_ve(b) or _dentro_de_otro_control(b, raiz):
                continue
            texto = _texto_de(b)
            if not texto:
                continue
            pistas.append(Pista(
                nombre=texto.replace("&", "").strip(), rect=self.rect_en_ventana(b),
                accion=lambda b=b: (b.setFocus(Qt.ShortcutFocusReason), b.click()),
                preferida=letra_subrayada(b.text()), candidatas=candidatas(texto),
                habilitada=b.isEnabled(), motivo=b.property("motivo_no_disponible") or ""))
        for barra in raiz.findChildren(QTabBar):
            if not _se_ve(barra) or _dentro_de_otro_control(barra, raiz):
                continue
            for i in range(barra.count()):
                if not barra.isTabVisible(i):
                    continue
                texto = barra.tabText(i)
                pistas.append(Pista(
                    nombre=texto.replace("&", ""), rect=self.rect_en_ventana(barra, barra.tabRect(i)),
                    accion=lambda barra=barra, i=i: barra.setCurrentIndex(i),
                    preferida=letra_subrayada(texto), candidatas=candidatas(texto),
                    habilitada=barra.isTabEnabled(i),
                    # Otra pestaña muestra otros botones: se vuelve a armar este nivel.
                    siguiente=al_cambiar_pestana))
        for etiqueta in raiz.findChildren(QLabel):
            campo = etiqueta.buddy()
            letra = letra_subrayada(etiqueta.text())
            if campo is None or not letra or not _se_ve(etiqueta) or not _se_ve(campo):
                continue
            pistas.append(Pista(
                nombre=etiqueta.text().replace("&", "").rstrip(":"), rect=self.rect_en_ventana(campo),
                accion=lambda campo=campo: campo.setFocus(Qt.ShortcutFocusReason),
                preferida=letra, candidatas=candidatas(etiqueta.text()),
                habilitada=campo.isEnabled(), lugar="izquierda"))
        # Orden de lectura: de arriba abajo y de izquierda a derecha.
        pistas.sort(key=lambda p: (p.rect.top() // 12, p.rect.left()))
        return pistas

    def pistas_menus(self) -> list[Pista]:
        barra = self.ventana.menuBar()
        pistas = []
        for accion in barra.actions():
            if not accion.isVisible():
                continue
            pistas.append(Pista(
                nombre=accion.text().replace("&", ""),
                rect=self.rect_en_ventana(barra, barra.actionGeometry(accion)),
                accion=lambda a=accion: barra.setActiveAction(a),
                preferida=letra_subrayada(accion.text()), candidatas=candidatas(accion.text()),
                habilitada=accion.isEnabled() and barra.isEnabled()))
        return pistas

    # --- eventos -------------------------------------------------------------------------
    def _de_la_ventana(self, obj) -> bool:
        return isinstance(obj, QWidget) and obj.window() is self.ventana

    def filtrar(self, obj, evento) -> bool:
        """Lo llama el despachador con cada evento de teclado, clic o ventana. True = consumido."""
        tipo = evento.type()
        if tipo in (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride):
            if not self._de_la_ventana(obj) or getattr(self.ventana, "bloqueada", False):
                return False
            tecla = evento.key()
            if tipo == QEvent.ShortcutOverride:
                if tecla == Qt.Key_Alt:
                    # Alt solo es nuestro: así el menú no se queda "activado" al soltarlo.
                    return True
                # Alt+tecla que es atajo no llega como KeyPress: ya no es "Alt solo".
                self._alt_solo = False
                if self.activas:
                    evento.accept()  # ningún atajo corre mientras se ven las pistas
                    return True
                return False
            if tipo == QEvent.KeyPress:
                if tecla == Qt.Key_Alt:
                    if not evento.isAutoRepeat():
                        self._alt_solo = True
                    return self.activas
                self._alt_solo = False
                if self.activas:
                    self._tecla(evento)
                    return True
                return False
            # KeyRelease
            if tecla == Qt.Key_Alt and self._alt_solo:
                self._alt_solo = False
                if self.activas:
                    self.ocultar()
                else:
                    self.mostrar()
                return True
            return self.activas
        if tipo in (QEvent.MouseButtonPress, QEvent.Wheel):
            self._alt_solo = False
            if self.activas:
                self.ocultar()
        elif obj is self.ventana:
            if tipo == QEvent.WindowDeactivate and self.activas:
                self.ocultar()
            elif tipo == QEvent.Resize and self.activas:
                self._rearmar()
        return False

    def _tecla(self, evento) -> None:
        tecla = evento.key()
        if tecla == Qt.Key_Escape:
            if self.tecleado:
                self.tecleado = ""
                self.capa.mostrar(self.nivel)
            else:
                self.atras()
        elif tecla == Qt.Key_Backspace:
            self.tecleado = self.tecleado[:-1]
            self.capa.mostrar(self.nivel, self.tecleado)
        elif evento.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return
        else:
            self.teclear(evento.text())
