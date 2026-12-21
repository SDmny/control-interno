"""Plantilla de catálogos (RF-32): sucursales, turnos y cajeros en un libro de Excel.

El libro tiene cuatro hojas:
    Sucursales: Clave | Nombre | Dirección | Activa
    Turnos:     Sucursal | Turno | Activo
    Cajeros:    Nombre | Sucursal preferida | Activo
    Instrucciones: tipo de plantilla ("Catálogos"), versión y forma de llenarla.

Reglas al importar (es plantilla oficial, así que un solo error rechaza el archivo completo):
  * Cada registro se busca por su nombre (la sucursal, el turno dentro de su sucursal, el
    cajero). Si existe se actualiza; si no, se da de alta. Nunca se borra nada.
  * Una celda vacía conserva el dato que ya tiene el programa (un registro nuevo queda activo).
  * Los turnos y cajeros pueden usar sucursales que ya existen o que vienen en el mismo archivo.

leer() no toca la base; guardar() escribe SIN confirmar la transacción (la abre quien llama).
"""
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from control_interno.repos import empresa
from control_interno.servicios.catalogos import limpiar_nombre

from .comun import HOJA_INSTRUCCIONES, leer_instrucciones, normalizar
from .excel_cortes import ErrorFila

TIPO = "Catálogos"
VERSION = "1"

SUCURSALES, TURNOS, CAJEROS = "Sucursales", "Turnos", "Cajeros"
COLUMNAS = {
    SUCURSALES: ["Clave", "Nombre", "Dirección", "Activa"],
    TURNOS: ["Sucursal", "Turno", "Activo"],
    CAJEROS: ["Nombre", "Sucursal preferida", "Activo"],
}
ANCHOS = {SUCURSALES: (10, 24, 40, 10), TURNOS: (24, 18, 10), CAJEROS: (32, 24, 10)}
FILAS_VALIDACION = 500  # filas con lista desplegable en Excel

_SI = {"si", "s", "1", "true", "verdadero", "activa", "activo"}
_NO = {"no", "n", "0", "false", "falso", "inactiva", "inactivo"}
_ENCABEZADO = PatternFill("solid", fgColor="F3E6F0")

INSTRUCCIONES = [
    "Plantilla de catálogos de Control Interno: sucursales, turnos y cajeros.",
    "Llene una fila por registro, a partir de la fila 2 de cada hoja. No cambie los encabezados "
    "de la fila 1 ni el nombre de las hojas.",
    "Sucursales: el nombre es obligatorio; la clave (ej. 100 para CD) es opcional y no se puede "
    "repetir. Activa: Sí o No.",
    "Turnos: escriba la sucursal y el nombre del turno (ej. Suc 1 | Matutino). La sucursal debe "
    "existir en el programa o venir en la hoja Sucursales.",
    "Cajeros: el nombre es obligatorio; la sucursal preferida es opcional y sirve para ordenar "
    "la búsqueda al capturar.",
    "Si el registro ya existe (mismo nombre) se actualiza; si no, se da de alta. Nada se borra.",
    "Una celda vacía conserva el dato que ya tiene el programa. Los registros nuevos quedan activos.",
    "Al importar, si alguna fila tiene error se rechaza todo el archivo y no se modifica ningún "
    "registro.",
    "No cambie el nombre de esta hoja, el tipo ni la versión.",
]


# --- datos leídos -----------------------------------------------------------------

@dataclass
class SucursalLeida:
    fila: int
    nombre: str
    clave: str | None
    direccion: str | None
    activa: bool | None


@dataclass
class TurnoLeido:
    fila: int
    sucursal: str
    turno: str
    activo: bool | None


@dataclass
class CajeroLeido:
    fila: int
    nombre: str
    sucursal: str | None
    activo: bool | None


@dataclass
class Conteo:
    nuevos: int = 0
    cambios: int = 0
    iguales: int = 0

    @property
    def texto(self) -> str:
        return f"altas: {self.nuevos}, con cambios: {self.cambios}, sin cambios: {self.iguales}"


