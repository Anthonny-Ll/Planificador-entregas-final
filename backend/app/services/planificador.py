"""El planificador de estudio: reparte las horas de cada entrega en los huecos libres.

Función pura: recibe las entregas pendientes y los huecos libres de cada día,
y devuelve el plan. No toca la base de datos (se prueba en tests/test_planificador.py).

Pasos
-----
1. Fecha que se usa: la fecha límite real si la entrega ya está activada; si no,
   la fecha estimada del sílabo (y la entrega queda marcada como PROVISIONAL).
   Un requisito "hereda" la fecha más temprana de lo que depende de él: si el
   video vence el 10, el prototipo que lo habilita también tiene que estar el 10.
2. Orden base: Kahn con cola de prioridad (heapq). Entre las que ya se pueden
   empezar va primero la que vence antes (EDF, earliest deadline first); si
   empatan, la de mayor peso efectivo.
3. Asignación voraz: cada entrega toma los primeros bloques de 30 minutos libres
   que haya después de que terminen sus requisitos.
4. Sobrecarga: si una entrega terminaría después de su fecha, entre las que ya
   estaban planificadas y vencen hasta esa fecha (incluida ella) se posterga el
   GRUPO (entrega + las que dependen de ella) con MENOR valor por hora, y se
   vuelve a planificar. Se repite hasta que todo lo que queda llegue a tiempo.
5. Las postergadas se planifican al final con el tiempo que sobre y quedan EN
   RIESGO, con las horas que les faltan y el motivo.

Es una heurística en la línea del algoritmo de Moore-Hodgson (que minimiza el
número de tareas atrasadas sacando la más larga). Con pesos el problema es
NP-difícil, así que el plan es una buena respuesta, no siempre la óptima.
"""
import heapq
import math
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.services.grafo import dependientes, orden_topologico
from app.services.importancia import valor_por_hora
from app.services.intervalos import Intervalo, partir, restar

BLOQUE = 30           # minutos: unidad mínima de trabajo
HORIZONTE_DIAS = 60   # se planifica como máximo 60 días hacia adelante

# Motivos por los que una entrega queda en riesgo
VENCIDA = "vencida"                          # la fecha ya pasó
SIN_TIEMPO = "sin_tiempo"                    # no alcanza el tiempo antes de su fecha
REQUISITO_EN_RIESGO = "requisito_en_riesgo"  # depende de otra que se postergó


@dataclass
class TareaPlan:
    """Lo mínimo de una entrega que necesita el planificador."""

    id: int
    fecha: date | None          # fecha que se usa (límite si está activada, si no la estimada)
    horas: float                # horas estimadas de trabajo
    peso_efectivo: float        # services/importancia.py
    provisional: bool = False   # True = la fecha es la estimada del sílabo
    requisitos: set[int] = field(default_factory=set)


def construir_huecos(
    hoy: date,
    disponibilidad: dict[int, list[Intervalo]],
    clases: dict[int, list[Intervalo]],
    dias: int = HORIZONTE_DIAS,
) -> dict[date, list[Intervalo]]:
    """Huecos libres de cada día del horizonte: disponibilidad − clases.

    disponibilidad y clases van por día de la semana (0 = lunes … 6 = domingo).
    """
    huecos = {}
    for i in range(dias):
        dia = hoy + timedelta(days=i)
        semana = dia.weekday()
        huecos[dia] = restar(disponibilidad.get(semana, []), clases.get(semana, []))
    return huecos


def bloques_necesarios(horas: float) -> int:
    """Horas → bloques de 30 min (redondeando hacia arriba: 1,2 h son 3 bloques)."""
    return max(1, math.ceil(round(horas * 60 / BLOQUE, 6)))


def _fechas_efectivas(tareas: dict[int, TareaPlan], requisitos: dict[int, set[int]], limite: date) -> dict[int, date]:
    """Fecha para ordenar: la propia o la más temprana de lo que depende de ella.

    Una entrega sin fecha se ordena al final del horizonte.
    """
    efectiva = {i: (t.fecha or limite) for i, t in tareas.items()}
    # Recorriendo el orden topológico al revés, cada entrega ya conoce la fecha
    # efectiva de quienes la esperan cuando se procesan sus requisitos.
    for i in reversed(orden_topologico(list(tareas), requisitos)):
        for r in requisitos[i]:
            efectiva[r] = min(efectiva[r], efectiva[i])
    return efectiva


