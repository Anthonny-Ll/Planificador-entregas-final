"""Datos iniciales: el administrador, el catálogo académico, los períodos y el estudiante de prueba."""
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import ADMIN_EMAIL, ADMIN_PASSWORD, DEMO_DATOS
from app.core.security import encriptar_password

from app.models import (
    Asignatura, BloqueClase, CalendarioConfig, Carrera, CursoBrightspace, Dependencia, Disponibilidad, Entrega,
    EventoSinVincular, Inscripcion, Periodo, Progreso, Usuario,
)

# Todas las asignaturas usan los pesos del sílabo: P1 25 %, P2 35 %, P3 40 %.
CATALOGO = {
    ("ISW", "Ingeniería de Software"): [
        ("ISWZ2105", "Sistemas Distribuidos", 3, [25, 35, 40]),
        ("ISWZ3101", "Ingeniería Web", 3, [25, 35, 40]),
        ("ISWZ3102", "Metodología y Desarrollo del Software", 3, [25, 35, 40]),
        ("ISWZ3204", "Arquitectura de Software", 3, [25, 35, 40]),
        ("ISWZ3310", "Seguridad Informática", 2, [25, 35, 40]),
        ("EMPZ1001", "Emprendimiento UDLA", 2, [25, 35, 40]),
        ("ITIZ3304", "Gestión de TI", 3, [25, 35, 40]),
    ],
    ("ITI", "Tecnologías de la Información"): [
        ("ITIZ2201", "Análisis y Visualización de Datos", 3, [25, 35, 40]),
    ],
    ("IIA", "Ingeniería en Inteligencia Artificial"): [
        ("IIAZ2101", "Aprendizaje Automático", 4, [25, 35, 40]),
        ("IIAZ1102", "Probabilidad y Estadística", 3, [25, 35, 40]),
    ],
}

# Cambios de nombre de asignaturas que ya existían en una BD guardada (código → (nombre viejo, nombre nuevo)).
# Solo se aplican si la asignatura todavía tiene el nombre viejo: no pisan lo que el admin haya editado.
RENOMBRAR = {
    "ISWZ2105": ("Aplicaciones Distribuidas", "Sistemas Distribuidos"),
}

# Asignaturas que cambian de carrera (código → (carrera vieja, carrera nueva)).
# Solo se mueven si siguen en la carrera vieja.
MOVER = {
    "ITIZ3304": ("ITI", "ISW"),  # Gestión de TI se cursa en Ingeniería de Software
}


def cargar_datos(db: Session) -> None:
    # Administrador global (la contraseña viene de la variable de entorno ADMIN_PASSWORD).
    if not db.scalar(select(Usuario).where(Usuario.rol == "admin")):
        db.add(Usuario(
            nombre="Administrador", correo=ADMIN_EMAIL.lower(),
            password_hash=encriptar_password(ADMIN_PASSWORD), rol="admin",
        ))

    asegurar_catalogo(db)

    if not db.scalar(select(Periodo)):
        db.add_all([
            Periodo(nombre="2026-1", fecha_inicio=date(2026, 3, 2), fecha_fin=date(2026, 7, 31), activo=False),
            Periodo(nombre="2026-2", fecha_inicio=date(2026, 9, 1), fecha_fin=date(2027, 1, 29), activo=True),
        ])

    # Estudiante de prueba para la demo.
    if not db.scalar(select(Usuario).where(Usuario.rol == "estudiante")):
        db.add(Usuario(
            nombre="Estudiante Demo", correo="estudiante@udla.edu.ec",
            password_hash=encriptar_password("Estudiante123"), rol="estudiante",
        ))
    db.commit()

    if DEMO_DATOS:
        cargar_demo(db)


