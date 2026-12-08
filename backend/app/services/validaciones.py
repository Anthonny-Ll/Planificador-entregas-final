import re
from datetime import date

PATRON_CODIGO_ASIGNATURA = re.compile(r"^[A-Z]{4}\d{4}$")  # ej. ISWZ3101
PATRON_CODIGO_CARRERA = re.compile(r"^[A-Z]{2,10}$")  # ej. ISW
PATRON_PERIODO = re.compile(r"^\d{4}-[12]$")  # ej. 2026-2
PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PATRON_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")

TIPOS_ENTREGA = {"tarea", "proyecto", "examen"}
ESTADOS_ENTREGA = {"pendiente", "en_progreso", "entregada"}
TOLERANCIA = 0.01  # para comparar decimales (33.33 + 33.33 + 33.34)


def normalizar_codigo(codigo: str) -> str:
    """'  iswz3101 ' -> 'ISWZ3101'."""
    return (codigo or "").strip().upper()


def validar_pesos_progresos(pesos: list[float]) -> list[str]:
    """Los 3 progresos: cada peso entre 0 y 100 (sin incluir 0) y la suma exactamente 100."""
    errores = []
    if len(pesos) != 3:
        return [f"Debe haber exactamente 3 progresos (se recibieron {len(pesos)})."]
    for numero, peso in enumerate(pesos, start=1):
        if not 0 < peso <= 100:
            errores.append(f"El peso del Progreso {numero} debe ser mayor que 0 y como máximo 100.")
    suma = round(sum(pesos), 2)
    if abs(suma - 100) > TOLERANCIA:
        errores.append(f"Los pesos de los progresos deben sumar 100. Suma actual: {suma:g}.")
    return errores


def validar_asignatura(codigo: str, nombre: str, creditos: int, escala: float, pesos: list[float]) -> list[str]:
    """Todo lo que debe cumplir una asignatura antes de grabarse."""
    errores = []
    if not PATRON_CODIGO_ASIGNATURA.match(codigo):
        errores.append("El código debe tener 4 letras y 4 dígitos (ej. ISWZ3101).")
    if not 3 <= len((nombre or "").strip()) <= 100:
        errores.append("El nombre debe tener entre 3 y 100 caracteres.")
    if not 1 <= creditos <= 10:
        errores.append("Los créditos deben ser un entero entre 1 y 10.")
    if not 0 < escala <= 100:
        errores.append("La escala de calificación debe ser mayor que 0 y como máximo 100.")
    errores += validar_pesos_progresos(pesos)
    return errores


def validar_carrera(codigo: str, nombre: str) -> list[str]:
    errores = []
    if not PATRON_CODIGO_CARRERA.match(codigo):
        errores.append("El código de la carrera debe tener entre 2 y 10 letras (ej. ISW).")
    if not 3 <= len((nombre or "").strip()) <= 100:
        errores.append("El nombre debe tener entre 3 y 100 caracteres.")
    return errores


def validar_periodo(nombre: str, inicio: date, fin: date) -> list[str]:
    errores = []
    if not PATRON_PERIODO.match((nombre or "").strip()):
        errores.append("El nombre del período debe tener el formato AAAA-1 o AAAA-2 (ej. 2026-2).")
    if fin <= inicio:
        errores.append("La fecha de fin debe ser posterior a la fecha de inicio.")
    return errores


def validar_registro(nombre: str, correo: str, password: str) -> list[str]:
    errores = []
    if not 3 <= len((nombre or "").strip()) <= 100:
        errores.append("El nombre debe tener entre 3 y 100 caracteres.")
    if not PATRON_CORREO.match((correo or "").strip()):
        errores.append("El correo no tiene un formato válido.")
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errores.append("La contraseña debe tener al menos 8 caracteres, con letras y números.")
    return errores


def validar_inscripcion(nota_meta: float | None, escala: float, color: str) -> list[str]:
    errores = []
    if nota_meta is not None and not 0 <= nota_meta <= escala:
        errores.append(f"La nota meta debe estar entre 0 y {escala:g}.")
    if not PATRON_COLOR.match(color or ""):
        errores.append("El color debe tener el formato #RRGGBB.")
    return errores


