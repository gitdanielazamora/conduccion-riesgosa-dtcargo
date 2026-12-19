"""Paso 4 (objetivos 3 y 4). Tasas por 1.000 km, variación entre camiones,
priorización con P75 y estabilidad con P70/P80 y escenarios alternativos.

Uso:
    python 04_tasas_y_prioridad.py --modo piloto|censo
Salidas en salidas/tablas/<modo>/ :
    tasas_por_grupo.csv     eventos, km, camiones, tasa conjunta y dispersión por camión
    prioridades.csv         grupos priorizados con P70, P75 y P80
    sensibilidad.csv        cambio de cada tasa frente al escenario principal
    comprobacion_totales.csv  la suma por categorías reproduce los totales
"""
import argparse

import numpy as np
import pandas as pd

import config
import deteccion as det
from util import bitacora, guardar


def leer(carpeta, prefijo):
    partes = [pd.read_parquet(f) for f in sorted(carpeta.glob(f"{prefijo}_*.parquet"))]
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["piloto", "censo"], required=True)
    args = ap.parse_args()
    carpeta = config.INTERMEDIOS / args.modo
    salida = config.SALIDAS / "tablas" / args.modo

    inv = pd.read_parquet(config.INTERMEDIOS / "inventario_recorridos.parquet",
                          columns=["vehicle_id", "track_id", "fleet_test_id", "axle_class"])
    expo = det.describir_bloque(leer(carpeta, "exposicion")).merge(inv, on=["vehicle_id", "track_id"])
    ev = leer(carpeta, "eventos")
    if not ev.empty:
        ev = det.describir_bloque(ev).merge(inv, on=["vehicle_id", "track_id"])
    escenarios = sorted({(e, t) for e, t, *_ in config.ESCENARIOS})

    filas, comprob = [], []
    for var in config.VARIABLES_GRUPO:
        km_camion = expo.groupby([var, "vehicle_id"])["km"].sum()
        km_grupo = expo.groupby(var)["km"].sum()
        seg_grupo = expo.groupby(var)["segundos"].sum()
        for esc, tipo in escenarios:
            sel = ev[(ev["escenario"] == esc) & (ev["tipo"] == tipo)] if not ev.empty else ev
            e_grupo = sel.groupby(var)["eventos"].sum() if not sel.empty else pd.Series(dtype=float)
            d_grupo = sel.groupby(var)["duracion_s"].sum() if not sel.empty else pd.Series(dtype=float)
            e_camion = (sel.groupby([var, "vehicle_id"])["eventos"].sum()
                        if not sel.empty else pd.Series(dtype=float))
            tasa_camion = (e_camion.reindex(km_camion.index, fill_value=0) / km_camion * 1000)
            for g in km_grupo.index:
                km = km_grupo[g]
                tc = tasa_camion.xs(g, level=0)
                kmc = km_camion.xs(g, level=0)
                eventos = float(e_grupo.get(g, 0))
                filas.append({
                    "variable": var, "grupo": g, "escenario": esc, "tipo": tipo,
                    "eventos": eventos, "km": km, "horas": seg_grupo[g] / 3600,
                    "duracion_eventos_s": float(d_grupo.get(g, 0)),
                    "pct_tiempo_en_evento": 100 * float(d_grupo.get(g, 0)) / seg_grupo[g] if seg_grupo[g] > 0 else np.nan,
                    "camiones": int((kmc > 0).sum()),
                    "tasa_1000km": eventos / km * 1000 if km > 0 else np.nan,
                    "mediana_tasa_camion": tc.median(),
                    "q1_tasa_camion": tc.quantile(0.25),
                    "q3_tasa_camion": tc.quantile(0.75),
                    "pct_km_camion_principal": 100 * kmc.max() / km if km > 0 else np.nan,
                })
            comprob.append({"variable": var, "escenario": esc, "tipo": tipo,
                            "eventos_categorias": float(e_grupo.sum()),
                            "eventos_total": float(sel["eventos"].sum()) if not sel.empty else 0.0,
                            "km_categorias": float(km_grupo.sum()), "km_total": float(expo["km"].sum())})
    tasas = pd.DataFrame(filas)
    tasas["elegible_prioridad"] = ((tasas["km"] >= config.MIN_KM_GRUPO)
                                   & (tasas["camiones"] >= config.MIN_CAMIONES_GRUPO))

    # ---------------- priorización: interpolación lineal (tipo 7 de Hyndman y Fan, igual a pandas)
    prio = []
    for (var, esc, tipo), sub in tasas.groupby(["variable", "escenario", "tipo"]):
        eleg = sub[sub["elegible_prioridad"] & sub["tasa_1000km"].notna()]
        for p in (config.PERCENTIL_PRINCIPAL, *config.PERCENTILES_CONTRASTE):
            if len(eleg) < 2:
                prio.append({"variable": var, "escenario": esc, "tipo": tipo, "percentil": p,
                             "corte": np.nan, "grupos_elegibles": len(eleg),
                             "priorizados": "", "nota": "menos de dos grupos elegibles: solo descripción"})
                continue
            corte = float(np.percentile(eleg["tasa_1000km"], p, method="linear"))
            arriba = eleg.loc[eleg["tasa_1000km"] > corte, "grupo"].astype(str).tolist()
            prio.append({"variable": var, "escenario": esc, "tipo": tipo, "percentil": p,
                         "corte": corte, "grupos_elegibles": len(eleg),
                         "priorizados": "; ".join(arriba), "nota": ""})
    prio = pd.DataFrame(prio)
    base = prio[prio["percentil"] == config.PERCENTIL_PRINCIPAL].set_index(["variable", "escenario", "tipo"])["priorizados"]
    def cambios(r):
        b = set(filter(None, str(base.get((r.variable, r.escenario, r.tipo), "")).split("; ")))
        a = set(filter(None, str(r.priorizados).split("; ")))
        return pd.Series({"entran_vs_P75": "; ".join(sorted(a - b)), "salen_vs_P75": "; ".join(sorted(b - a))})
    prio = pd.concat([prio, prio.apply(cambios, axis=1)], axis=1)

    # ---------------- sensibilidad frente al escenario principal
    princ = tasas[tasas["escenario"] == "principal"].set_index(["variable", "grupo", "tipo"])["tasa_1000km"]
    sens = tasas[tasas["escenario"] != "principal"].copy()
    sens["tasa_principal"] = [princ.get((v, g, t), np.nan) for v, g, t in
                              sens[["variable", "grupo", "tipo"]].itertuples(index=False)]
    sens["cambio_absoluto"] = sens["tasa_1000km"] - sens["tasa_principal"]
    sens["cambio_relativo_pct"] = np.where(sens["tasa_principal"] > 0,
                                           100 * sens["cambio_absoluto"] / sens["tasa_principal"], np.nan)

    guardar(tasas.round(4), "tasas_por_grupo.csv", salida)
    guardar(prio, "prioridades.csv", salida)
    guardar(sens.round(4), "sensibilidad.csv", salida)
    guardar(pd.DataFrame(comprob), "comprobacion_totales.csv", salida)
    ok = all(abs(c["km_categorias"] - c["km_total"]) < 1e-6 * max(c["km_total"], 1) and
             abs(c["eventos_categorias"] - c["eventos_total"]) < 1e-9 for c in comprob)
    bitacora(f"04_tasas_{args.modo}", km_validos=float(expo["km"].sum()),
             camiones=int(expo["vehicle_id"].nunique()), totales_cuadran=ok)
    print(f"Tablas en {salida}. Totales por categoría cuadran: {ok}")
    print(tasas[(tasas.escenario == "principal") & (tasas.variable == "fleet_test_id")]
          [["grupo", "tipo", "eventos", "km", "camiones", "tasa_1000km"]].to_string(index=False))


if __name__ == "__main__":
    main()