def asegurar_catalogo(db: Session) -> None:
    """Agrega las carreras y asignaturas del CATALOGO que falten (por código) y aplica RENOMBRAR.

    Con una BD persistente (Neon) el catálogo ya existe, así que no se vuelve a crear:
    solo se agrega lo nuevo. Nunca se borra ni se cambian los pesos de lo que ya está.
    """
    for (codigo, nombre), asignaturas in CATALOGO.items():
        carrera = db.scalar(select(Carrera).where(Carrera.codigo == codigo))
        if carrera is None:
            carrera = Carrera(codigo=codigo, nombre=nombre)
            db.add(carrera)
        for cod, nom, creditos, pesos in asignaturas:
            if db.scalar(select(Asignatura).where(Asignatura.codigo == cod)):
                continue
            carrera.asignaturas.append(Asignatura(
                codigo=cod, nombre=nom, creditos=creditos, escala=10,
                progresos=[Progreso(numero=n, peso=p) for n, p in enumerate(pesos, 1)],
            ))
    for cod, (viejo, nuevo) in RENOMBRAR.items():
        asignatura = db.scalar(select(Asignatura).where(Asignatura.codigo == cod))
        if asignatura is not None and asignatura.nombre == viejo:
            asignatura.nombre = nuevo
    for cod, (vieja, nueva) in MOVER.items():
        asignatura = db.scalar(select(Asignatura).where(Asignatura.codigo == cod))
        destino = db.scalar(select(Carrera).where(Carrera.codigo == nueva))
        if asignatura is not None and destino is not None and asignatura.carrera.codigo == vieja:
            asignatura.carrera_id = destino.id
    db.flush()


# ----------------------------------------------------------------------------
# Datos de demostración del estudiante de prueba: un sílabo real del semestre.
# Las fechas son RELATIVAS a hoy para que la demo siempre tenga entregas próximas
# (en Render la BD se vuelve a crear en cada reinicio).
#
# (título, tipo, progreso, peso en el progreso, horas, días desde hoy, nota, activada, requiere)
#   nota → ya calificada; activada → la fecha límite ya llegó de Brightspace;
#   requiere → título de la entrega que tiene que estar lista antes.
SILABO_DEMO = {
    ("ISWZ3101", "#1f6feb", 9): [
        ("Documento de Análisis", "proyecto", 1, 40, 6, -40, 9.2, True, None),
        ("Taller de CSS (Flexbox y Grid)", "tarea", 1, 30, 3, -33, 8.5, True, None),
        ("Maquetación desde Figma", "tarea", 1, 30, 5, -26, 9.5, True, None),
        ("Prototipo en React", "proyecto", 2, 50, 8, 5, None, True, "Documento de Análisis"),
        ("API con FastAPI", "proyecto", 2, 50, 10, 9, None, False, None),
        ("Despliegue en Render", "tarea", 3, 30, 4, 16, None, False, "Prototipo en React"),
        ("Video explicativo", "tarea", 3, 20, 3, 18, None, False, "Despliegue en Render"),
        ("Presentación final", "examen", 3, 50, 6, 21, None, False, None),
    ],
    ("ISWZ2105", "#8250df", 8.5): [
        ("Mapa conceptual", "tarea", 1, 50, 3, -35, 8, True, None),
        ("Laboratorio fallos en cascada", "tarea", 1, 50, 5, -20, 7.5, True, None),
        ("Avance del proyecto integrador", "proyecto", 2, 60, 6, 3, None, True, None),
        ("Quiz de sistemas distribuidos", "examen", 2, 40, 2, 7, None, False, None),
        ("Proyecto integrador final", "proyecto", 3, 100, 12, 20, None, False, "Avance del proyecto integrador"),
    ],
    ("ITIZ2201", "#1a7f37", 8): [
        ("Modelo estrella TECNO-VENTAS", "tarea", 1, 50, 4, -38, 9, True, None),
        ("ETL Titanic en Azure", "tarea", 1, 50, 4, -24, 8.5, True, None),
        ("Laboratorio Power BI", "tarea", 2, 40, 3, 2, None, True, None),
        ("Avance proyecto final BI", "proyecto", 2, 60, 8, 10, None, False, None),
        ("Proyecto final BI (SERCOP)", "proyecto", 3, 100, 10, 24, None, False, "Avance proyecto final BI"),
    ],
}


