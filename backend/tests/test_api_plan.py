"""Pruebas de la API del planificador: requisitos, bloqueo, horario, plan y Brightspace."""
from pathlib import Path

from tests.test_api import _entrega, _inscribir

ICS = (Path(__file__).parent / "fixtures" / "feed_ejemplo.ics").read_text(encoding="utf-8")
URL = "https://udla.brightspace.com/d2l/le/calendar/feed/user/feed.ics?token=SecretoDePrueba9876"


# ------------------------------------------------------------ dependencias
def test_requisito_y_ciclo_409(cliente, estudiante):
    insc = _inscribir(cliente, estudiante)
    a = _entrega(cliente, estudiante, insc, 1, "Análisis", 30)
    b = _entrega(cliente, estudiante, insc, 1, "Prototipo", 30)
    c = _entrega(cliente, estudiante, insc, 1, "Video", 30)
    assert cliente.post(f"/api/entregas/{b['id']}/requisitos", headers=estudiante,
                        json={"requiere_id": a["id"]}).status_code == 201
    assert cliente.post(f"/api/entregas/{c['id']}/requisitos", headers=estudiante,
                        json={"requiere_id": b["id"]}).status_code == 201
    # a requiere c → a → c → b → a: ciclo indirecto
    r = cliente.post(f"/api/entregas/{a['id']}/requisitos", headers=estudiante, json={"requiere_id": c["id"]})
    assert r.status_code == 409
    assert "ciclo" in r.json()["detail"]["errores"][0]
    # a sí misma
    assert cliente.post(f"/api/entregas/{a['id']}/requisitos", headers=estudiante,
                        json={"requiere_id": a["id"]}).status_code == 409
    lista = {e["id"]: e for e in cliente.get("/api/entregas", headers=estudiante).json()}
    assert lista[c["id"]]["requisitos"] == [b["id"]]
    assert lista[a["id"]]["critica"] and lista[c["id"]]["critica"]


def test_entrega_bloqueada_409_hasta_entregar_el_requisito(cliente, estudiante):
    insc = _inscribir(cliente, estudiante)
    a = _entrega(cliente, estudiante, insc, 1, "Análisis", 30)
    b = _entrega(cliente, estudiante, insc, 1, "Prototipo", 30)
    cliente.post(f"/api/entregas/{b['id']}/requisitos", headers=estudiante, json={"requiere_id": a["id"]})
    r = cliente.patch(f"/api/entregas/{b['id']}/estado", headers=estudiante, json={"estado": "en_progreso"})
    assert r.status_code == 409 and "bloqueada" in r.json()["detail"]["errores"][0]
    assert cliente.patch(f"/api/entregas/{b['id']}/nota", headers=estudiante, json={"nota": 9}).status_code == 409
    cliente.patch(f"/api/entregas/{a['id']}/estado", headers=estudiante, json={"estado": "entregada"})
    r = cliente.patch(f"/api/entregas/{b['id']}/estado", headers=estudiante, json={"estado": "en_progreso"})
    assert r.status_code == 200 and r.json()["bloqueada"] is False


def test_quitar_requisito(cliente, estudiante):
    insc = _inscribir(cliente, estudiante)
    a = _entrega(cliente, estudiante, insc, 1, "Análisis", 30)
    b = _entrega(cliente, estudiante, insc, 1, "Prototipo", 30)
    cliente.post(f"/api/entregas/{b['id']}/requisitos", headers=estudiante, json={"requiere_id": a["id"]})
    assert cliente.delete(f"/api/entregas/{b['id']}/requisitos/{a['id']}", headers=estudiante).status_code == 204
    assert cliente.delete(f"/api/entregas/{b['id']}/requisitos/{a['id']}", headers=estudiante).status_code == 404


# ------------------------------------------------------------ horario y disponibilidad
def test_horario_valida_horas_y_cruces(cliente, estudiante):
    insc = _inscribir(cliente, estudiante)
    base = {"dia_semana": 0, "inscripcion_id": insc["id"]}
    assert cliente.post("/api/horario", headers=estudiante,
                        json={**base, "hora_inicio": "21:00", "hora_fin": "19:00"}).status_code == 422
    assert cliente.post("/api/horario", headers=estudiante,
                        json={**base, "hora_inicio": "18:50", "hora_fin": "21:50"}).status_code == 201
    r = cliente.post("/api/horario", headers=estudiante, json={**base, "hora_inicio": "20:00", "hora_fin": "22:00"})
    assert r.status_code == 422 and "se cruza" in r.json()["detail"]["errores"][0]


