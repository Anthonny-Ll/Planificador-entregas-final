"""Dependencias entre entregas como un grafo dirigido (funciones puras).

"X requiere Y" significa que Y tiene que estar lista antes de empezar X.
Se representa con un diccionario  requisitos = {X: {Y, ...}, ...}

    Documento de Análisis  ←  Prototipo  ←  Video final
    requisitos = {"prototipo": {"analisis"}, "video": {"prototipo"}}

Aquí están:
- crea_ciclo(): antes de grabar "X requiere Y", revisa con DFS que no se forme
  un ciclo (X → Y → … → X), porque así ninguna de las dos se podría empezar;
- orden_topologico(): algoritmo de Kahn, un orden en que cada entrega va
  después de todos sus requisitos;
- ruta_critica(): la cadena de requisitos que más horas suma;
- dependientes(): todas las entregas que esperan (directa o indirectamente) a una.
"""
from collections import deque

Requisitos = dict[int, set[int]]


class CicloError(ValueError):
    """El grafo tiene un ciclo: no existe un orden posible."""


def crea_ciclo(requisitos: Requisitos, x: int, y: int) -> bool:
    """¿Agregar "x requiere y" formaría un ciclo?

    Se hace un DFS desde y siguiendo sus requisitos. Si en algún momento se llega
    a x, entonces y ya depende de x, y agregar x → y cerraría el círculo.
    """
    if x == y:
        return True  # una entrega no puede requerirse a sí misma
    pila = [y]
    visitados = set()
    while pila:
        actual = pila.pop()
        if actual == x:
            return True
        if actual in visitados:
            continue
        visitados.add(actual)
        pila.extend(requisitos.get(actual, set()))
    return False


def orden_topologico(nodos: list[int], requisitos: Requisitos) -> list[int]:
    """Kahn: primero las entregas sin requisitos; al "terminar" una, se libera a quienes la esperan.

    Los requisitos que no están en `nodos` (por ejemplo, entregas ya entregadas)
    se ignoran. Si queda alguna entrega sin ordenar, hay un ciclo → CicloError.
    """
    conjunto = set(nodos)
    pendientes = {n: len(requisitos.get(n, set()) & conjunto) for n in nodos}
    esperan_a = {n: [] for n in nodos}  # requisito → entregas que lo necesitan
    for n in nodos:
        for r in requisitos.get(n, set()) & conjunto:
            esperan_a[r].append(n)

    cola = deque(n for n in nodos if pendientes[n] == 0)
    orden = []
    while cola:
        actual = cola.popleft()
        orden.append(actual)
        for siguiente in esperan_a[actual]:
            pendientes[siguiente] -= 1
            if pendientes[siguiente] == 0:
                cola.append(siguiente)

    if len(orden) != len(nodos):
        raise CicloError("Las dependencias forman un ciclo.")
    return orden


def ruta_critica(horas: dict[int, float], requisitos: Requisitos) -> tuple[list[int], float]:
    """La cadena de requisitos con más horas en total.

    fin_temprano(e) = max(fin_temprano de sus requisitos) + horas(e)
    Se recorre en orden topológico, guardando de qué requisito vino el máximo,
    y al final se reconstruye la cadena hacia atrás desde la que termina más tarde.

    Devuelve (ids de la ruta en orden, horas totales). Sin entregas: ([], 0).
    """
    nodos = list(horas)
    if not nodos:
        return [], 0.0
    fin: dict[int, float] = {}
    anterior: dict[int, int | None] = {}
    for n in orden_topologico(nodos, requisitos):
        previos = [r for r in requisitos.get(n, set()) if r in horas]
        mejor = max(previos, key=lambda r: fin[r], default=None)
        fin[n] = (fin[mejor] if mejor is not None else 0) + horas[n]
        anterior[n] = mejor

    ultimo = max(fin, key=fin.get)
    ruta = []
    actual: int | None = ultimo
    while actual is not None:
        ruta.append(actual)
        actual = anterior[actual]
    return list(reversed(ruta)), round(fin[ultimo], 2)


def dependientes(nodo: int, requisitos: Requisitos) -> set[int]:
    """Todas las entregas que necesitan a `nodo`, directa o indirectamente."""
    esperan_a: dict[int, set[int]] = {}
    for n, reqs in requisitos.items():
        for r in reqs:
            esperan_a.setdefault(r, set()).add(n)
    resultado: set[int] = set()
    pila = [nodo]
    while pila:
        for siguiente in esperan_a.get(pila.pop(), set()):
            if siguiente not in resultado:
                resultado.add(siguiente)
                pila.append(siguiente)
    return resultado
