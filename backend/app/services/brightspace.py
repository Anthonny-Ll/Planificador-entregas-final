"""Sincronización con el calendario de Brightspace.

El estudiante pega su enlace de Calendario → Suscribirse:
    https://udla.brightspace.com/d2l/le/calendar/feed/user/feed.ics?token=...

Está separado en dos partes para poder probarlo sin internet:
- descargar(url): la ÚNICA función que usa la red (httpx);
- todo lo demás son funciones puras que reciben el texto .ics o los eventos.

Qué trae cada evento (VEVENT) del archivo:
    UID          6606-3609632@udla.brightspace.com   → no duplicar / detectar cambios
    SUMMARY      Tarea: Documento de Análisis - Vencimiento
                 (Vencimiento = fecha límite, Disponible = se activó,
                  La disponibilidad finaliza = se ignora)
    DTSTART      20261020T045959Z (UTC) → 19/10 23:59 en Quito
    DESCRIPTION  trae la URL del curso: .../calendar/871193/event/... o ?ou=871193
                 y a veces el peso: "valorada en el 20% del Progreso 1"

El enlace funciona como contraseña: nunca se devuelve por la API ni se escribe en logs.
"""
import difflib
import html
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

# Ecuador continental está en UTC−5 todo el año (no tiene horario de verano).
ZONA_QUITO = timezone(timedelta(hours=-5), "America/Guayaquil")

PATRON_URL = re.compile(
    r"^https://[a-z0-9-]+\.brightspace\.com/d2l/le/calendar/feed/user/feed\.ics\?token=[A-Za-z0-9_\-]+$"
)
PATRON_OU = re.compile(r"/calendar/(\d+)/event/|[?&]ou=(\d+)")
PATRON_PESO = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*%\s*(?:de\s+la\s+nota\s+|del?\s+)(?:p\s?\d|progreso)", re.I)
PATRON_HTML = re.compile(r"<[^>]+>")
PATRON_PREFIJO = re.compile(r"^\s*[\wáéíóúñ ]{2,20}:\s+", re.I)  # "Tarea: ", "Cuestionario: "

VENCIMIENTO = "vencimiento"
DISPONIBLE = "disponible"
FIN_DISPONIBILIDAD = "fin_disponibilidad"
OTRO = "otro"

SUFIJOS = [  # el orden importa: "La disponibilidad finaliza" contiene "disponib…"
    (" - La disponibilidad finaliza", FIN_DISPONIBILIDAD),
    (" - Vencimiento", VENCIMIENTO),
    (" - Disponible", DISPONIBLE),
]

SIMILITUD_MINIMA = 0.6   # por debajo de esto no se considera la misma entrega
MARGEN_CLARO = 0.1       # la mejor tiene que ganarle a la segunda por este margen


class ErrorBrightspace(Exception):
    """No se pudo descargar o leer el calendario (el mensaje nunca incluye el token)."""


@dataclass
class EventoBS:
    uid: str
    ou: str | None
    titulo: str          # sin el sufijo " - Vencimiento"
    tipo: str            # vencimiento | disponible | fin_disponibilidad | otro
    fecha: date          # ya convertida a la hora de Quito
    descripcion: str = ""


@dataclass
class TareaBS:
    """Una tarea de Brightspace: junta su evento de Vencimiento con el de Disponible."""

    uid: str
    ou: str | None
    titulo: str
    fecha_limite: date | None = None
    fecha_disponible: date | None = None
    descripcion: str = ""
    peso_sugerido: float | None = None


@dataclass
class ResultadoClasificacion:
    actualizar: list[tuple[int, TareaBS]] = field(default_factory=list)  # ya vinculadas (por UID)
    vincular: list[tuple[int, TareaBS]] = field(default_factory=list)    # emparejadas por título
    sin_vincular: list[TareaBS] = field(default_factory=list)            # curso conocido, sin pareja
    cursos_nuevos: dict[str, list[TareaBS]] = field(default_factory=dict)  # ou sin materia


