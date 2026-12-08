"""Rutas de la sincronización con Brightspace.

Flujo:
1. El estudiante guarda su enlace de Calendario → Suscribirse (PUT /api/configuracion/calendario).
2. POST /api/sincronizar descarga el .ics, lo lee (services/brightspace.py) y:
   - actualiza las fechas de las entregas que ya estaban vinculadas (por UID);
   - vincula las que se parecen claramente a una entrega del sílabo (difflib);
   - deja el resto en eventos_sin_vincular para que el estudiante decida.
3. GET /api/sincronizar/pendientes muestra los cursos nuevos y las tareas por vincular.
4. POST /api/sincronizar/cursos asocia un curso a una materia (o lo ignora).
5. POST /api/sincronizar/vincular vincula una tarea con una entrega, crea una nueva o la ignora.

Sin enlace también se puede probar: POST /api/sincronizar/archivo recibe el texto de un .ics.
El enlace NUNCA se devuelve completo ni se escribe en los logs.
"""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.controllers.errores import rechazar
from app.controllers.estudiante_controller import mi_entrega, mi_inscripcion, peso_cargado
from app.core.database import get_db
from app.core.security import solo_estudiante
from app.models import CalendarioConfig, CursoBrightspace, Entrega, EventoSinVincular, Periodo, Progreso, Usuario
from app.schemas import (
    ArchivoIcsIn, AsociarCursoIn, CalendarioIn, CalendarioOut, ResumenSincronizacionOut, VincularIn,
)
from app.services import brightspace as bs
from app.services.validaciones import validar_entrega

router = APIRouter(prefix="/api", tags=["Brightspace"])


def mi_config(db: Session, usuario: Usuario) -> CalendarioConfig:
    config = db.get(CalendarioConfig, usuario.id)
    if config is None:
        config = CalendarioConfig(usuario_id=usuario.id)
        db.add(config)
    return config


def config_a_salida(config: CalendarioConfig) -> dict:
    return {
        "configurado": bool(config.calendario_url),
        "enlace": bs.enmascarar(config.calendario_url or ""),  # nunca el enlace completo
        "inicio_semestre": config.inicio_semestre,
        "ultima_sincronizacion": config.ultima_sincronizacion.isoformat(timespec="minutes")
        if config.ultima_sincronizacion else None,
        "ultimo_resumen": json.loads(config.ultimo_resumen) if config.ultimo_resumen else None,
    }


