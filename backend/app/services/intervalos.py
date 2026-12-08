"""Operaciones con intervalos de tiempo dentro de un día (funciones puras).

Un intervalo es una tupla (inicio, fin) en MINUTOS desde la medianoche:
    19:00 → 1140,  21:30 → 1290  →  (1140, 1290)

El fin no se incluye: (1140, 1200) es de 19:00 a 20:00 y se puede pegar con
(1200, 1260) sin que se "pisen".

Para qué sirve en el planificador:
    huecos libres del día = disponibilidad del día − clases del día
"""
import re

Intervalo = tuple[int, int]

PATRON_HORA = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")  # 00:00 … 23:59


def a_minutos(hora: str) -> int:
    """'19:30' → 1170. Lanza ValueError si el texto no es una hora HH:MM."""
    coincide = PATRON_HORA.match(hora or "")
    if not coincide:
        raise ValueError(f"Hora inválida: {hora!r} (formato HH:MM)")
    return int(coincide.group(1)) * 60 + int(coincide.group(2))


def a_texto(minutos: int) -> str:
    """1170 → '19:30'. 1440 (medianoche del día siguiente) se muestra como '24:00'."""
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def unir(intervalos: list[Intervalo]) -> list[Intervalo]:
    """Ordena y junta los intervalos que se pisan o se tocan.

    [(600, 720), (700, 800), (900, 960)] → [(600, 800), (900, 960)]
    """
    resultado: list[Intervalo] = []
    for inicio, fin in sorted(i for i in intervalos if i[1] > i[0]):
        if resultado and inicio <= resultado[-1][1]:
            # Se pisa (o se toca) con el anterior: se alarga el anterior.
            resultado[-1] = (resultado[-1][0], max(resultado[-1][1], fin))
        else:
            resultado.append((inicio, fin))
    return resultado


def restar(base: list[Intervalo], quitar: list[Intervalo]) -> list[Intervalo]:
    """Lo que queda de `base` después de quitarle `quitar`.

    Disponibilidad 18:00–23:00 menos clase 18:50–21:50 → [18:00–18:50, 21:50–23:00]
    """
    resultado = unir(base)
    for q_inicio, q_fin in unir(quitar):
        nuevo = []
        for inicio, fin in resultado:
            if q_fin <= inicio or q_inicio >= fin:  # no se tocan: queda igual
                nuevo.append((inicio, fin))
                continue
            if inicio < q_inicio:  # sobra un pedazo antes de lo que se quita
                nuevo.append((inicio, q_inicio))
            if q_fin < fin:  # sobra un pedazo después
                nuevo.append((q_fin, fin))
        resultado = nuevo
    return resultado


def total_minutos(intervalos: list[Intervalo]) -> int:
    """Suma de la duración de los intervalos (después de unirlos)."""
    return sum(fin - inicio for inicio, fin in unir(intervalos))


def se_pisan(a: Intervalo, b: Intervalo) -> bool:
    """True si dos intervalos comparten algún minuto (tocarse en el borde no cuenta)."""
    return a[0] < b[1] and b[0] < a[1]


def partir(intervalos: list[Intervalo], tamano: int = 30) -> list[int]:
    """Parte los huecos en bloques de `tamano` minutos y devuelve el inicio de cada bloque.

    Un pedazo que no alcanza a completar un bloque se descarta.
    [(1110, 1200)] con bloques de 30 → [1110, 1140, 1170]
    """
    inicios = []
    for inicio, fin in unir(intervalos):
        while inicio + tamano <= fin:
            inicios.append(inicio)
            inicio += tamano
    return inicios