def test_disponibilidad_menos_clases(cliente, estudiante):
    cliente.post("/api/horario", headers=estudiante, json={"dia_semana": 0, "hora_inicio": "18:50", "hora_fin": "21:50"})
    r = cliente.put("/api/disponibilidad", headers=estudiante,
                    json=[{"dia_semana": 0, "hora_inicio": "17:00", "hora_fin": "23:00"}])
    assert r.status_code == 200
    lunes = r.json()["libres"][0]
    assert lunes["huecos"] == [["17:00", "18:50"], ["21:50", "23:00"]]
    assert lunes["horas_libres"] == 3
    malo = cliente.put("/api/disponibilidad", headers=estudiante,
                       json=[{"dia_semana": 1, "hora_inicio": "8:00", "hora_fin": "10:00"}])
    assert malo.status_code == 422


# ------------------------------------------------------------ plan
def test_plan_con_entregas_provisionales_y_riesgo(cliente, estudiante):
    insc = _inscribir(cliente, estudiante)
    prog = cliente.get(f"/api/inscripciones/{insc['id']}/progresos", headers=estudiante).json()
    base = {"inscripcion_id": insc["id"], "progreso_id": prog[0]["id"], "tipo": "tarea"}
    cliente.post("/api/entregas", headers=estudiante, json={
        **base, "titulo": "Grande", "peso": 60, "horas_estimadas": 2, "fecha_estimada": "2026-12-01"})
    cliente.post("/api/entregas", headers=estudiante, json={
        **base, "titulo": "Chica", "peso": 10, "horas_estimadas": 2, "fecha_estimada": "2026-12-01"})
    # Solo 2 horas libres por día: el 30/11 y el 1/12 alcanzan para las dos.
    cliente.put("/api/disponibilidad", headers=estudiante,
                json=[{"dia_semana": d, "hora_inicio": "19:00", "hora_fin": "21:00"} for d in range(7)])
    plan = cliente.get("/api/planificador?hoy=2026-11-30&dias=7", headers=estudiante).json()
    assert [e["titulo"] for e in plan["entregas"]] == ["Grande", "Chica"]
    assert all(e["provisional"] for e in plan["entregas"]) and not any(e["en_riesgo"] for e in plan["entregas"])
    assert plan["dias"][0]["bloques"][0]["inicio"] == "19:00"

    # Si el lunes ya no hay tiempo, la que vale menos queda en riesgo.
    cliente.put("/api/disponibilidad", headers=estudiante,
                json=[{"dia_semana": 1, "hora_inicio": "19:00", "hora_fin": "21:00"}])
    plan = cliente.get("/api/planificador?hoy=2026-11-30&dias=7", headers=estudiante).json()
    chica = next(e for e in plan["entregas"] if e["titulo"] == "Chica")
    assert chica["en_riesgo"] and chica["horas_faltantes"] == 2 and chica["motivo"]
    meta = plan["metas"][0]
    assert meta["maxima_si_se_pierde_lo_en_riesgo"] == 9.75  # 10 − 10 × 2,5 % / 100

    # Matriz de riesgo: una fila por materia, con riesgo = probabilidad × impacto.
    fila = plan["matriz_riesgo"][0]
    assert len(plan["matriz_riesgo"]) == 1 and fila["entregas_en_riesgo"] == 1
    assert fila["probabilidad"] >= 2  # hay entregas en riesgo: al menos media
    assert fila["riesgo"] == fila["probabilidad"] * fila["impacto"]
    assert fila["minima_posible"] == 0  # todavía no hay notas


def test_plan_sin_disponibilidad_avisa(cliente, estudiante):
    plan = cliente.get("/api/planificador", headers=estudiante).json()
    assert any("disponibilidad" in a for a in plan["avisos"])


# ------------------------------------------------------------ Brightspace
def test_enlace_invalido_400_y_el_token_nunca_se_devuelve(cliente, estudiante):
    r = cliente.put("/api/configuracion/calendario", headers=estudiante, json={"calendario_url": "https://evil.com/x"})
    assert r.status_code == 400
    r = cliente.put("/api/configuracion/calendario", headers=estudiante, json={"calendario_url": URL})
    assert r.status_code == 200 and r.json()["configurado"]
    for respuesta in (r, cliente.get("/api/configuracion/calendario", headers=estudiante),
                      cliente.get("/api/sincronizar/pendientes", headers=estudiante)):
        assert "SecretoDePrueba" not in respuesta.text