def _orden_base(tareas: dict[int, TareaPlan], requisitos: dict[int, set[int]], efectiva: dict[int, date]) -> list[int]:
    """Kahn con cola de prioridad: (fecha efectiva, −peso efectivo, id)."""
    faltan = {i: len(requisitos[i]) for i in tareas}
    esperan_a: dict[int, list[int]] = {i: [] for i in tareas}
    for i in tareas:
        for r in requisitos[i]:
            esperan_a[r].append(i)

    clave = lambda i: (efectiva[i], -tareas[i].peso_efectivo, i)  # noqa: E731
    cola = [clave(i) for i in tareas if faltan[i] == 0]
    heapq.heapify(cola)
    orden = []
    while cola:
        *_, actual = heapq.heappop(cola)
        orden.append(actual)
        for siguiente in esperan_a[actual]:
            faltan[siguiente] -= 1
            if faltan[siguiente] == 0:
                heapq.heappush(cola, clave(siguiente))
    return orden


def _asignar(
    orden: list[int],
    tareas: dict[int, TareaPlan],
    requisitos: dict[int, set[int]],
    bloques: list[tuple[date, int]],
    usados: list[bool],
    asignacion: dict[int, list[int]],
) -> None:
    """Asignación voraz: cada entrega toma los primeros bloques libres después de sus requisitos.

    Modifica `usados` y `asignacion` (índices de bloques de cada entrega).
    Si un requisito no quedó completo, lo que depende de él no puede empezar.
    """
    for i in orden:
        desde = 0
        for r in requisitos[i]:
            if r not in asignacion:
                continue  # el requisito no está en este grupo (se planifica en otra fase)
            if len(asignacion[r]) < bloques_necesarios(tareas[r].horas):
                desde = len(bloques)  # requisito incompleto: no hay cuándo empezar
            elif asignacion[r]:
                desde = max(desde, asignacion[r][-1] + 1)
        necesita = bloques_necesarios(tareas[i].horas)
        tomados = []
        k = desde
        while k < len(bloques) and len(tomados) < necesita:
            if not usados[k]:
                usados[k] = True
                tomados.append(k)
            k += 1
        asignacion[i] = tomados


def _llega_tarde(t: TareaPlan, tomados: list[int], bloques: list[tuple[date, int]], fin_horizonte: date) -> bool:
    if t.fecha is None:
        return False  # sin fecha: nunca está "tarde"
    if len(tomados) < bloques_necesarios(t.horas):
        # No alcanzó dentro del horizonte. Solo es problema si vence dentro de él.
        return t.fecha <= fin_horizonte
    return bloques[tomados[-1]][0] > t.fecha  # el día de la fecha límite cuenta


