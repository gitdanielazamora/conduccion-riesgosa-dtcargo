"""Paso 1 (objetivo 1). Inventario, elegibilidad y cobertura por flota y configuración de ejes.

Uso:
    python 01_inventario.py
Salidas:
    datos/intermedios/inventario_recorridos.parquet   todos los recorridos con su motivo de exclusión
    datos/intermedios/recorridos_elegibles.parquet    recorridos que pasan todos los filtros
    salidas/tablas/exclusiones_por_etapa.csv          conteo y km descartados en cada etapa
    salidas/tablas/cobertura_flota.csv, cobertura_clase_ejes.csv
    salidas/bitacora/diccionario_variables.csv
"""
import argparse

import numpy as np
import pandas as pd

import config
from fuente import FuenteDTCargo
from util import bitacora, guardar

DESCRIPCIONES = {
    "vehicle_id": ("-", "Código interno del camión"),
    "fleet_test_id": ("-", "Código de la flota"),
    "gross_vehicle_weight": ("kg", "Peso bruto vehicular sin remolque"),
    "total_mass_with_trailer": ("kg", "Peso bruto combinado con remolque"),
    "axle_class": ("-", "Clase según configuración de ejes (BASt)"),
    "track_id": ("-", "Código del recorrido"),
    "tour_id": ("-", "Código del viaje que agrupa recorridos"),
    "start_time": ("fecha-hora", "Inicio del registro con zona horaria"),
    "stop_time": ("fecha-hora", "Fin del registro con zona horaria"),
    "distance": ("m", "Distancia del recorrido"),
    "avg_speed": ("m/s", "Velocidad media"),
    "max_speed": ("m/s", "Velocidad máxima"),
    "n_signal_loss": ("-", "Número de pérdidas de señal"),
    "d_signal_loss": ("m", "Distancia recorrida durante pérdidas de señal"),
    "r_signal_loss": ("-", "Proporción de distancia con señal perdida"),
    "avg_hdop": ("m", "Precisión horizontal media"),
    "epoch": ("s", "Marca temporal (hora local de Europe/Berlin como segundos Unix)"),
    "speed": ("m/s", "Velocidad de la lectura (10 Hz)"),
    "hdop": ("m", "Precisión horizontal de la lectura"),
}


def diccionario(fleet, tracks):
    filas = []
    for tabla, df in (("fleet.csv", fleet), ("tracks.csv", tracks)):
        for c in df.columns:
            if c not in DESCRIPCIONES:
                continue
            s = df[c]
            num = pd.api.types.is_numeric_dtype(s)
            filas.append({
                "archivo": tabla, "variable": c, "unidad": DESCRIPCIONES[c][0],
                "tipo": str(s.dtype), "descripcion": DESCRIPCIONES[c][1],
                "faltantes": int(s.isna().sum()),
                "minimo": s.min() if num else None, "maximo": s.max() if num else None,
            })
    for c in ("epoch", "speed", "hdop"):
        filas.append({"archivo": "speed/{vehicle_id}/{track_id}.csv", "variable": c,
                      "unidad": DESCRIPCIONES[c][0], "tipo": "float",
                      "descripcion": DESCRIPCIONES[c][1]})
    guardar(pd.DataFrame(filas), "diccionario_variables.csv", config.BITACORA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ignorar-perfiles", action="store_true",
                    help="caracterizar solo con metadatos (antes de tener los perfiles)")
    args = ap.parse_args()
    fuente = FuenteDTCargo()
    fleet, tracks = fuente.fleet(), fuente.tracks()
    diccionario(fleet, tracks)
    perfiles = fuente.indice_perfiles()
    print(f"fleet.csv: {len(fleet)} camiones | tracks.csv: {len(tracks)} recorridos | "
          f"perfiles disponibles: {len(perfiles)}")

    inv = tracks.merge(fleet, on="vehicle_id", how="left")
    inv["motivo_exclusion"] = ""
    etapas = [
        ("clave_duplicada", inv["track_id"].duplicated(keep=False)),
        ("sin_vinculo_flota", inv["fleet_test_id"].isna()),
        ("distancia_1km_o_menos", ~(inv["distance"] > config.DISTANCIA_MIN_M)),
        ("perdida_senal_ausente_o_fuera_de_rango",
         inv["r_signal_loss"].isna() | ~inv["r_signal_loss"].between(0, 1)),
        ("perdida_senal_mayor_10", inv["r_signal_loss"] > config.MAX_PERDIDA_SENAL),
    ]
    if len(perfiles) and not args.ignorar_perfiles:
        clave = set(zip(perfiles["vehicle_id"], perfiles["track_id"]))
        etapas.append(("sin_perfil_accesible",
                       ~pd.Series([(a, b) in clave for a, b in zip(inv["vehicle_id"], inv["track_id"])],
                                  index=inv.index)))
    resumen = []
    for nombre, cond in etapas:
        nuevos = cond & (inv["motivo_exclusion"] == "")
        inv.loc[nuevos, "motivo_exclusion"] = nombre
        resumen.append({"etapa": nombre, "recorridos": int(nuevos.sum()),
                        "km": round(inv.loc[nuevos, "distance"].fillna(0).sum() / 1000, 2)})
    elegibles = inv[inv["motivo_exclusion"] == ""].copy()
    resumen.append({"etapa": "elegibles", "recorridos": len(elegibles),
                    "km": round(elegibles["distance"].sum() / 1000, 2)})
    if not len(perfiles) or args.ignorar_perfiles:
        print("AVISO: no hay perfiles de velocidad en la fuente; la elegibilidad no incluye "
              "la etapa 'sin_perfil_accesible'.")

    guardar(inv, "inventario_recorridos.parquet")
    guardar(elegibles, "recorridos_elegibles.parquet")
    tablas = config.SALIDAS / "tablas"
    guardar(pd.DataFrame(resumen), "exclusiones_por_etapa.csv", tablas)

    def cobertura(por):
        g = inv.groupby(por)
        e = elegibles.groupby(por)
        out = pd.DataFrame({
            "camiones": g["vehicle_id"].nunique(),
            "recorridos_total": g.size(),
            "km_total": g["distance"].sum() / 1000,
            "recorridos_elegibles": e.size(),
            "camiones_elegibles": e["vehicle_id"].nunique(),
            "km_elegibles": e["distance"].sum() / 1000,
            "perdida_senal_media": e["r_signal_loss"].mean(),
            "desde": pd.to_datetime(e["start_time"].min().str[:19]) if len(e) else np.nan,
            "hasta": pd.to_datetime(e["stop_time"].max().str[:19]) if len(e) else np.nan,
        }).reset_index()
        out["pct_km_elegible"] = 100 * out["km_elegibles"] / out["km_total"]
        num = out.select_dtypes("number").columns
        out[num] = out[num].round(3)
        return out

    guardar(cobertura("fleet_test_id"), "cobertura_flota.csv", tablas)
    guardar(cobertura("axle_class"), "cobertura_clase_ejes.csv", tablas)
    cruce = pd.crosstab(elegibles["fleet_test_id"], elegibles["axle_class"],
                        values=elegibles["vehicle_id"], aggfunc="nunique").fillna(0).astype(int)
    cruce.to_csv(tablas / "camiones_flota_por_clase.csv")

    bitacora("01_inventario", recorridos=len(inv), elegibles=len(elegibles),
             km_elegibles=float(elegibles["distance"].sum() / 1000), perfiles=len(perfiles))
    print(pd.DataFrame(resumen).to_string(index=False))
    print("\nCamiones elegibles por flota y clase de ejes:\n", cruce.to_string())


if __name__ == "__main__":
    main()