@router.get("/configuracion/calendario", response_model=CalendarioOut)
def ver_calendario(db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    config = mi_config(db, usuario)
    db.commit()
    return config_a_salida(config)


@router.put("/configuracion/calendario", response_model=CalendarioOut)
def guardar_calendario(datos: CalendarioIn, db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    """Guarda el enlace (400 si no es de Brightspace) y el inicio del semestre. "" borra el enlace."""
    config = mi_config(db, usuario)
    if datos.calendario_url is not None:
        url = datos.calendario_url.strip()
        if url and not bs.enlace_valido(url):
            # El mensaje no repite lo que se envió: podría ser un token real.
            rechazar("No se guardó el enlace.", [
                "El enlace debe ser el de Brightspace → Calendario → Suscribirse "
                "(https://….brightspace.com/d2l/le/calendar/feed/user/feed.ics?token=…)."], 400)
        config.calendario_url = url or None
    if datos.inicio_semestre is not None:
        config.inicio_semestre = datos.inicio_semestre
    db.commit()
    return config_a_salida(config)


# ------------------------------------------------------------ procesar tareas
def inicio_del_semestre(db: Session, config: CalendarioConfig):
    """El que configuró el estudiante o, si no, el inicio del período activo."""
    if config.inicio_semestre:
        return config.inicio_semestre
    periodo = db.scalar(select(Periodo).where(Periodo.activo.is_(True)))
    return periodo.fecha_inicio if periodo else None


def mis_entregas(db: Session, usuario: Usuario) -> list[Entrega]:
    from app.models import Inscripcion
    return db.scalars(select(Entrega).join(Inscripcion).where(Inscripcion.usuario_id == usuario.id)).all()


def aplicar_fechas(e: Entrega, t: bs.TareaBS) -> bool:
    """Copia las fechas de Brightspace a la entrega. Devuelve True si alguna cambió."""
    cambio = False
    if t.fecha_limite and e.fecha_limite != t.fecha_limite:
        cambio = e.fecha_limite is not None  # la primera vez no es un "cambio"
        e.fecha_limite = t.fecha_limite
    if t.fecha_disponible and e.fecha_disponible != t.fecha_disponible:
        e.fecha_disponible = t.fecha_disponible
    e.uid_brightspace = t.uid
    e.activada = True
    return cambio


def procesar(db: Session, usuario: Usuario, tareas: list[bs.TareaBS], solo_ou: str | None = None) -> dict:
    """Clasifica las tareas (services/brightspace.clasificar) y graba el resultado."""
    cursos = {c.ou: c.inscripcion_id for c in
              db.scalars(select(CursoBrightspace).where(CursoBrightspace.usuario_id == usuario.id))}
    entregas = {e.id: e for e in mis_entregas(db, usuario)}
    por_uid = {e.uid_brightspace: e.id for e in entregas.values() if e.uid_brightspace}
    materia_de_ou = {ou: insc for ou, insc in cursos.items() if insc is not None}
    no_activadas = {
        ou: [(e.id, e.titulo) for e in entregas.values() if e.inscripcion_id == insc and not e.uid_brightspace]
        for ou, insc in materia_de_ou.items()
    }
    ignorados = set(db.scalars(select(EventoSinVincular.uid).where(
        EventoSinVincular.usuario_id == usuario.id, EventoSinVincular.ignorado.is_(True))))
    tareas = [t for t in tareas if t.uid not in ignorados or t.uid in por_uid]
    r = bs.clasificar(tareas, cursos, por_uid, no_activadas)

    cambiadas = sum(aplicar_fechas(entregas[i], t) for i, t in r.actualizar)
    for i, t in r.vincular:
        aplicar_fechas(entregas[i], t)

    # Los eventos por vincular se vuelven a crear (menos los que el estudiante ignoró).
    borrar = delete(EventoSinVincular).where(EventoSinVincular.usuario_id == usuario.id,
                                             EventoSinVincular.ignorado.is_(False))
    if solo_ou is not None:
        borrar = borrar.where(EventoSinVincular.curso_ou == solo_ou)
    db.execute(borrar)
    ya_estan = set(db.scalars(select(EventoSinVincular.uid).where(EventoSinVincular.usuario_id == usuario.id)))
    pendientes = r.sin_vincular + [t for lista in r.cursos_nuevos.values() for t in lista]
    for t in pendientes:
        if t.uid in ya_estan:
            continue
        ya_estan.add(t.uid)
        db.add(EventoSinVincular(
            usuario_id=usuario.id, uid=t.uid, curso_ou=t.ou, titulo=t.titulo[:300],
            fecha_limite=t.fecha_limite, fecha_disponible=t.fecha_disponible,
            descripcion=t.descripcion[:2000], peso_sugerido=t.peso_sugerido,
        ))
    db.commit()
    return {
        "nuevas": len(r.vincular), "fechas_cambiadas": cambiadas,
        "por_vincular": len(r.sin_vincular), "cursos_nuevos": len(r.cursos_nuevos),
    }


def sincronizar_texto(db: Session, usuario: Usuario, texto: str) -> dict:
    config = mi_config(db, usuario)
    try:
        eventos = bs.leer_ics(texto)
    except bs.ErrorBrightspace as e:
        rechazar("No se pudo leer el calendario.", [str(e)], 400)
    tareas = bs.agrupar_tareas(eventos, inicio_del_semestre(db, config))
    conteo = procesar(db, usuario, tareas)
    resumen = {
        "eventos_leidos": len(eventos), "tareas_del_semestre": len(tareas), **conteo,
        "mensaje": (f"{conteo['nuevas']} tarea(s) nueva(s), {conteo['fechas_cambiadas']} fecha(s) cambiada(s), "
                    f"{conteo['por_vincular']} por vincular"
                    + (f" y {conteo['cursos_nuevos']} curso(s) nuevo(s)." if conteo["cursos_nuevos"] else ".")),
    }
    config.ultima_sincronizacion = datetime.now(bs.ZONA_QUITO).replace(tzinfo=None)
    config.ultimo_resumen = json.dumps(resumen)
    db.commit()
    return resumen


@router.post("/sincronizar", response_model=ResumenSincronizacionOut)
def sincronizar(db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    """Descarga el calendario de Brightspace y lo procesa. 502 si Brightspace no responde."""
    config = mi_config(db, usuario)
    if not config.calendario_url:
        rechazar("Falta el enlace del calendario.", ["Pega primero tu enlace de Brightspace."], 400)
    try:
        texto = bs.descargar(config.calendario_url)
    except bs.ErrorBrightspace as e:
        # Se mantiene lo último sincronizado: no se borra nada.
        rechazar("No se pudo sincronizar.", [str(e)], 502)
    return sincronizar_texto(db, usuario, texto)


@router.post("/sincronizar/archivo", response_model=ResumenSincronizacionOut)
def sincronizar_archivo(datos: ArchivoIcsIn, db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    """Igual que /sincronizar pero con el texto de un .ics descargado a mano (sirve para la demo)."""
    if len(datos.contenido) > 5_000_000:
        rechazar("Archivo demasiado grande.", ["El calendario no puede pasar de 5 MB."], 413)
    return sincronizar_texto(db, usuario, datos.contenido)


# ------------------------------------------------------------ pendientes
@router.get("/sincronizar/pendientes")
def pendientes(db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    """Cursos sin materia (con ejemplos de sus tareas) y tareas por vincular (con candidatas)."""
    cursos = {c.ou: c for c in db.scalars(select(CursoBrightspace).where(CursoBrightspace.usuario_id == usuario.id))}
    eventos = db.scalars(
        select(EventoSinVincular).where(EventoSinVincular.usuario_id == usuario.id,
                                        EventoSinVincular.ignorado.is_(False))
        .order_by(EventoSinVincular.fecha_limite)
    ).all()
    entregas = mis_entregas(db, usuario)

    cursos_nuevos: dict[str, list] = {}
    por_vincular = []
    for ev in eventos:
        curso = cursos.get(ev.curso_ou)
        if curso is None:
            cursos_nuevos.setdefault(ev.curso_ou or "?", []).append(
                {"titulo": ev.titulo, "fecha_limite": ev.fecha_limite})
            continue
        if curso.inscripcion_id is None:
            continue
        candidatas = sorted(
            ({"id": e.id, "titulo": e.titulo, "progreso": e.progreso.numero, "fecha_estimada": e.fecha_estimada,
              "similitud": round(bs.similitud(ev.titulo, e.titulo), 2)}
             for e in entregas if e.inscripcion_id == curso.inscripcion_id and not e.uid_brightspace),
            key=lambda c: -c["similitud"],
        )
        insc = mi_inscripcion(db, curso.inscripcion_id, usuario)
        por_vincular.append({
            "uid": ev.uid, "ou": ev.curso_ou, "titulo": ev.titulo, "fecha_limite": ev.fecha_limite,
            "fecha_disponible": ev.fecha_disponible, "peso_sugerido": ev.peso_sugerido,
            "descripcion": ev.descripcion[:300], "inscripcion_id": insc.id, "materia": insc.asignatura.nombre,
            "progresos": [{"id": p.id, "numero": p.numero, "peso": p.peso} for p in insc.asignatura.progresos],
            "candidatas": candidatas,
        })
    return {
        "cursos_nuevos": [{"ou": ou, "tareas": len(lista), "ejemplos": lista[:3]} for ou, lista in cursos_nuevos.items()],
        "por_vincular": por_vincular,
        "cursos": [
            {"ou": c.ou, "inscripcion_id": c.inscripcion_id,
             "materia": mi_inscripcion(db, c.inscripcion_id, usuario).asignatura.nombre if c.inscripcion_id else None}
            for c in cursos.values()
        ],
    }


@router.post("/sincronizar/cursos", response_model=ResumenSincronizacionOut)
def asociar_curso(datos: AsociarCursoIn, db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    """Asocia un curso de Brightspace a una materia (o lo ignora) y procesa sus tareas guardadas."""
    if datos.inscripcion_id is not None:
        mi_inscripcion(db, datos.inscripcion_id, usuario)
        otro = db.scalar(select(CursoBrightspace).where(
            CursoBrightspace.usuario_id == usuario.id, CursoBrightspace.inscripcion_id == datos.inscripcion_id,
            CursoBrightspace.ou != datos.ou))
        if otro:
            rechazar("No se asoció el curso.", [f"Esa materia ya está asociada al curso {otro.ou}."], 409)
    curso = db.get(CursoBrightspace, (usuario.id, datos.ou))
    if curso is None:
        curso = CursoBrightspace(usuario_id=usuario.id, ou=datos.ou)
        db.add(curso)
    curso.inscripcion_id = datos.inscripcion_id
    db.commit()

    guardados = db.scalars(select(EventoSinVincular).where(
        EventoSinVincular.usuario_id == usuario.id, EventoSinVincular.curso_ou == datos.ou,
        EventoSinVincular.ignorado.is_(False))).all()
    tareas = [bs.TareaBS(uid=e.uid, ou=e.curso_ou, titulo=e.titulo, fecha_limite=e.fecha_limite,
                         fecha_disponible=e.fecha_disponible, descripcion=e.descripcion,
                         peso_sugerido=e.peso_sugerido) for e in guardados]
    if datos.inscripcion_id is None:  # curso ignorado: sus tareas ya no se muestran
        db.execute(delete(EventoSinVincular).where(EventoSinVincular.usuario_id == usuario.id,
                                                   EventoSinVincular.curso_ou == datos.ou))
        db.commit()
        conteo = {"nuevas": 0, "fechas_cambiadas": 0, "por_vincular": 0, "cursos_nuevos": 0}
        mensaje = f"Curso {datos.ou} ignorado."
    else:
        conteo = procesar(db, usuario, tareas, solo_ou=datos.ou)
        mensaje = f"Curso asociado: {conteo['nuevas']} tarea(s) vinculada(s) y {conteo['por_vincular']} por vincular."
    return {"eventos_leidos": len(tareas), "tareas_del_semestre": len(tareas), **conteo, "mensaje": mensaje}


@router.post("/sincronizar/vincular")
def vincular(datos: VincularIn, db: Session = Depends(get_db), usuario: Usuario = Depends(solo_estudiante)):
    """Vincula una tarea de Brightspace con una entrega del sílabo, crea una entrega nueva o la ignora."""
    evento = db.scalar(select(EventoSinVincular).where(
        EventoSinVincular.usuario_id == usuario.id, EventoSinVincular.uid == datos.uid))
    if evento is None:
        raise HTTPException(404, "Tarea de Brightspace no encontrada")
    mensaje = "No se vinculó la tarea."
    tarea = bs.TareaBS(uid=evento.uid, ou=evento.curso_ou, titulo=evento.titulo,
                       fecha_limite=evento.fecha_limite, fecha_disponible=evento.fecha_disponible)

    if datos.ignorar:
        evento.ignorado = True
        db.commit()
        return {"mensaje": f"«{evento.titulo}» se ignorará en las próximas sincronizaciones."}

    curso = db.get(CursoBrightspace, (usuario.id, evento.curso_ou or ""))
    if curso is None or curso.inscripcion_id is None:
        rechazar(mensaje, ["Primero asocia el curso de esta tarea con una de tus materias."])
    insc = mi_inscripcion(db, curso.inscripcion_id, usuario)

    if datos.entrega_id is not None:
        entrega = mi_entrega(db, datos.entrega_id, usuario)
        if entrega.inscripcion_id != insc.id:
            rechazar(mensaje, [f"La entrega elegida no es de {insc.asignatura.nombre}."])
        if entrega.uid_brightspace and entrega.uid_brightspace != evento.uid:
            rechazar(mensaje, [f"«{entrega.titulo}» ya está vinculada con otra tarea de Brightspace."], 409)
    elif datos.crear is not None:
        progreso = db.get(Progreso, datos.crear.progreso_id)
        if progreso is None or progreso.asignatura_id != insc.asignatura_id:
            rechazar(mensaje, ["El progreso elegido no pertenece a esa materia."])
        titulo = evento.titulo[:200]
        errores = validar_entrega(titulo, datos.crear.tipo, datos.crear.peso, datos.crear.horas_estimadas,
                                  peso_cargado(db, insc.id, progreso.id))
        if errores:
            rechazar(mensaje, errores)
        entrega = Entrega(inscripcion_id=insc.id, progreso_id=progreso.id, titulo=titulo.strip(),
                          tipo=datos.crear.tipo, peso=round(datos.crear.peso, 2),
                          horas_estimadas=datos.crear.horas_estimadas)
        db.add(entrega)
    else:
        rechazar(mensaje, ["Elige una entrega del sílabo, crea una nueva o ignora la tarea."])

    aplicar_fechas(entrega, tarea)
    db.delete(evento)
    db.commit()
    return {"mensaje": f"«{entrega.titulo}» quedó activada con fecha límite {tarea.fecha_limite or 'sin fecha'}.",
            "entrega_id": entrega.id}