@dataclass
class Resultado:
    version: str = ""
    sucursales: list[SucursalLeida] = field(default_factory=list)
    turnos: list[TurnoLeido] = field(default_factory=list)
    cajeros: list[CajeroLeido] = field(default_factory=list)
    errores: list[ErrorFila] = field(default_factory=list)
    problema: str | None = None  # error de todo el archivo (versión, hojas o columnas)
    conteos: dict[str, Conteo] = field(default_factory=dict)  # vista previa por hoja

    @property
    def filas(self) -> int:
        return len(self.sucursales) + len(self.turnos) + len(self.cajeros)


# --- escribir la plantilla ----------------------------------------------------------

def _si_no(valor) -> str:
    return "Sí" if valor else "No"


def escribir(con, salida: Path | str, con_datos: bool = False) -> Path:
    """Plantilla de catálogos. Con datos = exporta los catálogos actuales (se puede reimportar)."""
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    filas: dict[str, list[list]] = {SUCURSALES: [], TURNOS: [], CAJEROS: []}
    if con_datos:
        for s in con.execute("SELECT * FROM sucursal ORDER BY nombre COLLATE NOCASE"):
            filas[SUCURSALES].append([s["clave"], s["nombre"], s["direccion"], _si_no(s["activa"])])
        for t in con.execute(
                "SELECT s.nombre AS sucursal, t.nombre_turno, t.activo FROM turno t "
                "JOIN sucursal s USING (id_sucursal) "
                "ORDER BY s.nombre COLLATE NOCASE, t.orden, t.nombre_turno COLLATE NOCASE"):
            filas[TURNOS].append([t["sucursal"], t["nombre_turno"], _si_no(t["activo"])])
        for c in con.execute(
                "SELECT c.nombre, s.nombre AS sucursal, c.activo FROM cajero c "
                "LEFT JOIN sucursal s ON s.id_sucursal = c.id_sucursal_preferida "
                "ORDER BY c.nombre COLLATE NOCASE"):
            filas[CAJEROS].append([c["nombre"], c["sucursal"], _si_no(c["activo"])])

    rango_sucursales = f"={SUCURSALES}!$B$2:$B${FILAS_VALIDACION + 1}"
    for nombre, columnas in COLUMNAS.items():
        hoja = libro.create_sheet(nombre)
        hoja.append(columnas)
        for celda in hoja[1]:
            celda.font = Font(bold=True)
            celda.fill = _ENCABEZADO
        for fila in filas[nombre]:
            hoja.append(fila)
        for letra, ancho in zip("ABCD", ANCHOS[nombre]):
            hoja.column_dimensions[letra].width = ancho
        hoja.freeze_panes = "A2"
        # Listas desplegables: Sí/No en la última columna y sucursales donde se piden.
        ultima = chr(ord("A") + len(columnas) - 1)
        si_no = DataValidation(type="list", formula1='"Sí,No"', allow_blank=True,
                               errorTitle="Valor no válido", error="Escriba Sí o No.")
        si_no.add(f"{ultima}2:{ultima}{FILAS_VALIDACION + 1}")
        hoja.add_data_validation(si_no)
        if nombre in (TURNOS, CAJEROS):
            col = "A" if nombre == TURNOS else "B"
            lista = DataValidation(type="list", formula1=rango_sucursales, allow_blank=True,
                                   showErrorMessage=False)
            lista.add(f"{col}2:{col}{FILAS_VALIDACION + 1}")
            hoja.add_data_validation(lista)

    hoja = libro.create_sheet(HOJA_INSTRUCCIONES)
    hoja["A1"] = "Control Interno"
    hoja["A1"].font = Font(bold=True, size=13)
    hoja["A2"], hoja["B2"] = "Versión de plantilla", VERSION
    hoja["A3"], hoja["B3"] = "Tipo de plantilla", TIPO
    hoja["A2"].font = hoja["A3"].font = Font(bold=True)
    for i, texto in enumerate(INSTRUCCIONES, start=5):
        hoja.cell(i, 1, f"{i - 4}. {texto}")
    hoja.column_dimensions["A"].width = 110
    hoja.column_dimensions["B"].width = 14

    salida = Path(salida)
    libro.save(salida)
    return salida


# --- leer y validar -----------------------------------------------------------------

