"""Rutas del planificador: dependencias entre entregas, horario, disponibilidad y el plan de estudio.

El plan NO se guarda en la BD: se calcula cada vez que se pide con
services/planificador.py, a partir de las entregas pendientes, sus requisitos,
la importancia de cada una (services/importancia.py) y los huecos libres
(services/intervalos.py).
"""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.controllers.consultas import (
    critica_de, fecha_usada, inscripciones_de, peso_final_de, pesos_efectivos, requisitos_de, resumen_de,
)
from app.controllers.errores import rechazar
from app.controllers.estudiante_controller import mi_entrega, mi_inscripcion
from app.core.database import get_db
from app.core.security import solo_estudiante
from app.models import BloqueClase, Dependencia, Disponibilidad, Usuario
from app.schemas import (
    BloqueClaseIn, BloqueClaseOut, DisponibilidadOut, PlanOut, RequisitoIn, RequisitosOut, VentanaIn,
)
from app.services.brightspace import ZONA_QUITO
from app.services.grafo import crea_ciclo
from app.services.intervalos import a_minutos, a_texto, restar, total_minutos, unir
from app.services.notas import INALCANZABLE, TOLERANCIA, maxima_si_se_pierden
from app.services import riesgo as matriz
from app.services.planificador import (
    HORIZONTE_DIAS, REQUISITO_EN_RIESGO, SIN_TIEMPO, VENCIDA, TareaPlan, construir_huecos, planificar,
)
from app.services.validaciones import DIAS, validar_franja, validar_sin_cruces

router = APIRouter(prefix="/api", tags=["Planificador"])


def hoy_en_quito() -> date:
    """El servidor de Render está en UTC: a las 20:00 de Quito allá ya es "mañana"."""
    return datetime.now(ZONA_QUITO).date()


def ddmm(fecha: date | None) -> str:
    return fecha.strftime("%d/%m") if fecha else "sin fecha"


# ------------------------------------------------------------ Dependencias
@router.post("/entregas/{entrega_id}/requisitos", response_model=RequisitosOut, status_code=201)
def agregar_requisito(entrega_id: int, datos: RequisitoIn, db: Session = Depends(get_db),
                      usuario: Usuario = Depends(solo_estudiante)):
    """"Esta entrega requiere otra". Se rechaza con 409 si se forma un ciclo."""
    entrega = mi_entrega(db, entrega_id, usuario)
    requisito = mi_entrega(db, datos.requiere_id, usuario)
    mensaje = "No se agregó el requisito."
    requisitos = requisitos_de(db, usuario.id)
    if requisito.id in requisitos.get(entrega.id, set()):
        rechazar(mensaje, [f"«{entrega.titulo}» ya requiere «{requisito.titulo}»."], 409)
    if crea_ciclo(requisitos, entrega.id, requisito.id):
        motivo = ("Una entrega no puede requerirse a sí misma." if entrega.id == requisito.id else
                  f"«{requisito.titulo}» ya depende (directa o indirectamente) de «{entrega.titulo}»: "
                  "se formaría un ciclo y ninguna de las dos se podría empezar.")
        rechazar(mensaje, [motivo], 409)

    db.add(Dependencia(entrega_id=entrega.id, requiere_id=requisito.id))
    db.commit()

    # Se acepta, pero se avisa si el requisito vence DESPUÉS de la entrega que lo necesita.
    advertencia = None
    f_entrega, _ = fecha_usada(entrega)
    f_requisito, _ = fecha_usada(requisito)
    if f_entrega and f_requisito and f_requisito > f_entrega:
        advertencia = (f"«{requisito.titulo}» vence el {ddmm(f_requisito)}, después que «{entrega.titulo}» "
                       f"({ddmm(f_entrega)}). El plan la adelantará para que llegue a tiempo.")
    return {"entrega_id": entrega.id, "requisitos": sorted(requisitos.get(entrega.id, set()) | {requisito.id}),
            "advertencia": advertencia}


