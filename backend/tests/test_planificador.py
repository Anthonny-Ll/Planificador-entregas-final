"""Pruebas de services/planificador.py (función pura, sin BD)."""
from datetime import date, timedelta

from app.services.notas import maxima_si_se_pierden
from app.services.planificador import (
    REQUISITO_EN_RIESGO, SIN_TIEMPO, VENCIDA, TareaPlan, bloques_necesarios, construir_huecos, planificar,
)

HOY = date(2026, 11, 30)  # lunes


def dia(n: int) -> date:
    return HOY + timedelta(days=n)


def huecos(dias: int = 7, horas_por_dia: int = 2) -> dict:
    """Todos los días libres de 19:00 a 19:00 + horas_por_dia."""
    return {dia(i): [(1140, 1140 + horas_por_dia * 60)] for i in range(dias)}


def test_bloques_de_30_minutos_redondean_hacia_arriba():
    assert bloques_necesarios(1) == 2
    assert bloques_necesarios(1.2) == 3
    assert bloques_necesarios(0.1) == 1


def test_construir_huecos_resta_las_clases():
    disponibilidad = {0: [(1080, 1380)]}      # lunes 18:00–23:00
    clases = {0: [(1130, 1310)]}              # lunes 18:50–21:50
    h = construir_huecos(HOY, disponibilidad, clases, dias=2)
    assert h[HOY] == [(1080, 1130), (1310, 1380)]
    assert h[dia(1)] == []                     # martes sin disponibilidad


def test_todo_cabe():
    tareas = [TareaPlan(1, dia(0), 2, 10), TareaPlan(2, dia(1), 2, 5)]
    plan = planificar(tareas, huecos(), HOY)
    assert not any(e["en_riesgo"] for e in plan["entregas"].values())
    assert plan["entregas"][1]["termina"] == dia(0)
    assert plan["entregas"][2]["termina"] == dia(1)
    assert plan["dias"][0]["bloques"] == [{"entrega_id": 1, "inicio": 1140, "fin": 1260}]


def test_tiempo_para_una_sola_de_dos_se_posterga_la_que_vale_menos_por_hora():
    tareas = [TareaPlan(1, dia(0), 2, 2), TareaPlan(2, dia(0), 2, 10)]
    plan = planificar(tareas, huecos(dias=3), HOY)
    assert plan["entregas"][2]["en_riesgo"] is False
    riesgo = plan["entregas"][1]
    assert riesgo["en_riesgo"] and riesgo["motivo"] == SIN_TIEMPO
    assert riesgo["horas_faltantes"] == 2
    assert riesgo["termina"] == dia(1)  # se planifica igual con el tiempo que sobra


def test_postergar_un_requisito_arrastra_a_sus_dependientes():
    tareas = [
        TareaPlan(1, dia(0), 1, 1),                    # requisito de poco valor
        TareaPlan(2, dia(0), 1, 1, requisitos={1}),    # depende de 1
        TareaPlan(3, dia(0), 2, 50),                   # la importante
    ]
    plan = planificar(tareas, huecos(dias=2), HOY)
    e = plan["entregas"]
    assert e[3]["en_riesgo"] is False
    assert e[1]["en_riesgo"] and e[1]["motivo"] == SIN_TIEMPO
    assert e[2]["en_riesgo"] and e[2]["motivo"] == REQUISITO_EN_RIESGO and e[2]["por"] == 1
    # Aun postergadas, el requisito va antes que lo que depende de él.
    assert e[1]["termina"] <= e[2]["inicio"]


def test_el_requisito_hereda_la_fecha_de_quien_lo_necesita():
    # El requisito vence el día 5 pero lo que depende de él vence el día 1.
    tareas = [TareaPlan(1, dia(5), 2, 1), TareaPlan(2, dia(1), 2, 1, requisitos={1})]
    plan = planificar(tareas, huecos(), HOY)
    assert plan["orden"] == [1, 2]
    assert plan["entregas"][1]["termina"] == dia(0)
    assert plan["entregas"][2]["termina"] == dia(1)
    assert not any(x["en_riesgo"] for x in plan["entregas"].values())


def test_entregas_provisionales_con_fecha_estimada():
    tareas = [TareaPlan(1, dia(3), 2, 5, provisional=True), TareaPlan(2, dia(2), 2, 5)]
    plan = planificar(tareas, huecos(), HOY)
    assert plan["entregas"][1]["provisional"] is True
    assert plan["entregas"][2]["provisional"] is False
    assert plan["orden"] == [2, 1]  # EDF: primero la que vence antes


def test_vencida_queda_en_riesgo():
    plan = planificar([TareaPlan(1, dia(-1), 1, 5)], huecos(), HOY)
    e = plan["entregas"][1]
    assert e["en_riesgo"] and e["motivo"] == VENCIDA and e["horas_faltantes"] == 1


def test_peso_cero_se_posterga_primero():
    tareas = [TareaPlan(1, dia(0), 2, 0), TareaPlan(2, dia(0), 2, 0.1)]
    plan = planificar(tareas, huecos(dias=1), HOY)
    assert plan["entregas"][1]["en_riesgo"] and not plan["entregas"][2]["en_riesgo"]


def test_sin_fecha_va_al_final_y_no_esta_en_riesgo():
    tareas = [TareaPlan(1, None, 2, 99), TareaPlan(2, dia(3), 2, 1)]
    plan = planificar(tareas, huecos(), HOY)
    assert plan["orden"] == [2, 1]
    assert not plan["entregas"][1]["en_riesgo"]


def test_impacto_en_la_meta():
    # Máxima posible 10; si se pierde una entrega que vale 18 % de la nota final → 8,2
    assert maxima_si_se_pierden(10, 10, 18) == 8.2
    assert maxima_si_se_pierden(1, 10, 50) == 0  # nunca negativa