def test_sincronizar_archivo_vincular_y_no_duplicar(cliente, estudiante):
    insc = _inscribir(cliente, estudiante)
    analisis = _entrega(cliente, estudiante, insc, 1, "Documento de Análisis", 20)
    _entrega(cliente, estudiante, insc, 2, "Prototipo navegable", 40)

    r = cliente.post("/api/sincronizar/archivo", headers=estudiante, json={"contenido": ICS})
    assert r.status_code == 200, r.text
    assert r.json()["cursos_nuevos"] == 2 and r.json()["nuevas"] == 0

    pend = cliente.get("/api/sincronizar/pendientes", headers=estudiante).json()
    assert {c["ou"] for c in pend["cursos_nuevos"]} == {"871193", "555001"}

    # Asociar el curso 871193 a Ingeniería Web vincula las dos entregas del sílabo.
    r = cliente.post("/api/sincronizar/cursos", headers=estudiante, json={"ou": "871193", "inscripcion_id": insc["id"]})
    assert r.json()["nuevas"] == 2 and r.json()["por_vincular"] == 1
    entregas = {e["id"]: e for e in cliente.get("/api/entregas", headers=estudiante).json()}
    assert entregas[analisis["id"]]["fecha_limite"] == "2026-10-19"
    assert entregas[analisis["id"]]["activada"] and entregas[analisis["id"]]["de_brightspace"]

    # Ignorar el otro curso
    cliente.post("/api/sincronizar/cursos", headers=estudiante, json={"ou": "555001", "inscripcion_id": None})

    # Segunda sincronización: nada nuevo, nada duplicado.
    r = cliente.post("/api/sincronizar/archivo", headers=estudiante, json={"contenido": ICS}).json()
    assert r["nuevas"] == 0 and r["cursos_nuevos"] == 0 and r["por_vincular"] == 1

    # La tarea que no tenía pareja se crea como entrega nueva.
    pend = cliente.get("/api/sincronizar/pendientes", headers=estudiante).json()
    quiz = pend["por_vincular"][0]
    assert quiz["titulo"] == "Cuestionario: Quiz de HTTP"
    p3 = next(p for p in quiz["progresos"] if p["numero"] == 3)
    r = cliente.post("/api/sincronizar/vincular", headers=estudiante, json={
        "uid": quiz["uid"], "crear": {"progreso_id": p3["id"], "tipo": "examen", "peso": 10, "horas_estimadas": 1}})
    assert r.status_code == 200, r.text
    assert cliente.get("/api/sincronizar/pendientes", headers=estudiante).json()["por_vincular"] == []
    assert len(cliente.get("/api/entregas", headers=estudiante).json()) == 3


def test_vincular_con_entrega_que_ya_tiene_otro_evento_409(cliente, estudiante):
    insc = _inscribir(cliente, estudiante)
    analisis = _entrega(cliente, estudiante, insc, 1, "Documento de Análisis", 20)
    cliente.post("/api/sincronizar/cursos", headers=estudiante, json={"ou": "871193", "inscripcion_id": insc["id"]})
    cliente.post("/api/sincronizar/archivo", headers=estudiante, json={"contenido": ICS})
    pend = cliente.get("/api/sincronizar/pendientes", headers=estudiante).json()
    otro = pend["por_vincular"][0]
    r = cliente.post("/api/sincronizar/vincular", headers=estudiante,
                     json={"uid": otro["uid"], "entrega_id": analisis["id"]})
    assert r.status_code == 409


def test_sincronizar_sin_enlace_400(cliente, estudiante):
    assert cliente.post("/api/sincronizar", headers=estudiante).status_code == 400


# ------------------------------------------------------------ demo
def test_admin_reinicia_la_demo_y_el_estudiante_no_puede(cliente, admin, estudiante):
    assert cliente.post("/api/admin/demo/reiniciar", headers=estudiante).status_code == 403
    _inscribir(cliente, estudiante)  # algo que el reinicio debe reemplazar
    r = cliente.post("/api/admin/demo/reiniciar", headers=admin)
    assert r.status_code == 200
    materias = cliente.get("/api/inscripciones", headers=estudiante).json()
    assert len(materias) == 3
    assert all(p["peso"] in (25, 35, 40) for p in
               cliente.get(f"/api/inscripciones/{materias[0]['id']}/progresos", headers=estudiante).json())
    plan = cliente.get("/api/planificador", headers=estudiante).json()
    assert len(plan["entregas"]) == 11 and plan["avisos"] == []