def planificar(tareas_lista: list[TareaPlan], huecos: dict[date, list[Intervalo]], hoy: date) -> dict:
    """Arma el plan de estudio. Ver la explicación al inicio del archivo."""
    tareas = {t.id: t for t in tareas_lista}
    # Solo cuentan los requisitos que todavía están pendientes (los entregados ya no frenan).
    requisitos = {i: set(t.requisitos) & tareas.keys() for i, t in tareas.items()}
    fin_horizonte = max(huecos) if huecos else hoy

    # Todos los bloques de 30 min libres del horizonte, en orden cronológico.
    bloques = [(dia, inicio) for dia in sorted(huecos) for inicio in partir(huecos[dia], BLOQUE)]

    efectiva = _fechas_efectivas(tareas, requisitos, fin_horizonte)
    orden = _orden_base(tareas, requisitos, efectiva)
    posicion = {i: n for n, i in enumerate(orden)}

    # Motivo de cada postergada: (código, id de la entrega que lo causó)
    postergadas: dict[int, tuple[str, int | None]] = {}
    for i in orden:  # lo que ya venció no compite por el tiempo
        if tareas[i].fecha is not None and tareas[i].fecha < hoy:
            postergadas[i] = (VENCIDA, None)
            for d in dependientes(i, requisitos):
                postergadas.setdefault(d, (REQUISITO_EN_RIESGO, i))

    # ---- Pasos 3 y 4: asignar; si alguien llega tarde, postergar el grupo de menor valor por hora.
    while True:
        usados = [False] * len(bloques)
        asignacion: dict[int, list[int]] = {}
        activas = [i for i in orden if i not in postergadas]
        _asignar(activas, tareas, requisitos, bloques, usados, asignacion)

        tarde = next((i for i in activas if _llega_tarde(tareas[i], asignacion[i], bloques, fin_horizonte)), None)
        if tarde is None:
            break

        limite = tareas[tarde].fecha
        candidatas = [
            i for i in activas[: activas.index(tarde) + 1]
            if tareas[i].fecha is not None and tareas[i].fecha <= limite
        ]

        def grupo_de(c: int) -> set[int]:
            return {c} | (dependientes(c, requisitos) - postergadas.keys())

        def valor(c: int) -> tuple:
            g = grupo_de(c)
            v = valor_por_hora([tareas[x].peso_efectivo for x in g], [tareas[x].horas for x in g])
            return (v, -posicion[c])  # empate: se posterga la que va más atrás en el orden

        elegida = min(candidatas, key=valor)
        for x in grupo_de(elegida):
            postergadas[x] = (SIN_TIEMPO, tarde) if x == elegida else (REQUISITO_EN_RIESGO, elegida)

    # ---- Paso 5: las postergadas usan el tiempo que sobró.
    _asignar([i for i in orden if i in postergadas], tareas, requisitos, bloques, usados, asignacion)

    # ---- Resultado por entrega
    entregas = {}
    for i in orden:
        t = tareas[i]
        tomados = asignacion.get(i, [])
        necesita = bloques_necesarios(t.horas)
        a_tiempo = [k for k in tomados if t.fecha is None or bloques[k][0] <= t.fecha]
        en_riesgo = i in postergadas
        motivo, por = postergadas.get(i, (None, None))
        if en_riesgo and motivo == VENCIDA:
            faltan_bloques = necesita
        elif en_riesgo:
            faltan_bloques = necesita - len(a_tiempo)
        else:
            faltan_bloques = 0
        entregas[i] = {
            "fecha": t.fecha,
            "provisional": t.provisional,
            "horas": t.horas,
            "horas_planificadas": len(tomados) * BLOQUE / 60,
            "inicio": bloques[tomados[0]][0] if tomados else None,
            "termina": bloques[tomados[-1]][0] if tomados else None,
            "completa": len(tomados) >= necesita,
            "en_riesgo": en_riesgo,
            "horas_faltantes": max(0, faltan_bloques) * BLOQUE / 60,
            "motivo": motivo,
            "por": por,
        }

    # ---- Resultado por día: se juntan los bloques seguidos de la misma entrega.
    por_dia: dict[date, list[dict]] = {dia: [] for dia in sorted(huecos)}
    dueno = {k: i for i, ks in asignacion.items() for k in ks}
    for k in sorted(dueno):
        dia, inicio = bloques[k]
        lista = por_dia[dia]
        if lista and lista[-1]["entrega_id"] == dueno[k] and lista[-1]["fin"] == inicio:
            lista[-1]["fin"] = inicio + BLOQUE
        else:
            lista.append({"entrega_id": dueno[k], "inicio": inicio, "fin": inicio + BLOQUE})

    return {
        "hoy": hoy,
        "fin_horizonte": fin_horizonte,
        "orden": orden,
        "entregas": entregas,
        "dias": [
            {"fecha": dia, "minutos_libres": len(partir(huecos[dia], BLOQUE)) * BLOQUE, "bloques": por_dia[dia]}
            for dia in sorted(huecos)
        ],
        "minutos_libres": len(bloques) * BLOQUE,
        "minutos_necesarios": sum(bloques_necesarios(t.horas) for t in tareas.values()) * BLOQUE,
    }
