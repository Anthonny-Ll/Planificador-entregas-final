"""Pruebas de services/notas.py (funciones puras, sin BD)."""
import pytest

from app.services.notas import (
    ALCANZABLE, ASEGURADA, INALCANZABLE, SIN_META, EntregaCalc, peso_final, resumen_materia,
)

PESOS = {1: 30, 2: 30, 3: 40}


def e(progreso, peso, nota=None):
    """Atajo para crear una entrega del progreso dado."""
    return EntregaCalc(peso=peso, peso_progreso=PESOS[progreso], progreso=progreso, nota=nota)


def silabo_completo(notas_p1=(None, None), notas_p2=(None, None), nota_p3=None):
    """P1 y P2: dos entregas de 50 % cada una. P3: un examen de 100 %."""
    return [
        e(1, 50, notas_p1[0]), e(1, 50, notas_p1[1]),
        e(2, 50, notas_p2[0]), e(2, 50, notas_p2[1]),
        e(3, 100, nota_p3),
    ]


def test_peso_final_del_ejemplo_del_diseno():
    # 20 % del P2, que vale 30 % → 6 % de la nota final
    assert peso_final(20, 30) == 6


def test_sin_calificaciones_todo_por_calificar():
    r = resumen_materia(silabo_completo(), PESOS, meta=9)
    assert r["acumulada"] == 0
    assert r["promedio_actual"] is None
    assert r["peso_por_calificar"] == 100
    assert r["maxima_posible"] == 10
    assert r["nota_necesaria"] == 9  # sin nada calificado, la necesaria es la meta
    assert r["estado"] == ALCANZABLE


def test_acumulada_con_entregas_parciales():
    # P1 completo con 8 y 10 → el P1 (30 %) vale 9 → aporta 2,7
    r = resumen_materia(silabo_completo(notas_p1=(8, 10)), PESOS, meta=9)
    assert r["acumulada"] == 2.7
    assert r["promedio_actual"] == 9
    assert r["peso_calificado"] == 30
    assert r["maxima_posible"] == 9.7  # 2,7 + 10 × 70 %
    assert r["progresos"][0]["promedio"] == 9
    assert r["progresos"][1]["promedio"] is None


def test_nota_necesaria_alcanzable():
    # P1 con 8 (aporta 2,4). Para llegar a 9 faltan 6,6 en el 70 % restante → 9,43
    r = resumen_materia(silabo_completo(notas_p1=(8, 8)), PESOS, meta=9)
    assert r["nota_necesaria"] == 9.43
    assert r["estado"] == ALCANZABLE


def test_meta_inalcanzable():
    # P1 y P2 con 5 (aporta 3). Aun con 10 en el P3 (4 puntos) la máxima es 7.
    r = resumen_materia(silabo_completo((5, 5), (5, 5)), PESOS, meta=9)
    assert r["maxima_posible"] == 7
    assert r["nota_necesaria"] == 15  # más que la escala
    assert r["estado"] == INALCANZABLE


def test_meta_asegurada_aunque_falte_calificar():
    # P1 y P2 con 10 → 6 puntos. Con meta 6 ya está, aunque saque 0 en el P3.
    r = resumen_materia(silabo_completo((10, 10), (10, 10)), PESOS, meta=6)
    assert r["estado"] == ASEGURADA
    assert r["nota_necesaria"] == 0


def test_todo_calificado_no_divide_entre_cero():
    # Ya no queda nada por calificar: no hay nota necesaria que calcular.
    cumple = resumen_materia(silabo_completo((9, 9), (9, 9), 9), PESOS, meta=9)
    assert cumple["peso_por_calificar"] == 0
    assert cumple["estado"] == ASEGURADA
    no_cumple = resumen_materia(silabo_completo((8, 8), (8, 8), 8), PESOS, meta=9)
    assert no_cumple["nota_necesaria"] is None
    assert no_cumple["estado"] == INALCANZABLE


def test_sin_meta():
    r = resumen_materia(silabo_completo(notas_p1=(8, 8)), PESOS)
    assert r["estado"] == SIN_META
    assert r["nota_necesaria"] is None
    assert r["acumulada"] == 2.4


def test_lo_que_no_se_cargo_del_silabo_tambien_falta_por_calificar():
    # Solo está cargado el P1 (30 %): el 70 % sin cargar todavía se puede ganar.
    entregas = [e(1, 50, 10), e(1, 50, 10)]
    r = resumen_materia(entregas, PESOS, meta=9)
    assert r["peso_sin_cargar"] == 70
    assert r["peso_por_calificar"] == 70
    assert r["nota_necesaria"] == pytest.approx(8.57, abs=0.01)  # (9 − 3) / 0,7


def test_escala_distinta_de_10():
    # Materia sobre 100: P1 completo con 80 → aporta 24
    entregas = [EntregaCalc(peso=100, peso_progreso=30, progreso=1, nota=80)]
    r = resumen_materia(entregas, PESOS, escala=100, meta=90)
    assert r["acumulada"] == 24
    assert r["nota_necesaria"] == pytest.approx(94.29, abs=0.01)
    assert r["estado"] == ALCANZABLE
