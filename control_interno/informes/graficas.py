"""Gráficas del informe y de la pantalla Reportes (RF-30).

Regresan una matplotlib Figure (sin pyplot), así la misma gráfica sale en el Word como imagen
y en la pantalla dentro de un lienzo de Qt. Los datos llegan en centavos.

Colores: tonos de la marca ajustados para que se distingan entre sí, también con daltonismo,
y tengan contraste sobre blanco (revisados con un validador de paletas). Van en orden fijo:
el primer turno siempre es ciruela, el segundo turquesa, el tercero ámbar; más turnos se
juntan en "Otros turnos" (gris).
"""
import io

from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

SERIES = ["#8A3D7C", "#14968E", "#C7862A"]
OTROS = "#9A929C"
TEXTO = "#2B2330"
TEXTO_SUAVE = "#6F6572"
REJILLA = "#E9E3E8"
MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
_ORDEN_TURNOS = ["matutino", "vespertino", "nocturno"]

# Las que ofrece la pantalla Reportes, en orden.
TIPOS = [
    ("ventas_sucursal", "Ventas del año por sucursal"),
    ("ventas_turno", "Ventas del mes por sucursal y turno"),
    ("ganancia_neta", "Ganancia neta por mes"),
]


def _pesos(valor, _pos=None) -> str:
    signo = "-" if valor < 0 else ""
    valor = abs(valor)
    if valor >= 1_000_000:
        return f"{signo}${_corto(valor / 1_000_000)} M"
    if valor >= 1_000:
        return f"{signo}${_corto(valor / 1_000)} mil"
    return f"{signo}${valor:,.0f}"


def _corto(x: float) -> str:
    """12.0 -> '12'; 1.5 -> '1.5'; 125.3 -> '125'."""
    if x >= 100 or abs(x - round(x)) < 0.05:
        return f"{round(x):,}"
    return f"{x:.1f}"


