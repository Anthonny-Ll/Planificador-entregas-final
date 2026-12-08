"""Pruebas de services/importancia.py."""
from app.services.importancia import exigencia, factor_meta, peso_efectivo, valor_por_hora


def test_factor_meta_en_los_extremos():
    assert factor_meta("asegurada", 0, 10) == 0.5
    assert factor_meta("inalcanzable", 12, 10) == 1.5
    assert factor_meta("alcanzable", 10, 10) == 1.5   # necesita 10/10
    assert factor_meta("alcanzable", 0.5, 10) == 0.55


def test_sin_meta_es_neutro():
    assert factor_meta("sin_meta", None, 10) == 1.0


def test_exigencia_se_limita_entre_0_y_1():
    assert exigencia(15, 10) == 1
    assert exigencia(-3, 10) == 0
    assert exigencia(None, 10) == 0


def test_mismo_peso_con_metas_distintas():
    """Dos talleres que valen 6 % de la nota: pesa más el de la materia donde la meta está en juego."""
    relajada = peso_efectivo(6, 3, factor_meta("alcanzable", 5, 10))    # factor 1,0
    exigente = peso_efectivo(6, 3, factor_meta("alcanzable", 9.5, 10))  # factor 1,45
    assert exigente > relajada
    assert relajada == 18


def test_valor_por_hora():
    assert valor_por_hora([18, 6], [4, 2]) == 4
    assert valor_por_hora([5], [0]) == 0