def validar_entrega(titulo: str, tipo: str, peso: float, horas: float, peso_ya_cargado: float) -> list[str]:
    """peso_ya_cargado: suma de los pesos de las otras entregas del mismo progreso."""
    errores = []
    if not 3 <= len((titulo or "").strip()) <= 200:
        errores.append("El título debe tener entre 3 y 200 caracteres.")
    if tipo not in TIPOS_ENTREGA:
        errores.append("El tipo debe ser tarea, proyecto o examen.")
    if not 0 < peso <= 100:
        errores.append("El peso en el progreso debe ser mayor que 0 y como máximo 100.")
    elif peso_ya_cargado + peso > 100 + TOLERANCIA:
        disponible = round(100 - peso_ya_cargado, 2)
        errores.append(
            f"Con esta entrega el progreso pasaría de 100 % ({peso_ya_cargado + peso:g}/100). "
            f"Queda disponible {disponible:g} %."
        )
    if not 0 < horas <= 200:
        errores.append("Las horas estimadas deben ser mayores que 0 y como máximo 200.")
    return errores


def validar_nota(nota: float | None, escala: float) -> list[str]:
    """La nota de una entrega va de 0 a la escala de la asignatura (None = quitar la nota)."""
    if nota is not None and not 0 <= nota <= escala:
        return [f"La nota debe estar entre 0 y {escala:g}."]
    return []


def validar_meta(nota_meta: float | None, escala: float) -> list[str]:
    if nota_meta is not None and not 0 <= nota_meta <= escala:
        return [f"La nota meta debe estar entre 0 y {escala:g}."]
    return []


def validar_estado(estado: str, horas_reales: float | None, tiene_nota: bool) -> list[str]:
    """Cambio de estado de una entrega.

    - Solo existen pendiente, en_progreso y entregada.
    - Las horas reales solo se registran al marcarla como entregada.
    - Una entrega con nota ya se entregó: no puede volver atrás sin quitar la nota.
    """
    errores = []
    if estado not in ESTADOS_ENTREGA:
        return ["El estado debe ser pendiente, en_progreso o entregada."]
    if horas_reales is not None:
        if estado != "entregada":
            errores.append("Las horas reales solo se registran al marcar la entrega como entregada.")
        elif not 0 < horas_reales <= 200:
            errores.append("Las horas reales deben ser mayores que 0 y como máximo 200.")
    if tiene_nota and estado != "entregada":
        errores.append("La entrega ya tiene nota: quita la nota antes de cambiarla a otro estado.")
    return errores


# ---------------------------------------------------------- Horario y disponibilidad
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def validar_franja(dia_semana: int, hora_inicio: str, hora_fin: str) -> list[str]:
    """Una clase o una ventana de estudio: día válido, horas HH:MM y fin después del inicio."""
    from app.services.intervalos import a_minutos

    errores = []
    if not 0 <= dia_semana <= 6:
        errores.append("El día debe estar entre 0 (lunes) y 6 (domingo).")
    try:
        inicio, fin = a_minutos(hora_inicio), a_minutos(hora_fin)
    except ValueError:
        return errores + ["Las horas deben tener el formato HH:MM (ej. 18:50)."]
    if fin <= inicio:
        errores.append("La hora de fin debe ser posterior a la hora de inicio.")
    return errores


def validar_sin_cruces(franjas: list[tuple[int, str, str]], nombre: str) -> list[str]:
    """Dos clases (o dos ventanas) del mismo día no pueden pisarse."""
    from app.services.intervalos import a_minutos, se_pisan

    errores = []
    por_dia: dict[int, list[tuple[int, int, str]]] = {}
    for dia, inicio, fin in franjas:
        por_dia.setdefault(dia, []).append((a_minutos(inicio), a_minutos(fin), f"{inicio}–{fin}"))
    for dia, lista in sorted(por_dia.items()):
        lista.sort()
        for a, b in zip(lista, lista[1:]):
            if se_pisan(a[:2], b[:2]):
                errores.append(f"El {DIAS[dia]} la {nombre} {a[2]} se cruza con {b[2]}.")
    return errores