def _lienzo(ancho: float = 6.5, alto: float = 3.2) -> tuple[Figure, object]:
    fig = Figure(figsize=(ancho, alto), dpi=100, layout="constrained")  # se acomoda al cambiar de tamaño
    fig.patch.set_facecolor("white")
    ax = fig.add_subplot()
    ax.set_facecolor("white")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(REJILLA)
    ax.tick_params(colors=TEXTO_SUAVE, labelsize=8, length=0)
    ax.yaxis.set_major_formatter(FuncFormatter(_pesos))
    ax.grid(axis="y", color=REJILLA, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _titulo(ax, texto: str) -> None:
    ax.set_title(texto, fontsize=10, color=TEXTO, loc="left", pad=10)


def _sin_datos(ax, texto: str = "Sin datos en el periodo") -> None:
    ax.text(0.5, 0.5, texto, transform=ax.transAxes, ha="center", va="center",
            color=TEXTO_SUAVE, fontsize=9)
    ax.set_yticks([])
    ax.set_xticks([])


def ventas_sucursal(acumulado: dict[str, list[int]], anio: int, hasta_mes: int) -> Figure:
    """Barras: ventas de enero a hasta_mes de cada sucursal."""
    fig, ax = _lienzo()
    rango = "enero" if hasta_mes == 1 else f"enero a {MESES[hasta_mes - 1]}"
    _titulo(ax, f"Ventas {anio} por sucursal ({rango})")
    nombres = sorted(acumulado)
    valores = [sum(acumulado[n]) / 100 for n in nombres]
    if not any(valores):
        _sin_datos(ax)
        return fig
    barras = ax.bar(nombres, valores, color=SERIES[0], width=0.6, edgecolor="white", linewidth=1.5)
    mayor = max(range(len(valores)), key=valores.__getitem__)
    ax.bar_label(barras, labels=[_pesos(v) if i == mayor else "" for i, v in enumerate(valores)],
                 fontsize=7, color=TEXTO, padding=2)
    _rotar_si_hace_falta(ax, nombres)
    return fig


def _orden_turnos(turnos: set[str]) -> list[str]:
    return sorted(turnos, key=lambda t: (_ORDEN_TURNOS.index(t.lower()) if t.lower() in _ORDEN_TURNOS
                                         else len(_ORDEN_TURNOS), t.lower()))


def ventas_turno(por_turno: dict[str, dict[str, int]], anio: int, mes: int) -> Figure:
    """Barras agrupadas: cada sucursal con una barra por turno, del mes."""
    fig, ax = _lienzo()
    _titulo(ax, f"Ventas de {MESES[mes - 1]} {anio} por sucursal y turno")
    nombres = sorted(por_turno)
    turnos = _orden_turnos({t for v in por_turno.values() for t in v})
    if not nombres or not any(x for v in por_turno.values() for x in v.values()):
        _sin_datos(ax)
        return fig
    principales = turnos[:len(SERIES)]
    series = [(t, SERIES[i]) for i, t in enumerate(principales)]
    if len(turnos) > len(SERIES):
        series.append(("Otros turnos", OTROS))

    def valor(sucursal: str, turno: str) -> float:
        datos = por_turno[sucursal]
        if turno == "Otros turnos" and turno not in principales:
            return sum(v for t, v in datos.items() if t not in principales) / 100
        return datos.get(turno, 0) / 100

    ancho = 0.8 / len(series)
    for i, (turno, color) in enumerate(series):
        xs = [x - 0.4 + ancho * (i + 0.5) for x in range(len(nombres))]
        ax.bar(xs, [valor(n, turno) for n in nombres], width=ancho, color=color, label=turno,
               edgecolor="white", linewidth=1.5)
    ax.set_xticks(range(len(nombres)), nombres)
    if len(series) > 1:
        ax.legend(frameon=False, fontsize=8, labelcolor=TEXTO, loc="lower left",
                  bbox_to_anchor=(0, 1.01), ncol=len(series), borderaxespad=0)
        ax.set_title(ax.get_title(loc="left"), fontsize=10, color=TEXTO, loc="left", pad=24)
    _rotar_si_hace_falta(ax, nombres)
    return fig


def ganancia_neta(utilidades: list[int | None], anio: int, nombre: str = "la empresa") -> Figure:
    """Barras por mes de la utilidad neta; un mes sin captura se marca "s/d" (sin dato)."""
    fig, ax = _lienzo()
    _titulo(ax, f"Ganancia neta {anio} de {nombre}")
    meses = MESES_CORTOS[:len(utilidades)]
    if all(u is None for u in utilidades):
        _sin_datos(ax, "Sin utilidad capturada en el periodo")
        return fig
    valores = [0 if u is None else u / 100 for u in utilidades]
    barras = ax.bar(meses, valores, color=SERIES[0], width=0.6, edgecolor="white", linewidth=1.5)
    ax.axhline(0, color=TEXTO_SUAVE, linewidth=0.8)
    etiquetas = []
    ultimo = max(i for i, u in enumerate(utilidades) if u is not None)
    for i, u in enumerate(utilidades):
        etiquetas.append("s/d" if u is None else (_pesos(u / 100) if i == ultimo else ""))
    ax.bar_label(barras, labels=etiquetas, fontsize=7, color=TEXTO, padding=2)
    if any(u is None for u in utilidades):
        ax.text(1, -0.16, "s/d = mes sin utilidad capturada", transform=ax.transAxes,
                ha="right", fontsize=7, color=TEXTO_SUAVE)
    return fig


def _rotar_si_hace_falta(ax, nombres: list[str]) -> None:
    if len(nombres) > 6 or sum(len(n) for n in nombres) > 50:
        for etiqueta in ax.get_xticklabels():
            etiqueta.set_rotation(30)
            etiqueta.set_horizontalalignment("right")


def a_png(fig: Figure, dpi: int = 200) -> io.BytesIO:
    """La figura como PNG en memoria, para insertarla en el Word."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    FigureCanvasAgg(fig)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=dpi, facecolor="white")
    buffer.seek(0)
    return buffer


def construir(con, tipo: str, anio: int, mes: int, id_sucursal: int | None = None,
              nombre: str = "la empresa") -> Figure:
    """La gráfica `tipo` (ver TIPOS) con los datos de la base."""
    from control_interno.repos import reportes

    if tipo == "ventas_sucursal":
        return ventas_sucursal(reportes.ventas_acumuladas(con, anio, mes, id_sucursal), anio, mes)
    if tipo == "ventas_turno":
        return ventas_turno(reportes.ventas_por_turno(con, anio, mes, id_sucursal), anio, mes)
    if tipo == "ganancia_neta":
        return ganancia_neta(reportes.utilidad_por_mes(con, anio, mes, id_sucursal), anio, nombre)
    raise ValueError(f"Gráfica desconocida: {tipo}")