# ---------------------------------------------------------------- enlace
def enlace_valido(url: str) -> bool:
    return bool(PATRON_URL.match((url or "").strip()))


def enmascarar(url: str) -> str:
    """Para mostrar en la app sin revelar el token: ...feed.ics?token=••••ab12"""
    if not url:
        return ""
    base, _, token = url.partition("token=")
    return f"{base}token=••••{token[-4:]}" if token else base


def descargar(url: str, timeout: float = 15) -> str:
    """Descarga el .ics. Única función con red. Los errores no incluyen el enlace."""
    import httpx  # se importa aquí para que lo demás funcione sin la librería

    try:
        respuesta = httpx.get(url, timeout=timeout, follow_redirects=False)
    except httpx.HTTPError:
        raise ErrorBrightspace("Brightspace no respondió. Se mantiene lo último sincronizado.")
    if respuesta.status_code in (401, 403, 404):
        raise ErrorBrightspace("El enlace del calendario ya no es válido. Genera uno nuevo en Brightspace.")
    if respuesta.status_code != 200 or "BEGIN:VCALENDAR" not in respuesta.text[:500]:
        raise ErrorBrightspace("Brightspace no devolvió un calendario válido.")
    return respuesta.text


# ---------------------------------------------------------------- lectura
def limpiar_html(texto: str) -> str:
    texto = re.sub(r"<br\s*/?>|</p>", "\n", texto or "", flags=re.I)
    return re.sub(r"[ \t]+", " ", html.unescape(PATRON_HTML.sub("", texto))).strip()


def extraer_ou(descripcion: str) -> str | None:
    """Código del curso desde la URL de la descripción (el nombre del curso no viene)."""
    coincide = PATRON_OU.search(descripcion or "")
    return (coincide.group(1) or coincide.group(2)) if coincide else None


def clasificar_titulo(summary: str) -> tuple[str, str]:
    """'Tarea: X - Vencimiento' → ('Tarea: X', 'vencimiento')."""
    summary = (summary or "").strip()
    for sufijo, tipo in SUFIJOS:
        if summary.lower().endswith(sufijo.lower()):
            return summary[: -len(sufijo)].strip(), tipo
    return summary, OTRO


def a_fecha_local(valor) -> date:
    """DTSTART puede ser fecha (todo el día) o fecha-hora en UTC → fecha en Quito.

    20261020T045959Z son las 23:59:59 del 19 de octubre en Quito.
    """
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=timezone.utc)
        return valor.astimezone(ZONA_QUITO).date()
    return valor


def peso_sugerido(descripcion: str) -> float | None:
    """'valorada en el 20% del Progreso 1' → 20.0 (el estudiante lo confirma)."""
    coincide = PATRON_PESO.search(descripcion or "")
    if not coincide:
        return None
    valor = float(coincide.group(1).replace(",", "."))
    return valor if 0 < valor <= 100 else None


def leer_ics(texto: str) -> list[EventoBS]:
    """Texto .ics → lista de eventos. Función pura (no usa la red)."""
    from icalendar import Calendar

    try:
        calendario = Calendar.from_ical(texto)
    except ValueError:
        raise ErrorBrightspace("El archivo no es un calendario .ics válido.")
    eventos = []
    for ev in calendario.walk("VEVENT"):
        inicio = ev.get("DTSTART")
        if inicio is None:
            continue
        descripcion_cruda = str(ev.get("DESCRIPTION", ""))
        titulo, tipo = clasificar_titulo(str(ev.get("SUMMARY", "")))
        eventos.append(EventoBS(
            uid=str(ev.get("UID", "")).strip(),
            ou=extraer_ou(descripcion_cruda),
            titulo=titulo,
            tipo=tipo,
            fecha=a_fecha_local(inicio.dt),
            descripcion=limpiar_html(descripcion_cruda),
        ))
    return eventos