def es_plantilla(ruta: Path | str) -> bool:
    """¿El libro es una plantilla de catálogos? (por el tipo en la hoja Instrucciones).

    Si no se puede abrir regresa False: el lector de cortes reporta el problema.
    """
    try:
        libro = openpyxl.load_workbook(ruta, read_only=True)
    except Exception:
        return False
    try:
        if HOJA_INSTRUCCIONES not in libro.sheetnames:
            return False
        tipo = leer_instrucciones(libro[HOJA_INSTRUCCIONES]).get("tipo de plantilla", "")
        return normalizar(tipo) == normalizar(TIPO)
    finally:
        libro.close()


def _texto(valor) -> str | None:
    """Celda -> texto limpio o None. 100.0 (número de Excel) -> "100"."""
    if valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return limpiar_nombre(str(valor)) or None


def _bool(valor) -> bool | None:
    texto = normalizar(valor)
    if not texto:
        return None
    if texto in _SI:
        return True
    if texto in _NO:
        return False
    raise ValueError("Escriba Sí o No en la columna de estado.")


def _filas(hoja, columnas: int):
    """(número de fila, valores) de las filas con algo escrito, desde la fila 2."""
    for n, fila in enumerate(hoja.iter_rows(min_row=2, max_col=columnas, values_only=True), start=2):
        if any(v not in (None, "") and str(v).strip() for v in fila):
            yield n, fila


def leer(con, ruta: Path | str) -> Resultado:
    """Lee y valida la plantilla contra lo que ya hay en la base. No modifica nada."""
    libro = openpyxl.load_workbook(ruta, data_only=True)
    res = Resultado()
    res.version = leer_instrucciones(libro[HOJA_INSTRUCCIONES]).get("version de plantilla", "")
    if res.version != VERSION:
        res.problema = (f"El archivo no coincide con la versión de la plantilla oficial "
                        f"(trae la {res.version or 'sin versión'}; se espera la {VERSION}). "
                        "Descargue la plantilla de nuevo.")
        return res
    for nombre, columnas in COLUMNAS.items():
        if nombre not in libro.sheetnames:
            res.problema = (f"Al archivo le falta la hoja «{nombre}». Descargue la plantilla de "
                            "nuevo.")
            return res
        encabezados = [normalizar(c.value) for c in libro[nombre][1][:len(columnas)]]
        if encabezados != [normalizar(c) for c in columnas]:
            res.problema = (f"Los encabezados de la hoja «{nombre}» no coinciden con la plantilla "
                            f"oficial ({', '.join(columnas)}). No los cambie.")
            return res

    _leer_sucursales(con, libro[SUCURSALES], res)
    _leer_turnos(con, libro[TURNOS], res)
    _leer_cajeros(con, libro[CAJEROS], res)
    res.errores.sort(key=lambda e: (list(COLUMNAS).index(e.hoja), e.fila))
    if not res.errores:
        _contar(con, res)
    return res


def _sucursales_bd(con) -> dict[str, dict]:
    return {r["nombre"].casefold(): dict(r) for r in con.execute("SELECT * FROM sucursal")}


def _leer_sucursales(con, hoja, res: Resultado) -> None:
    vistos: set[str] = set()
    for n, (clave, nombre, direccion, activa) in _filas(hoja, 4):
        nombre = _texto(nombre)
        try:
            if not nombre:
                raise ValueError("Debe escribir el nombre de la sucursal.")
            if nombre.casefold() in vistos:
                raise ValueError(f"La sucursal «{nombre}» está repetida en el archivo.")
            vistos.add(nombre.casefold())
            res.sucursales.append(SucursalLeida(n, nombre, _texto(clave), _texto(direccion),
                                                _bool(activa)))
        except ValueError as e:
            res.errores.append(ErrorFila(SUCURSALES, n, str(e), nombre or ""))

    # Claves únicas en el resultado final: lo de la base con lo del archivo encima
    # (una celda vacía conserva la clave que ya tenía).
    final = {k: s["clave"] for k, s in _sucursales_bd(con).items()}
    for s in res.sucursales:
        if s.clave:
            final[s.nombre.casefold()] = s.clave
    duenos: dict[str, list[str]] = {}
    for nombre, clave in final.items():
        if clave:
            duenos.setdefault(clave, []).append(nombre)
    for s in res.sucursales:
        if s.clave and len(duenos[s.clave]) > 1:
            res.errores.append(ErrorFila(
                SUCURSALES, s.fila, f"La clave {s.clave} ya la usa otra sucursal.", s.nombre))


