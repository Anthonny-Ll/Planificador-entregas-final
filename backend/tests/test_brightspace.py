"""Pruebas de la lectura del calendario de Brightspace (sin internet).

Se usa tests/fixtures/feed_ejemplo.ics, con datos INVENTADOS. Nunca el feed real.
"""
from datetime import date
from pathlib import Path

from app.services import brightspace as bs

ICS = (Path(__file__).parent / "fixtures" / "feed_ejemplo.ics").read_text(encoding="utf-8")
INICIO = date(2026, 9, 1)


def test_extraer_ou_de_la_descripcion():
    assert bs.extraer_ou("https://udla.brightspace.com/d2l/le/calendar/871193/event/5/detailsview") == "871193"
    assert bs.extraer_ou("https://udla.brightspace.com/d2l/home?ou=871193") == "871193"
    assert bs.extraer_ou("sin enlace") is None


def test_clasificar_vencimiento_disponible_y_fin():
    assert bs.clasificar_titulo("Tarea: X - Vencimiento") == ("Tarea: X", bs.VENCIMIENTO)
    assert bs.clasificar_titulo("Tarea: X - Disponible") == ("Tarea: X", bs.DISPONIBLE)
    assert bs.clasificar_titulo("Tarea: X - La disponibilidad finaliza") == ("Tarea: X", bs.FIN_DISPONIBILIDAD)
    assert bs.clasificar_titulo("Clase de repaso")[1] == bs.OTRO


def test_utc_se_convierte_a_hora_de_quito():
    # 20261020T045959Z son las 23:59:59 del 19 de octubre en Quito.
    eventos = bs.leer_ics(ICS)
    analisis = next(e for e in eventos if e.uid == "6606-1000001@udla.brightspace.com")
    assert analisis.fecha == date(2026, 10, 19)


def test_detecta_el_peso_sugerido():
    assert bs.peso_sugerido("Valorada en el 20% del Progreso 1.") == 20
    assert bs.peso_sugerido("vale 12,5 % del P2") == 12.5
    assert bs.peso_sugerido("Sin peso") is None


def test_limpia_html():
    assert bs.limpiar_html("<p>Hola&nbsp;mundo</p>") == "Hola\xa0mundo"


def test_agrupa_vencimiento_y_disponible_y_filtra_el_semestre():
    tareas = bs.agrupar_tareas(bs.leer_ics(ICS), INICIO)
    titulos = [t.titulo for t in tareas]
    assert "Tarea: Ensayo de un semestre pasado" not in titulos  # de 2025: se filtra
    analisis = next(t for t in tareas if "Análisis" in t.titulo)
    assert analisis.uid == "6606-1000001@udla.brightspace.com"  # el UID del vencimiento
    assert analisis.fecha_limite == date(2026, 10, 19)
    assert analisis.fecha_disponible == date(2026, 10, 6)
    assert analisis.peso_sugerido == 20
    assert len(tareas) == 4


def test_emparejar_titulos_parecidos():
    candidatas = [(1, "Documento de análisis"), (2, "Prototipo"), (3, "Video final")]
    assert bs.mejor_pareja("Tarea: Documento de Análisis", candidatas) == 1
    assert bs.mejor_pareja("Tarea: Algo totalmente distinto", candidatas) is None


def test_clasificar_tareas():
    tareas = bs.agrupar_tareas(bs.leer_ics(ICS), INICIO)
    cursos = {"871193": 10}  # Ingeniería Web ya asociada; 555001 es un curso nuevo
    no_activadas = {"871193": [(1, "Documento de Análisis"), (2, "Prototipo navegable")]}
    r = bs.clasificar(tareas, cursos, {}, no_activadas)
    assert sorted(i for i, _ in r.vincular) == [1, 2]
    assert [t.titulo for t in r.sin_vincular] == ["Cuestionario: Quiz de HTTP"]
    assert list(r.cursos_nuevos) == ["555001"]


def test_un_uid_ya_guardado_no_se_duplica():
    tareas = bs.agrupar_tareas(bs.leer_ics(ICS), INICIO)
    por_uid = {"6606-1000001@udla.brightspace.com": 1}
    r = bs.clasificar(tareas, {"871193": 10}, por_uid, {"871193": [(2, "Prototipo navegable")]})
    assert [i for i, _ in r.actualizar] == [1]
    assert [i for i, _ in r.vincular] == [2]


def test_curso_ignorado_no_genera_pendientes():
    tareas = bs.agrupar_tareas(bs.leer_ics(ICS), INICIO)
    r = bs.clasificar(tareas, {"871193": None, "555001": None}, {}, {})
    assert not r.vincular and not r.sin_vincular and not r.cursos_nuevos


def test_enlace_valido_y_enmascarado():
    url = "https://udla.brightspace.com/d2l/le/calendar/feed/user/feed.ics?token=abcDEF123xyz"
    assert bs.enlace_valido(url)
    assert not bs.enlace_valido("https://evil.com/feed.ics?token=abc")
    assert not bs.enlace_valido("http://udla.brightspace.com/d2l/le/calendar/feed/user/feed.ics?token=abc")
    assert bs.enmascarar(url).endswith("token=••••3xyz")
    assert "abcDEF" not in bs.enmascarar(url)