def hoy_quito() -> date:
    from app.services.brightspace import ZONA_QUITO
    return datetime.now(ZONA_QUITO).date()


def cargar_demo(db: Session) -> None:
    estudiante = db.scalar(select(Usuario).where(Usuario.correo == "estudiante@udla.edu.ec"))
    periodo = db.scalar(select(Periodo).where(Periodo.activo.is_(True)))
    if estudiante is None or periodo is None:
        return
    if db.scalar(select(Inscripcion).where(Inscripcion.usuario_id == estudiante.id)):
        return  # ya tiene datos: no se toca nada
    hoy = hoy_quito()
    materias = []
    for (codigo, color, meta), entregas in SILABO_DEMO.items():
        asignatura = db.scalar(select(Asignatura).where(Asignatura.codigo == codigo))
        if asignatura is None:
            continue
        insc = Inscripcion(usuario_id=estudiante.id, asignatura_id=asignatura.id, periodo_id=periodo.id,
                           color=color, nota_meta=meta)
        db.add(insc)
        db.flush()
        materias.append(insc)
        progresos = {p.numero: p for p in asignatura.progresos}
        creadas = {}
        for titulo, tipo, numero, peso, horas, dias, nota, activada, requiere in entregas:
            fecha = hoy + timedelta(days=dias)
            entrega = Entrega(
                inscripcion_id=insc.id, progreso_id=progresos[numero].id, titulo=titulo, tipo=tipo,
                peso=peso, horas_estimadas=horas, fecha_estimada=fecha,
                fecha_limite=fecha if activada else None, activada=activada,
                nota=nota, estado="entregada" if nota is not None else "pendiente",
                horas_reales=horas if nota is not None else None,
            )
            db.add(entrega)
            db.flush()
            creadas[titulo] = entrega
            if requiere:
                db.add(Dependencia(entrega_id=entrega.id, requiere_id=creadas[requiere].id))

    # Clases de lunes a viernes de 18:50 a 21:50 (una materia por noche).
    for dia in range(5):
        db.add(BloqueClase(usuario_id=estudiante.id, dia_semana=dia, hora_inicio="18:50", hora_fin="21:50",
                           inscripcion_id=materias[dia % len(materias)].id if materias else None))
    # Puede estudiar en la tarde entre semana y un rato el fin de semana.
    ventanas = [(d, "16:00", "23:00") for d in range(5)] + [(5, "09:00", "13:00"), (6, "15:00", "18:00")]
    for dia, inicio, fin in ventanas:
        db.add(Disponibilidad(usuario_id=estudiante.id, dia_semana=dia, hora_inicio=inicio, hora_fin=fin))
    db.commit()


def reiniciar_demo(db: Session) -> None:
    """Borra todo lo del estudiante de prueba y vuelve a cargar la demo con fechas desde hoy.

    Hace falta cuando la BD es persistente (PostgreSQL en Neon): los datos de la demo
    se crean una sola vez y, con el paso de los días, sus fechas quedarían vencidas.
    Solo toca al estudiante de prueba; las demás cuentas no se modifican.
    """
    estudiante = db.scalar(select(Usuario).where(Usuario.correo == "estudiante@udla.edu.ec"))
    if estudiante is None:
        return
    for insc in db.scalars(select(Inscripcion).where(Inscripcion.usuario_id == estudiante.id)).all():
        db.delete(insc)  # también borra sus entregas (y sus dependencias)
    for tabla in (BloqueClase, Disponibilidad, CursoBrightspace, EventoSinVincular, CalendarioConfig):
        db.execute(delete(tabla).where(tabla.usuario_id == estudiante.id))
    db.commit()
    cargar_demo(db)

