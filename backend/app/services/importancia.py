"""Importancia de cada entrega para el planificador (funciones puras).

Dos entregas pueden valer lo mismo en la nota final y aun así no ser igual de
importantes: si en una materia la meta ya está asegurada y en otra está en
peligro, conviene darle más tiempo a la segunda. Eso lo mide el factor meta.

    exigencia(materia)   = nota_necesaria / escala          (limitada entre 0 y 1)
    factor_meta(materia) = 0,5 + exigencia                  (entre 0,5 y 1,5)
    peso_efectivo(e)     = peso_final(e) × créditos × factor_meta

- Meta asegurada → 0,5 (la materia ya está "salvada").
- Meta exigente  → hasta 1,5.
- Meta inalcanzable → 1,5 (se avisa aparte).
- Sin meta → 1 (neutral).

Para decidir qué postergar cuando no alcanza el tiempo se usa el valor por hora
de un GRUPO (una entrega más todas las que dependen de ella, porque si se
posterga un requisito, lo que lo espera también se atrasa):

    valor_por_hora(grupo) = Σ peso_efectivo / Σ horas_estimadas
"""
from app.services.notas import ASEGURADA, INALCANZABLE, SIN_META

FACTOR_MIN = 0.5
FACTOR_MAX = 1.5
FACTOR_NEUTRO = 1.0


def exigencia(nota_necesaria: float | None, escala: float) -> float:
    """Qué tan cerca de la nota máxima tiene que sacar en lo que falta (0 a 1)."""
    if nota_necesaria is None or escala <= 0:
        return 0.0
    return min(1.0, max(0.0, nota_necesaria / escala))


def factor_meta(estado: str, nota_necesaria: float | None, escala: float) -> float:
    """Multiplicador de 0,5 a 1,5 según cuánto está en juego la meta de la materia."""
    if estado == SIN_META:
        return FACTOR_NEUTRO
    if estado == ASEGURADA:
        return FACTOR_MIN
    if estado == INALCANZABLE:
        return FACTOR_MAX
    return round(FACTOR_MIN + exigencia(nota_necesaria, escala), 4)


def peso_efectivo(peso_final: float, creditos: int, factor: float) -> float:
    """Lo que "vale" la entrega para el plan: su peso en la nota × créditos × factor meta."""
    return round(peso_final * creditos * factor, 4)


def valor_por_hora(pesos: list[float], horas: list[float]) -> float:
    """Peso efectivo que se gana por cada hora de trabajo en un grupo de entregas."""
    total_horas = sum(horas)
    if total_horas <= 0:
        return 0.0
    return sum(pesos) / total_horas
