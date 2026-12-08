"""Cálculo de notas y de la meta de una materia (funciones puras).

No usan la base de datos ni FastAPI: reciben números y devuelven números.
Por eso se prueban directamente con pytest (tests/test_notas.py).

Idea central
------------
Cada entrega vale un % de su progreso, y cada progreso vale un % de la nota
final. Multiplicando las dos cosas sale cuánto vale la entrega en la nota final:

    peso_final = peso en el progreso × peso del progreso / 100

    Ej.: un taller vale 20 % del P2 y el P2 vale 30 % de la nota final
         → 20 × 30 / 100 = 6 % de la nota final.

Con eso se calcula:
- nota acumulada: lo que ya está asegurado con las notas registradas;
- peso por calificar: todo lo que todavía no tiene nota (incluye lo que el
  estudiante aún no cargó del sílabo, porque también falta rendirlo);
- nota máxima posible: la acumulada + sacar la nota máxima en todo lo que falta;
- nota necesaria: el promedio que hace falta en lo que queda para llegar a la meta.
"""
from dataclasses import dataclass

TOLERANCIA = 0.01  # para comparar decimales sin problemas de redondeo

# Estados de la meta
SIN_META = "sin_meta"
ASEGURADA = "asegurada"        # ya se llegó a la meta, pase lo que pase
ALCANZABLE = "alcanzable"      # se puede llegar sacando la nota necesaria en lo que falta
INALCANZABLE = "inalcanzable"  # ni sacando la nota máxima en todo lo que falta se llega


@dataclass
class EntregaCalc:
    """Lo mínimo de una entrega que hace falta para calcular notas."""

    peso: float            # % dentro de su progreso
    peso_progreso: float   # % del progreso en la nota final
    progreso: int          # número del progreso: 1, 2 o 3
    nota: float | None = None  # None = todavía sin calificar


def peso_final(peso: float, peso_progreso: float) -> float:
    """Cuánto vale la entrega en la nota final (en %)."""
    return peso * peso_progreso / 100


def estado_meta(nota_necesaria: float | None, acumulada: float, meta: float | None, escala: float) -> str:
    """Clasifica la meta según la nota que hace falta en lo que queda."""
    if meta is None:
        return SIN_META
    if acumulada >= meta - TOLERANCIA:
        return ASEGURADA  # ya se llegó: aunque saque 0 en lo que falta
    if nota_necesaria is None:
        return INALCANZABLE  # ya no queda nada por calificar y no se llegó
    if nota_necesaria > escala + TOLERANCIA:
        return INALCANZABLE
    return ALCANZABLE


def resumen_progreso(entregas: list[EntregaCalc], numero: int, peso_progreso: float) -> dict:
    """Notas de UN progreso, en la escala de la materia (sobre lo que ya tiene nota)."""
    del_progreso = [e for e in entregas if e.progreso == numero]
    calificadas = [e for e in del_progreso if e.nota is not None]
    peso_calificado = sum(e.peso for e in calificadas)  # % del progreso que ya tiene nota
    puntos = sum(e.nota * e.peso / 100 for e in calificadas)
    return {
        "numero": numero,
        "peso": peso_progreso,
        "cargado": round(sum(e.peso for e in del_progreso), 2),  # % del progreso con entregas cargadas
        "calificado": round(peso_calificado, 2),                 # % del progreso que ya tiene nota
        # Promedio de lo calificado: "en el P1 vas con 8,5".
        "promedio": round(puntos / (peso_calificado / 100), 2) if peso_calificado > 0 else None,
    }


def resumen_materia(
    entregas: list[EntregaCalc],
    pesos_progresos: dict[int, float],
    escala: float = 10,
    meta: float | None = None,
) -> dict:
    """Todo lo que la pantalla Notas necesita de una materia.

    pesos_progresos: {1: 30, 2: 30, 3: 40} — % de cada progreso en la nota final.
    """
    calificadas = [e for e in entregas if e.nota is not None]

    # Lo que ya está ganado: cada nota pesa según su peso final.
    acumulada = sum(e.nota * peso_final(e.peso, e.peso_progreso) / 100 for e in calificadas)
    peso_calificado = sum(peso_final(e.peso, e.peso_progreso) for e in calificadas)
    peso_cargado = sum(peso_final(e.peso, e.peso_progreso) for e in entregas)

    # Todo lo que aún no tiene nota (cargado o no) todavía se puede ganar.
    por_calificar = max(0.0, 100 - peso_calificado)
    maxima = acumulada + escala * por_calificar / 100

    # Nota necesaria = lo que falta para la meta, repartido en lo que queda por calificar.
    #   (meta − acumulada) / (por_calificar / 100)
    # Si ya no queda nada por calificar, no hay nota necesaria (se evita dividir entre 0).
    if meta is None or por_calificar <= TOLERANCIA:
        necesaria = None
    else:
        necesaria = (meta - acumulada) / (por_calificar / 100)

    estado = estado_meta(necesaria, acumulada, meta, escala)
    if estado == ASEGURADA:
        necesaria = 0.0  # ya está: no hace falta nada más para la meta

    return {
        "escala": escala,
        "meta": meta,
        "estado": estado,
        "acumulada": round(acumulada, 2),
        # Promedio de lo calificado hasta ahora: "vas con 8,7".
        "promedio_actual": round(acumulada / (peso_calificado / 100), 2) if peso_calificado > 0 else None,
        "maxima_posible": round(maxima, 2),
        "nota_necesaria": round(necesaria, 2) if necesaria is not None else None,
        "peso_calificado": round(peso_calificado, 2),
        "peso_por_calificar": round(por_calificar, 2),
        # Parte del sílabo que el estudiante todavía no cargó como entregas.
        "peso_sin_cargar": round(max(0.0, 100 - peso_cargado), 2),
        "progresos": [
            resumen_progreso(entregas, numero, peso) for numero, peso in sorted(pesos_progresos.items())
        ],
    }


def maxima_si_se_pierden(maxima_posible: float, escala: float, peso_final_perdido: float) -> float:
    """Impacto en la meta: la nota máxima posible si las entregas en riesgo salen con 0.

    Cada entrega perdida le quita a la máxima posible lo que habría aportado con la nota máxima:
        máxima_sin = máxima_posible − escala × Σ peso_final(en riesgo) / 100
    """
    return round(max(0.0, maxima_posible - escala * peso_final_perdido / 100), 2)
