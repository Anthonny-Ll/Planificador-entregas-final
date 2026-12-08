"""Pruebas de services/intervalos.py."""
import pytest

from app.services.intervalos import a_minutos, a_texto, partir, restar, se_pisan, total_minutos, unir


def test_horas_a_minutos_y_de_vuelta():
    assert a_minutos("19:30") == 1170
    assert a_texto(1170) == "19:30"
    with pytest.raises(ValueError):
        a_minutos("25:00")


def test_unir_junta_lo_que_se_pisa_y_lo_que_se_toca():
    assert unir([(900, 960), (600, 720), (700, 800)]) == [(600, 800), (900, 960)]
    assert unir([(600, 660), (660, 720)]) == [(600, 720)]


def test_restar_una_clase_en_medio():
    # Disponible 18:00–23:00, clase 18:50–21:50 → quedan 18:00–18:50 y 21:50–23:00
    libres = restar([(1080, 1380)], [(1130, 1310)])
    assert libres == [(1080, 1130), (1310, 1380)]
    assert total_minutos(libres) == 120


def test_restar_algo_que_lo_cubre_todo():
    assert restar([(1140, 1200)], [(1080, 1380)]) == []


def test_restar_sin_cruce_no_cambia_nada():
    assert restar([(600, 720)], [(800, 900)]) == [(600, 720)]


def test_partir_en_bloques_de_30_descarta_el_sobrante():
    assert partir([(1110, 1200)]) == [1110, 1140, 1170]
    assert partir([(1080, 1100)]) == []  # 20 minutos no alcanzan para un bloque


def test_se_pisan():
    assert se_pisan((600, 700), (650, 800))
    assert not se_pisan((600, 700), (700, 800))  # tocarse en el borde no cuenta
