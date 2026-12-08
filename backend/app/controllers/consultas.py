"""Consultas que comparten varios controladores.

Aquí se pasan los datos de la BD a las funciones puras de services/ (notas,
importancia y grafo). Los controladores solo llaman a estas funciones.
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dependencia, Entrega, Inscripcion
from app.services.grafo import ruta_critica
from app.services.importancia import factor_meta, peso_efectivo
from app.services.notas import EntregaCalc, peso_final, resumen_materia


def inscripciones_de(db: Session, usuario_id: int) -> list[Inscripcion]:
    return db.scalars(
        select(Inscripcion).where(Inscripcion.usuario_id == usuario_id).order_by(Inscripcion.id)
    ).all()


def resumen_de(insc: Inscripcion) -> dict:
    """Notas de una materia (services/notas.py)."""
    entregas = [
        EntregaCalc(peso=e.peso, peso_progreso=e.progreso.peso, progreso=e.progreso.numero, nota=e.nota)
        for e in insc.entregas
    ]
    pesos = {p.numero: p.peso for p in insc.asignatura.progresos}
    return resumen_materia(entregas, pesos, insc.asignatura.escala, insc.nota_meta)


def peso_final_de(e: Entrega) -> float:
    return round(peso_final(e.peso, e.progreso.peso), 4)


def pesos_efectivos(inscripciones: list[Inscripcion]) -> dict[int, float]:
    """peso_efectivo de cada entrega = peso_final × créditos × factor meta de su materia."""
    resultado = {}
    for insc in inscripciones:
        r = resumen_de(insc)
        factor = factor_meta(r["estado"], r["nota_necesaria"], insc.asignatura.escala)
        for e in insc.entregas:
            resultado[e.id] = peso_efectivo(peso_final_de(e), insc.asignatura.creditos, factor)
    return resultado


def requisitos_de(db: Session, usuario_id: int) -> dict[int, set[int]]:
    """{entrega: {requisitos}} de todas las entregas del estudiante."""
    filas = db.execute(
        select(Dependencia.entrega_id, Dependencia.requiere_id)
        .join(Entrega, Entrega.id == Dependencia.entrega_id)
        .join(Inscripcion)
        .where(Inscripcion.usuario_id == usuario_id)
    ).all()
    requisitos: dict[int, set[int]] = {}
    for entrega_id, requiere_id in filas:
        requisitos.setdefault(entrega_id, set()).add(requiere_id)
    return requisitos


def fecha_usada(e: Entrega) -> tuple[date | None, bool]:
    """(fecha, provisional): la límite real si ya llegó de Brightspace; si no, la estimada."""
    if e.fecha_limite is not None:
        return e.fecha_limite, False
    return e.fecha_estimada, True


def requisitos_pendientes(e: Entrega, entregas: dict[int, Entrega], requisitos: dict[int, set[int]]) -> list[Entrega]:
    """Requisitos de `e` que todavía no están entregados."""
    return [
        entregas[r] for r in sorted(requisitos.get(e.id, set()))
        if r in entregas and entregas[r].estado != "entregada"
    ]


def critica_de(entregas: dict[int, Entrega], requisitos: dict[int, set[int]]) -> list[int]:
    """Ruta crítica entre las entregas pendientes (la cadena de requisitos con más horas)."""
    pendientes = {i: e.horas_estimadas for i, e in entregas.items() if e.estado != "entregada"}
    if not pendientes:
        return []
    ruta, _ = ruta_critica(pendientes, {i: requisitos.get(i, set()) for i in pendientes})
    # Una "ruta" de una sola entrega no es una cadena: no se marca como crítica.
    return ruta if len(ruta) > 1 else []
