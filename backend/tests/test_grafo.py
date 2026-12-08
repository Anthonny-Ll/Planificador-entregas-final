"""Pruebas de services/grafo.py (dependencias entre entregas)."""
import pytest

from app.services.grafo import CicloError, crea_ciclo, dependientes, orden_topologico, ruta_critica

# 1 Análisis ← 2 Prototipo ← 3 Video     (3 requiere 2, 2 requiere 1)
CADENA = {2: {1}, 3: {2}}


def test_ciclo_directo():
    assert crea_ciclo({2: {1}}, 1, 2)  # 2 ya requiere 1: "1 requiere 2" cierra el círculo


def test_ciclo_indirecto():
    assert crea_ciclo(CADENA, 1, 3)  # 3 → 2 → 1: "1 requiere 3" forma un ciclo


def test_requerirse_a_si_misma_es_ciclo():
    assert crea_ciclo({}, 5, 5)


def test_sin_ciclo():
    assert not crea_ciclo(CADENA, 3, 1)  # ya depende de 1 indirectamente: no es ciclo
    assert not crea_ciclo(CADENA, 4, 1)


def test_orden_topologico_respeta_requisitos():
    orden = orden_topologico([3, 1, 2, 4], CADENA)
    assert orden.index(1) < orden.index(2) < orden.index(3)
    assert set(orden) == {1, 2, 3, 4}


def test_orden_topologico_detecta_ciclo():
    with pytest.raises(CicloError):
        orden_topologico([1, 2], {1: {2}, 2: {1}})


def test_requisitos_fuera_de_la_lista_se_ignoran():
    # Si 1 ya se entregó, no está en la lista y no frena a 2.
    assert orden_topologico([2, 3], CADENA) == [2, 3]


def test_ruta_critica_es_la_cadena_con_mas_horas():
    horas = {1: 4, 2: 6, 3: 2, 4: 10}  # 1→2→3 suma 12; la 4 sola suma 10
    ruta, total = ruta_critica(horas, CADENA)
    assert ruta == [1, 2, 3] and total == 12


def test_ruta_critica_con_ramas():
    # 3 requiere 1 y 2; 2 es la rama larga
    ruta, total = ruta_critica({1: 1, 2: 5, 3: 2}, {3: {1, 2}})
    assert ruta == [2, 3] and total == 7


def test_dependientes_transitivos():
    assert dependientes(1, CADENA) == {2, 3}
    assert dependientes(3, CADENA) == set()