def agrupar_tareas(eventos: list[EventoBS], desde: date | None = None) -> list[TareaBS]:
    """Junta los eventos de una misma tarea (mismo curso y título) y filtra por semestre.

    - Vencimiento → fecha_limite (y su UID identifica a la tarea).
    - Disponible → fecha_disponible.
    - La disponibilidad finaliza y eventos sin sufijo → se ignoran.
    - Solo se procesan las tareas con alguna fecha desde `desde` (inicio del semestre):
      el archivo trae todo el historial desde 2019.
    """
    tareas: dict[tuple, TareaBS] = {}
    for ev in eventos:
        if ev.tipo not in (VENCIMIENTO, DISPONIBLE) or not ev.uid:
            continue
        clave = (ev.ou, ev.titulo.lower())
        tarea = tareas.get(clave)
        if tarea is None:
            tarea = tareas[clave] = TareaBS(uid=ev.uid, ou=ev.ou, titulo=ev.titulo)
        if ev.tipo == VENCIMIENTO:
            tarea.uid = ev.uid  # el UID del vencimiento es el que se guarda
            tarea.fecha_limite = ev.fecha
        else:
            tarea.fecha_disponible = ev.fecha
        if ev.descripcion and len(ev.descripcion) > len(tarea.descripcion):
            tarea.descripcion = ev.descripcion
    resultado = []
    for t in tareas.values():
        t.peso_sugerido = peso_sugerido(t.descripcion)
        fechas = [f for f in (t.fecha_limite, t.fecha_disponible) if f]
        if desde is None or any(f >= desde for f in fechas):
            resultado.append(t)
    return sorted(resultado, key=lambda t: (t.fecha_limite or t.fecha_disponible or date.max, t.titulo))


# ---------------------------------------------------------------- emparejar con el sílabo
def normalizar(texto: str) -> str:
    """Para comparar títulos: sin prefijo 'Tarea:', sin tildes, en minúsculas."""
    texto = PATRON_PREFIJO.sub("", texto or "")
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


def similitud(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalizar(a), normalizar(b)).ratio()


def mejor_pareja(titulo: str, candidatas: list[tuple[int, str]]) -> int | None:
    """id de la entrega del sílabo que claramente es esta tarea, o None si hay duda."""
    puntajes = sorted(((similitud(titulo, t), i) for i, t in candidatas), reverse=True)
    if not puntajes or puntajes[0][0] < SIMILITUD_MINIMA:
        return None
    if len(puntajes) > 1 and puntajes[0][0] - puntajes[1][0] < MARGEN_CLARO:
        return None  # dos parecidas: mejor que decida el estudiante
    return puntajes[0][1]


def clasificar(
    tareas: list[TareaBS],
    cursos: dict[str, int | None],
    por_uid: dict[str, int],
    no_activadas: dict[str, list[tuple[int, str]]],
) -> ResultadoClasificacion:
    """Decide qué hacer con cada tarea de Brightspace (función pura).

    cursos:        ou → id de la materia (None = el estudiante lo ignoró)
    por_uid:       UID ya guardado en una entrega → id de esa entrega
    no_activadas:  ou → [(id, título)] de las entregas del sílabo aún sin vincular
    """
    r = ResultadoClasificacion()
    disponibles = {ou: list(lista) for ou, lista in no_activadas.items()}
    for t in tareas:
        if t.uid in por_uid:
            r.actualizar.append((por_uid[t.uid], t))
            continue
        if t.ou is None or t.ou not in cursos:
            r.cursos_nuevos.setdefault(t.ou or "?", []).append(t)
            continue
        if cursos[t.ou] is None:
            continue  # curso ignorado por el estudiante
        candidatas = disponibles.get(t.ou, [])
        elegida = mejor_pareja(t.titulo, candidatas)
        if elegida is None:
            r.sin_vincular.append(t)
        else:
            r.vincular.append((elegida, t))
            # Una entrega del sílabo se vincula con una sola tarea.
            disponibles[t.ou] = [c for c in candidatas if c[0] != elegida]
    return r