@router.delete("/entregas/{entrega_id}/requisitos/{requiere_id}", status_code=204)
def quitar_requisito(entrega_id: int, requiere_id: int, db: Session = Depends(get_db),
                     usuario: Usuario = Depends(solo_estudiante)):
    mi_entrega(db, entrega_id, usuario)
    dep = db.get(Dependencia, (entrega_id, requiere_id))
    if dep is None:
        raise HTTPException(404, "Requisito no encontrado")
    db.delete(dep)
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------ Horario de clases
def bloque_a_salida(b: BloqueClase) -> dict:
    materia = None
    if b.inscripcion is not None:
        materia = {"id": b.inscripcion.id, "nombre": b.inscripcion.asignatura.nombre, "color": b.inscripcion.color}
    return {"id": b.id, "dia_semana": b.dia_semana, "hora_inicio": b.hora_inicio, "hora_fin": b.hora_fin,
            "inscripcion_id": b.inscripcion_id, "materia": materia}


def mis_bloques(db: Session, usuario_id: int) -> list[BloqueClase]:
    return db.scalars(
        select(BloqueClase).where(BloqueClase.usuario_id == usuario_id)
        .order_by(BloqueClase.dia_semana, BloqueClase.hora_inicio)
    ).all()


@router.get("/horario", response_model=list[BloqueClaseOut])
def horario(db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    return [bloque_a_salida(b) for b in mis_bloques(db, usuario.id)]


@router.post("/horario", response_model=BloqueClaseOut, status_code=201)
def agregar_clase(datos: BloqueClaseIn, db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    mensaje = "No se guardó la clase."
    errores = validar_franja(datos.dia_semana, datos.hora_inicio, datos.hora_fin)
    if errores:
        rechazar(mensaje, errores)
    if datos.inscripcion_id is not None:
        mi_inscripcion(db, datos.inscripcion_id, usuario)  # 404 si no es suya
    existentes = [(b.dia_semana, b.hora_inicio, b.hora_fin) for b in mis_bloques(db, usuario.id)]
    errores = validar_sin_cruces(existentes + [(datos.dia_semana, datos.hora_inicio, datos.hora_fin)], "clase")
    if errores:
        rechazar(mensaje, errores)
    bloque = BloqueClase(usuario_id=usuario.id, **datos.model_dump())
    db.add(bloque)
    db.commit()
    db.refresh(bloque)
    return bloque_a_salida(bloque)


@router.delete("/horario/{bloque_id}", status_code=204)
def quitar_clase(bloque_id: int, db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    bloque = db.get(BloqueClase, bloque_id)
    if bloque is None or bloque.usuario_id != usuario.id:
        raise HTTPException(404, "Clase no encontrada")
    db.delete(bloque)
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------ Disponibilidad
def intervalos_por_dia(filas) -> dict[int, list[tuple[int, int]]]:
    """Filas con dia_semana, hora_inicio y hora_fin → {día: [(inicio, fin) en minutos]}."""
    dias: dict[int, list[tuple[int, int]]] = {}
    for f in filas:
        dias.setdefault(f.dia_semana, []).append((a_minutos(f.hora_inicio), a_minutos(f.hora_fin)))
    return dias


def mi_disponibilidad(db: Session, usuario_id: int) -> list[Disponibilidad]:
    return db.scalars(
        select(Disponibilidad).where(Disponibilidad.usuario_id == usuario_id)
        .order_by(Disponibilidad.dia_semana, Disponibilidad.hora_inicio)
    ).all()


def disponibilidad_a_salida(db: Session, usuario_id: int) -> dict:
    """Ventanas guardadas + huecos libres de cada día (disponibilidad − clases)."""
    ventanas = mi_disponibilidad(db, usuario_id)
    disp = intervalos_por_dia(ventanas)
    clases = intervalos_por_dia(mis_bloques(db, usuario_id))
    libres = []
    for dia in range(7):
        huecos = restar(disp.get(dia, []), clases.get(dia, []))
        libres.append({
            "dia_semana": dia,
            "horas_libres": round(total_minutos(huecos) / 60, 2),
            "huecos": [[a_texto(i), a_texto(f)] for i, f in unir(huecos)],
        })
    return {
        "ventanas": [{"dia_semana": v.dia_semana, "hora_inicio": v.hora_inicio, "hora_fin": v.hora_fin}
                     for v in ventanas],
        "libres": libres,
        "horas_semana": round(sum(d["horas_libres"] for d in libres), 2),
    }


@router.get("/disponibilidad", response_model=DisponibilidadOut)
def disponibilidad(db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    return disponibilidad_a_salida(db, usuario.id)


@router.put("/disponibilidad", response_model=DisponibilidadOut)
def guardar_disponibilidad(ventanas: list[VentanaIn], db: Session = Depends(get_db),
                           usuario: Usuario = Depends(solo_estudiante)):
    """Reemplaza todas las ventanas de estudio de la semana (se valida todo antes de grabar)."""
    errores = []
    for v in ventanas:
        errores += [f"{DIAS[v.dia_semana].capitalize() if 0 <= v.dia_semana <= 6 else 'Día'}: {e}"
                    for e in validar_franja(v.dia_semana, v.hora_inicio, v.hora_fin)]
    if not errores:
        errores = validar_sin_cruces([(v.dia_semana, v.hora_inicio, v.hora_fin) for v in ventanas], "ventana")
    if errores:
        rechazar("No se guardó la disponibilidad.", errores)
    db.execute(delete(Disponibilidad).where(Disponibilidad.usuario_id == usuario.id))
    db.add_all(Disponibilidad(usuario_id=usuario.id, **v.model_dump()) for v in ventanas)
    db.commit()
    return disponibilidad_a_salida(db, usuario.id)


# ------------------------------------------------------------ Plan de estudio
def texto_motivo(codigo: str | None, por, fecha: date | None, titulos: dict, fechas: dict, propio: int) -> str | None:
    if codigo == VENCIDA:
        return f"La fecha ({ddmm(fecha)}) ya pasó y todavía no está entregada."
    if codigo == SIN_TIEMPO and por == propio:
        return (f"No alcanza el tiempo libre antes del {ddmm(fecha)} para todo lo que vence hasta ese día; "
                "se priorizó lo que más pesa para tus metas.")
    if codigo == SIN_TIEMPO:
        return (f"Se dejó para después para que «{titulos.get(por, '?')}» (vence el {ddmm(fechas.get(por))}) "
                "llegue a tiempo: esta vale menos por cada hora de trabajo.")
    if codigo == REQUISITO_EN_RIESGO:
        return f"Depende de «{titulos.get(por, '?')}», que está en riesgo."
    return None


@router.get("/planificador", response_model=PlanOut)
def plan_de_estudio(
    hoy: date | None = None,
    dias: int = Query(HORIZONTE_DIAS, ge=1, le=HORIZONTE_DIAS),
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(solo_estudiante),
):
    """Plan completo: bloques por día, entregas en riesgo, provisionales e impacto en cada meta."""
    hoy = hoy or hoy_en_quito()
    inscripciones = inscripciones_de(db, usuario.id)
    entregas = {e.id: e for insc in inscripciones for e in insc.entregas}
    requisitos = requisitos_de(db, usuario.id)
    pesos = pesos_efectivos(inscripciones)

    tareas = []
    for e in entregas.values():
        if e.estado == "entregada":
            continue
        fecha, provisional = fecha_usada(e)
        tareas.append(TareaPlan(id=e.id, fecha=fecha, horas=e.horas_estimadas, peso_efectivo=pesos[e.id],
                                provisional=provisional, requisitos=requisitos.get(e.id, set())))

    ventanas = mi_disponibilidad(db, usuario.id)
    huecos = construir_huecos(hoy, intervalos_por_dia(ventanas), intervalos_por_dia(mis_bloques(db, usuario.id)), dias)
    plan = planificar(tareas, huecos, hoy)
    critica = critica_de(entregas, requisitos)

    titulos = {i: e.titulo for i, e in entregas.items()}
    fechas = {t.id: t.fecha for t in tareas}
    salida_entregas = []
    for i in plan["orden"]:
        e, p = entregas[i], plan["entregas"][i]
        salida_entregas.append({
            "id": e.id, "titulo": e.titulo, "tipo": e.tipo, "inscripcion_id": e.inscripcion_id,
            "materia": e.inscripcion.asignatura.nombre, "color": e.inscripcion.color, "estado": e.estado,
            "fecha": p["fecha"], "provisional": p["provisional"], "horas": p["horas"],
            "horas_planificadas": p["horas_planificadas"], "inicio": p["inicio"], "termina": p["termina"],
            "en_riesgo": p["en_riesgo"], "horas_faltantes": p["horas_faltantes"],
            "motivo": texto_motivo(p["motivo"], p["por"], p["fecha"], titulos, fechas, e.id),
            "peso_final": round(peso_final_de(e), 2), "peso_efectivo": round(pesos[e.id], 2),
            "critica": e.id in critica,
        })

    # Impacto en la meta: ¿qué pasa si se pierden (nota 0) las entregas en riesgo?
    metas = []
    matriz_riesgo = []
    for insc in inscripciones:
        r = resumen_de(insc)
        en_riesgo = [e for e in insc.entregas if plan["entregas"].get(e.id, {}).get("en_riesgo")]
        maxima_sin = maxima_si_se_pierden(r["maxima_posible"], insc.asignatura.escala,
                                          sum(peso_final_de(e) for e in en_riesgo))
        metas.append({
            "inscripcion_id": insc.id, "materia": insc.asignatura.nombre, "color": insc.color,
            "meta": insc.nota_meta, "estado": r["estado"], "maxima_posible": r["maxima_posible"],
            "maxima_si_se_pierde_lo_en_riesgo": maxima_sin,
            "meta_en_peligro": insc.nota_meta is not None and r["estado"] != INALCANZABLE
                               and maxima_sin < insc.nota_meta - TOLERANCIA,
            "entregas_en_riesgo": len(en_riesgo),
        })

        # Matriz de riesgo: probabilidad (de no llegar a la meta) × impacto (lo que está en juego).
        creditos = insc.asignatura.creditos
        prob = matriz.probabilidad(r["estado"], r["nota_necesaria"], insc.asignatura.escala,
                                   metas[-1]["meta_en_peligro"], len(en_riesgo))
        imp = matriz.impacto(creditos, r["peso_por_calificar"])
        matriz_riesgo.append({
            "inscripcion_id": insc.id, "materia": insc.asignatura.nombre, "color": insc.color,
            "creditos": creditos, "meta": insc.nota_meta, "estado": r["estado"],
            "nota_necesaria": r["nota_necesaria"],
            "minima_posible": r["acumulada"],  # si saca 0 en todo lo que falta
            "maxima_posible": r["maxima_posible"],
            "puntos_en_juego": matriz.puntos_en_juego(creditos, r["peso_por_calificar"]),
            "entregas_en_riesgo": len(en_riesgo),
            "probabilidad": prob, "probabilidad_texto": matriz.NIVELES[prob],
            "impacto": imp, "impacto_texto": matriz.NIVELES[imp],
            "riesgo": prob * imp, "nivel": matriz.nivel(prob * imp),
        })

    avisos = []
    if not ventanas:
        avisos.append("Todavía no configuraste tu disponibilidad: ve a Horario para indicar cuándo puedes estudiar.")
    sin_fecha = [t for t in tareas if t.fecha is None]
    if sin_fecha:
        avisos.append(f"{len(sin_fecha)} entrega(s) no tienen fecha (ni estimada ni de Brightspace): "
                      "se planifican al final.")
    en_riesgo_total = sum(1 for p in plan["entregas"].values() if p["en_riesgo"])
    if en_riesgo_total:
        avisos.append(f"{en_riesgo_total} entrega(s) en riesgo: el tiempo libre no alcanza para todo.")

    return {
        "hoy": plan["hoy"], "fin_horizonte": plan["fin_horizonte"],
        "horas_libres": plan["minutos_libres"] / 60, "horas_necesarias": plan["minutos_necesarios"] / 60,
        "avisos": avisos,
        "dias": [
            {"fecha": d["fecha"], "horas_libres": round(d["minutos_libres"] / 60, 2),
             "horas_planificadas": round(sum(b["fin"] - b["inicio"] for b in d["bloques"]) / 60, 2),
             "bloques": [{"entrega_id": b["entrega_id"], "inicio": a_texto(b["inicio"]), "fin": a_texto(b["fin"])}
                         for b in d["bloques"]]}
            for d in plan["dias"]
        ],
        "entregas": salida_entregas,
        "metas": metas,
        "matriz_riesgo": matriz.ordenar(matriz_riesgo),
        "ruta_critica": critica,
    }
