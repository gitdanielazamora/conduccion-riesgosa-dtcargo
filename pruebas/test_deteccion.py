"""Pruebas de las reglas de cálculo con perfiles sintéticos (ejecutar: python -m pytest pruebas)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
import deteccion as d  # noqa: E402

T0 = 1_631_522_400.0  # 2021-09-13 08:40 hora local (bloque de las 06:00)


def perfil(vel_ms, paso=0.1, t0=T0, hdop=0.6):
    t = t0 + np.arange(len(vel_ms)) * paso
    return pd.DataFrame({"epoch": t, "speed": vel_ms, "hdop": hdop})


def test_caida_exacta_de_8_kmh_en_1s_cuenta_por_igualdad():
    v = np.r_[np.full(30, 20.0), 20.0 - (8 / 3.6) * np.arange(1, 11) / 10, np.full(30, 20.0 - 8 / 3.6)]
    df, _ = d.limpiar(perfil(v))
    m = d.detectar(df, "frenada", config.FRENADA_PRINCIPAL, 1.0, True)
    ep = d.episodios(df, m)
    assert len(ep) == 1                      # una sola frenada, aunque varias lecturas la cumplan
    m_estricto = d.detectar(df, "frenada", config.FRENADA_PRINCIPAL, 1.0, False)
    assert len(d.episodios(df, m_estricto)) == 0   # sin igualdad no se detecta


def test_velocidad_80_exacta_no_cuenta():
    df, _ = d.limpiar(perfil(np.full(50, 80 / 3.6)))
    assert not d.detectar(df, "velocidad", 80.0, None, False).any()
    df2, _ = d.limpiar(perfil(np.full(50, 81 / 3.6)))
    ep = d.episodios(df2, d.detectar(df2, "velocidad", 80.0, None, False))
    assert len(ep) == 1 and bool(ep["incompleto"].iloc[0])   # el perfil termina en exceso


def test_perdida_de_senal_corta_el_tramo_y_el_episodio():
    a = perfil(np.full(20, 25.0))
    b = perfil(np.full(20, 25.0), t0=T0 + 10)       # 8 s sin lecturas
    df, log = d.limpiar(pd.concat([a, b]))
    assert log["tramos"] == 2
    ep = d.episodios(df, d.detectar(df, "velocidad", 80.0, None, False))
    assert len(ep) == 2 and ep["incompleto"].all()


def test_lectura_invalida_corta_el_tramo():
    v = np.full(40, 10.0)
    v[20] = 90.0                                     # > 75 m/s
    _, log = d.limpiar(perfil(v))
    assert log["lecturas_invalidas"] == 1 and log["tramos"] == 2


def test_marcas_contradictorias_se_invalidan():
    p = perfil(np.full(10, 10.0))
    extra = p.iloc[[5]].assign(speed=12.0)
    _, log = d.limpiar(pd.concat([p, extra]))
    assert log["marcas_contradictorias"] == 1 and log["tramos"] == 2


def test_distancia_a_velocidad_constante():
    df, _ = d.limpiar(perfil(np.full(1001, 20.0)))   # 100 s a 20 m/s
    assert d.exposicion(df)["km"].sum() == pytest.approx(2.0, rel=1e-9)


def test_intervalo_que_cruza_franja_se_reparte():
    limite = (np.floor(T0 / d.SEG_FRANJA) + 1) * d.SEG_FRANJA   # 12:00 local
    t = np.array([limite - 0.05, limite + 0.05])
    df, _ = d.limpiar(pd.DataFrame({"epoch": t, "speed": [10.0, 10.0], "hdop": 0.5}))
    ex = d.exposicion(df)
    assert len(ex) == 2 and ex["km"].sum() == pytest.approx(0.001)


def test_episodio_que_cruza_franja_cuenta_una_vez_y_reparte_duracion():
    limite = (np.floor(T0 / d.SEG_FRANJA) + 1) * d.SEG_FRANJA
    ep = pd.DataFrame({"inicio": [limite - 2], "fin": [limite + 3], "incompleto": [False]})
    rep = d.reparto_episodios(ep)
    assert rep["eventos"].tolist() == [1, 0]
    assert rep["duracion_s"].tolist() == pytest.approx([2, 3])


def test_hora_local_se_lee_sin_conversion():
    # epoch 1631521503.77 corresponde a start_time 2021-09-13 08:25:03.77+02:00 en tracks.csv
    tabla = d.describir_bloque(pd.DataFrame({"bloque": [int(1631521503.77 // d.SEG_FRANJA)]}))
    assert tabla["franja"].iloc[0] == "06:00-11:59" and tabla["dia_semana"].iloc[0] == "lunes"


def test_union_de_episodios_por_ruido_alrededor_del_umbral():
    # velocidad que oscila 79,9 / 80,1 km/h durante 10 s: sin unión son muchos episodios
    v = np.where(np.arange(100) % 2 == 0, 80.1, 79.9) / 3.6
    df, _ = d.limpiar(perfil(v))
    ep = d.episodios(df, d.detectar(df, "velocidad", 80.0, None, False))
    assert len(ep) == 50
    unido = d.unir_episodios(ep, 3.0)
    assert len(unido) == 1 and unido["partes"].iloc[0] == 50


def test_union_cruza_cortes_breves_pero_no_perdidas_largas():
    a = perfil(np.full(20, 25.0))
    corto = perfil(np.full(20, 25.0), t0=T0 + 3)     # 1 s sin lecturas -> se une
    largo = perfil(np.full(20, 25.0), t0=T0 + 10)    # 8 s sin lecturas -> no se une
    for b, esperado in ((corto, 1), (largo, 2)):
        df, log = d.limpiar(pd.concat([a, b]))
        assert log["tramos"] == 2
        ep = d.episodios(df, d.detectar(df, "velocidad", 80.0, None, False))
        assert len(d.unir_episodios(ep, 3.0)) == esperado


def test_union_respeta_separaciones_largas():
    v = np.r_[np.full(20, 85.0), np.full(50, 70.0), np.full(20, 85.0)] / 3.6   # 5 s por debajo
    df, _ = d.limpiar(perfil(v))
    ep = d.episodios(df, d.detectar(df, "velocidad", 80.0, None, False))
    assert len(d.unir_episodios(ep, 3.0)) == 2 and len(d.unir_episodios(ep, 6.0)) == 1