def _sucursal_existe(con, res: Resultado, nombre: str) -> bool:
    return (nombre.casefold() in {s.nombre.casefold() for s in res.sucursales}
            or nombre.casefold() in _sucursales_bd(con))


def _leer_turnos(con, hoja, res: Resultado) -> None:
    vistos: set[tuple[str, str]] = set()
    for n, (sucursal, turno, activo) in _filas(hoja, 3):
        sucursal, turno = _texto(sucursal), _texto(turno)
        try:
            if not sucursal:
                raise ValueError("Debe escribir la sucursal del turno.")
            if not turno:
                raise ValueError("Debe escribir el nombre del turno.")
            if not _sucursal_existe(con, res, sucursal):
                raise ValueError(f"La sucursal «{sucursal}» no existe; agréguela en la hoja "
                                 "Sucursales.")
            llave = (sucursal.casefold(), turno.casefold())
            if llave in vistos:
                raise ValueError(f"El turno {turno} de {sucursal} está repetido en el archivo.")
            vistos.add(llave)
            res.turnos.append(TurnoLeido(n, sucursal, turno, _bool(activo)))
        except ValueError as e:
            res.errores.append(ErrorFila(TURNOS, n, str(e), sucursal or "", turno or ""))


def _leer_cajeros(con, hoja, res: Resultado) -> None:
    vistos: set[str] = set()
    for n, (nombre, sucursal, activo) in _filas(hoja, 3):
        nombre, sucursal = _texto(nombre), _texto(sucursal)
        try:
            if not nombre:
                raise ValueError("Debe escribir el nombre del cajero.")
            if nombre.casefold() in vistos:
                raise ValueError(f"El cajero «{nombre}» está repetido en el archivo.")
            vistos.add(nombre.casefold())
            if sucursal and not _sucursal_existe(con, res, sucursal):
                raise ValueError(f"La sucursal preferida «{sucursal}» no existe; agréguela en la "
                                 "hoja Sucursales.")
            res.cajeros.append(CajeroLeido(n, nombre, sucursal, _bool(activo)))
        except ValueError as e:
            res.errores.append(ErrorFila(CAJEROS, n, str(e), sucursal or ""))


# --- vista previa y guardado --------------------------------------------------------

def _plan(con, res: Resultado) -> list[tuple[str, str, tuple, tuple | None]]:
    """Lo que haría guardar(): (hoja, acción nuevo/cambio/igual, valores, llave en la base)."""
    plan = []
    bd = _sucursales_bd(con)
    for s in res.sucursales:
        actual = bd.get(s.nombre.casefold())
        if actual is None:
            plan.append((SUCURSALES, "nuevo", (s.nombre, s.clave, s.direccion,
                                               1 if s.activa is None else int(s.activa)), None))
            continue
        nuevo = (s.clave or actual["clave"], s.direccion or actual["direccion"],
                 actual["activa"] if s.activa is None else int(s.activa))
        igual = nuevo == (actual["clave"], actual["direccion"], actual["activa"])
        plan.append((SUCURSALES, "igual" if igual else "cambio", nuevo, (actual["id_sucursal"],)))

    for t in res.turnos:
        actual = con.execute(
            "SELECT t.id_turno, t.activo FROM turno t JOIN sucursal s USING (id_sucursal) "
            "WHERE s.nombre = ? AND t.nombre_turno = ?", (t.sucursal, t.turno)).fetchone()
        if actual is None:
            plan.append((TURNOS, "nuevo", (t.sucursal, t.turno,
                                           1 if t.activo is None else int(t.activo)), None))
            continue
        activo = actual["activo"] if t.activo is None else int(t.activo)
        plan.append((TURNOS, "igual" if activo == actual["activo"] else "cambio", (activo,),
                     (actual["id_turno"],)))

    for c in res.cajeros:
        actual = con.execute(
            "SELECT c.id_cajero, c.activo, s.nombre AS sucursal FROM cajero c "
            "LEFT JOIN sucursal s ON s.id_sucursal = c.id_sucursal_preferida "
            "WHERE c.nombre = ? COLLATE NOCASE", (c.nombre,)).fetchone()
        if actual is None:
            plan.append((CAJEROS, "nuevo", (c.nombre, c.sucursal,
                                            1 if c.activo is None else int(c.activo)), None))
            continue
        sucursal = c.sucursal or actual["sucursal"]
        activo = actual["activo"] if c.activo is None else int(c.activo)
        igual = ((sucursal or "").casefold() == (actual["sucursal"] or "").casefold()
                 and activo == actual["activo"])
        plan.append((CAJEROS, "igual" if igual else "cambio", (sucursal, activo),
                     (actual["id_cajero"],)))
    return plan


