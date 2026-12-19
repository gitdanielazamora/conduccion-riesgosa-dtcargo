"""Paso 2. Selección reproducible del piloto (anexo C.1).

Dos camiones por flota sin reemplazo y hasta diez recorridos elegibles por camión,
con el generador de NumPy y la semilla 55570. Se ordenan las claves antes de sortear
para que el resultado no dependa del orden de lectura.
"""
import numpy as np
import pandas as pd

import config
from util import bitacora, guardar


def main():
    eleg = pd.read_parquet(config.INTERMEDIOS / "recorridos_elegibles.parquet")
    rng = np.random.default_rng(config.SEMILLA)
    filas = []
    for flota in sorted(eleg["fleet_test_id"].unique()):
        camiones = np.sort(eleg.loc[eleg["fleet_test_id"] == flota, "vehicle_id"].unique())
        k = min(config.CAMIONES_PILOTO_POR_FLOTA, len(camiones))
        for camion in rng.choice(camiones, size=k, replace=False):
            recs = np.sort(eleg.loc[eleg["vehicle_id"] == camion, "track_id"].to_numpy())
            n = min(config.RECORRIDOS_PILOTO_POR_CAMION, len(recs))
            for r in rng.choice(recs, size=n, replace=False):
                filas.append({"fleet_test_id": int(flota), "vehicle_id": int(camion),
                              "track_id": int(r), "disponibles_camion": len(recs)})
    piloto = pd.DataFrame(filas)
    guardar(piloto, "piloto.csv")
    faltan = (piloto.groupby("vehicle_id").size() < config.RECORRIDOS_PILOTO_POR_CAMION).sum()
    bitacora("02_piloto", recorridos=len(piloto), camiones=piloto["vehicle_id"].nunique(),
             camiones_con_menos_de_10=int(faltan), semilla=config.SEMILLA)
    print(piloto.groupby(["fleet_test_id", "vehicle_id"]).size().rename("recorridos").to_string())
    print(f"Total piloto: {len(piloto)} recorridos")


if __name__ == "__main__":
    main()
