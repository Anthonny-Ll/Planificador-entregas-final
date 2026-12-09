"""Matriz de riesgo por materia (funciones puras).

Es la matriz clásica 3 × 3: riesgo = probabilidad × impacto.

Probabilidad (1 a 3): qué tan probable es NO llegar a la meta.
    3 Alta  → meta inalcanzable, meta en peligro por las entregas en riesgo del plan,
              o hay que sacar al menos el 85 % de la escala en lo que falta.
    2 Media → hay que sacar al menos el 60 % de la escala, o el plan tiene entregas en riesgo.
    1 Baja  → todo lo demás (meta asegurada, sin meta o meta cómoda).

Impacto (1 a 3): cuánto está en juego en la materia.
    puntos en juego = créditos × % por calificar / 100
    3 Alto  → 2 puntos o más   (ej.: 3 créditos y 75 % por calificar = 2,25)
    2 Medio → de 1 a menos de 2
    1 Bajo  → menos de 1        (ej.: queda poco por calificar)

Riesgo = probabilidad × impacto (1 a 9):
    6 a 9 → Alto · 3 a 4 → Medio · 1 a 2 → Bajo
"""
from app.services.notas import INALCANZABLE

NIVELES = {1: "Baja", 2: "Media", 3: "Alta"}
UMBRAL_ALTA = 0.85   # fracción de la escala que hay que sacar en lo que falta
UMBRAL_MEDIA = 0.60


def probabilidad(estado: str, nota_necesaria: float | None, escala: float,
                 meta_en_peligro: bool, entregas_en_riesgo: int) -> int:
    """1 = baja, 2 = media, 3 = alta probabilidad de no cumplir la meta."""
    exigencia = (nota_necesaria / escala) if nota_necesaria is not None and escala > 0 else 0.0
    if estado == INALCANZABLE or meta_en_peligro or exigencia >= UMBRAL_ALTA:
        return 3
    if exigencia >= UMBRAL_MEDIA or entregas_en_riesgo > 0:
        return 2
    return 1


def puntos_en_juego(creditos: int, por_calificar: float) -> float:
    """Créditos × porcentaje de la nota que todavía no tiene calificación."""
    return round(creditos * por_calificar / 100, 2)


def impacto(creditos: int, por_calificar: float) -> int:
    """1 = bajo, 2 = medio, 3 = alto impacto."""
    puntos = puntos_en_juego(creditos, por_calificar)
    if puntos >= 2:
        return 3
    if puntos >= 1:
        return 2
    return 1


def nivel(riesgo: int) -> str:
    if riesgo >= 6:
        return "Alto"
    if riesgo >= 3:
        return "Medio"
    return "Bajo"


def ordenar(filas: list[dict]) -> list[dict]:
    """De la materia con más riesgo a la de menos.

    Desempates: mayor probabilidad, luego mayor nota necesaria, luego nombre.
    """
    return sorted(filas, key=lambda f: (-f["riesgo"], -f["probabilidad"],
                                        -(f["nota_necesaria"] or 0), f["materia"]))
