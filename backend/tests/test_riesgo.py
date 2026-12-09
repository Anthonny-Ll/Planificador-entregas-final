"""Matriz de riesgo: probabilidad × impacto por materia."""
from app.services import riesgo
from app.services.notas import ALCANZABLE, ASEGURADA, INALCANZABLE, SIN_META


def test_probabilidad_alta_si_la_meta_es_inalcanzable_o_esta_en_peligro():
    assert riesgo.probabilidad(INALCANZABLE, None, 10, False, 0) == 3
    assert riesgo.probabilidad(ALCANZABLE, 5, 10, True, 1) == 3
    assert riesgo.probabilidad(ALCANZABLE, 9.13, 10, False, 0) == 3   # 91 % de la escala


def test_probabilidad_media_por_exigencia_o_entregas_en_riesgo():
    assert riesgo.probabilidad(ALCANZABLE, 7, 10, False, 0) == 2      # 70 % de la escala
    assert riesgo.probabilidad(ALCANZABLE, 4, 10, False, 2) == 2      # cómoda, pero hay entregas en riesgo


def test_probabilidad_baja_si_esta_asegurada_o_sin_meta():
    assert riesgo.probabilidad(ASEGURADA, 0, 10, False, 0) == 1
    assert riesgo.probabilidad(SIN_META, None, 10, False, 0) == 1


def test_impacto_por_puntos_en_juego():
    assert riesgo.puntos_en_juego(3, 75) == 2.25
    assert riesgo.impacto(3, 75) == 3    # 2,25 puntos
    assert riesgo.impacto(2, 75) == 2    # 1,5 puntos
    assert riesgo.impacto(3, 20) == 1    # 0,6 puntos


def test_nivel_y_orden_de_mayor_a_menor():
    assert [riesgo.nivel(r) for r in (9, 6, 4, 3, 2, 1)] == ["Alto", "Alto", "Medio", "Medio", "Bajo", "Bajo"]
    filas = [
        {"materia": "B", "riesgo": 2, "probabilidad": 1, "nota_necesaria": 5},
        {"materia": "A", "riesgo": 9, "probabilidad": 3, "nota_necesaria": 9.5},
        {"materia": "C", "riesgo": 6, "probabilidad": 2, "nota_necesaria": 7},
        {"materia": "D", "riesgo": 6, "probabilidad": 3, "nota_necesaria": 9},
    ]
    assert [f["materia"] for f in riesgo.ordenar(filas)] == ["A", "D", "C", "B"]