def _contar(con, res: Resultado) -> None:
    res.conteos = {nombre: Conteo() for nombre in COLUMNAS}
    for hoja, accion, _, _ in _plan(con, res):
        _sumar(res.conteos[hoja], accion)


def guardar(con, res: Resultado, archivo: str = "") -> dict[str, Conteo]:
    """Da de alta o actualiza los catálogos SIN confirmar la transacción. Regresa los conteos."""
    if empresa.obtener(con) is None:
        raise ValueError("Registre primero los datos de la empresa.")
    if res.problema or res.errores:
        raise ValueError("El archivo de catálogos tiene errores; corríjalos antes de importar.")
    conteos = {nombre: Conteo() for nombre in COLUMNAS}

    def id_sucursal(nombre: str | None) -> int | None:
        if not nombre:
            return None
        return con.execute("SELECT id_sucursal FROM sucursal WHERE nombre = ?",
                           (nombre,)).fetchone()[0]

    # Primero sucursales, para que turnos y cajeros encuentren las nuevas.
    plan = _plan(con, Resultado(sucursales=res.sucursales))
    for hoja, accion, valores, llave in plan:
        if accion == "nuevo":
            con.execute("INSERT INTO sucursal (nombre, clave, direccion, activa) VALUES (?, ?, ?, ?)",
                        valores)
        elif accion == "cambio":
            con.execute("UPDATE sucursal SET clave = ?, direccion = ?, activa = ? "
                        "WHERE id_sucursal = ?", (*valores, *llave))
        _sumar(conteos[hoja], accion)

    for hoja, accion, valores, llave in _plan(con, Resultado(turnos=res.turnos,
                                                             cajeros=res.cajeros)):
        if hoja == TURNOS:
            if accion == "nuevo":
                sucursal, turno, activo = valores
                ids = id_sucursal(sucursal)
                orden = con.execute("SELECT COALESCE(MAX(orden), -1) + 1 FROM turno "
                                    "WHERE id_sucursal = ?", (ids,)).fetchone()[0]
                con.execute("INSERT INTO turno (id_sucursal, nombre_turno, activo, orden) "
                            "VALUES (?, ?, ?, ?)", (ids, turno, activo, orden))
            elif accion == "cambio":
                con.execute("UPDATE turno SET activo = ? WHERE id_turno = ?", (*valores, *llave))
        else:
            if accion == "nuevo":
                nombre, sucursal, activo = valores
                con.execute("INSERT INTO cajero (nombre, id_sucursal_preferida, activo) "
                            "VALUES (?, ?, ?)", (nombre, id_sucursal(sucursal), activo))
            elif accion == "cambio":
                sucursal, activo = valores
                con.execute("UPDATE cajero SET id_sucursal_preferida = ?, activo = ? "
                            "WHERE id_cajero = ?", (id_sucursal(sucursal), activo, *llave))
        _sumar(conteos[hoja], accion)

    detalle = "; ".join(f"{hoja}: {c.texto}" for hoja, c in conteos.items())
    con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('IMPORTAR_CATALOGOS', ?)",
                (f"{archivo}. {detalle}" if archivo else detalle,))
    return conteos


def _sumar(conteo: Conteo, accion: str) -> None:
    if accion == "nuevo":
        conteo.nuevos += 1
    elif accion == "cambio":
        conteo.cambios += 1
    else:
        conteo.iguales += 1
