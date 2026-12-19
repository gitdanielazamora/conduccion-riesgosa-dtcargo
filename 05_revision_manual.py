"""Paso 5 (validación técnica, anexo C.5). Prepara la revisión manual del piloto.

Por tipo de evento (escenario principal) toma hasta cinco episodios detectados y
cinco ventanas sin detección cercanas al umbral, dibuja el perfil de velocidad y
llena la ficha de revisión manual con columnas para anotar el resultado.

Uso:
    python 05_revision_manual.py
Salidas:
    salidas/revision_manual/ficha_revision_manual.csv
    salidas/revision_manual/*.png
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import config  # noqa: E402
import deteccion as det  # noqa: E402
from fuente import FuenteDTCargo  # noqa: E402

N_CASOS = 5
MARGEN_S = 8


def valor_regla(df, tipo, ventana):
    if tipo == "velocidad":
        return df["v"].to_numpy() * 3.6
    a = det.aceleracion_media(df, ventana)
    return -a if tipo == "frenada" else a


def grafico(df, valor, centro, tipo, umbral, nombre):
    ventana = (df["t"] > centro - MARGEN_S) & (df["t"] < centro + MARGEN_S)
    sub = df[ventana]
    x = sub["t"] - centro
    fig, ax = plt.subplots(2, 1, figsize=(7, 4.5), sharex=True)
    ax[0].plot(x, sub["v"] * 3.6, lw=1.2)
    ax[0].set_ylabel("km/h")
    ax[1].plot(x, valor[ventana.to_numpy()], lw=1.2, color="#444")
    ax[1].axhline(umbral, color="#c33", ls="--", lw=1, label="umbral")
    ax[1].set_ylabel("km/h" if tipo == "velocidad" else "m/s²")
    ax[1].set_xlabel("segundos respecto al inicio del episodio")
    ax[1].legend(loc="upper right")
    fig.suptitle(nombre, fontsize=9)
    fig.tight_layout()
    fig.savefig(config.SALIDAS / "revision_manual" / f"{nombre}.png", dpi=110)
    plt.close(fig)


def main():
    (config.SALIDAS / "revision_manual").mkdir(parents=True, exist_ok=True)
    carpeta = config.INTERMEDIOS / "piloto"
    eps = pd.concat([pd.read_parquet(f) for f in carpeta.glob("episodios_*.parquet")], ignore_index=True)
    piloto = pd.read_csv(config.INTERMEDIOS / "piloto.csv")
    fuente = FuenteDTCargo()
    indice = fuente.indice_perfiles().set_index(["vehicle_id", "track_id"])["miembro"]
    rng = np.random.default_rng(config.SEMILLA)
    principales = [e for e in config.ESCENARIOS if e[0] == "principal"]
    filas = []
    cache = {}

    def cargar(veh, trk):
        if (veh, trk) not in cache:
            cache[(veh, trk)] = det.limpiar(fuente.perfil(indice.loc[(veh, trk)]))[0]
        return cache[(veh, trk)]

    for _, tipo, umbral, ventana, _, _ in principales:
        sel = eps[(eps["escenario"] == "principal") & (eps["tipo"] == tipo)]
        muestra = sel.sample(min(N_CASOS, len(sel)), random_state=config.SEMILLA) if len(sel) else sel
        for k, r in enumerate(muestra.itertuples(), 1):
            df = cargar(r.vehicle_id, r.track_id)
            val = valor_regla(df, tipo, ventana)
            en = (df["t"] >= r.inicio) & (df["t"] <= r.fin)
            nombre = f"{tipo}_detectado_{k}"
            grafico(df, val, r.inicio, tipo, umbral, nombre)
            filas.append({"caso": nombre, "tipo": tipo, "ventana_s": ventana, "detectado": True,
                          "vehicle_id": r.vehicle_id, "track_id": r.track_id,
                          "inicio_epoch": r.inicio, "fin_epoch": r.fin,
                          "duracion_s": round(r.duracion_s, 2), "incompleto": r.incompleto,
                          "valor_maximo": float(np.nanmax(val[en.to_numpy()])) if en.any() else np.nan,
                          "umbral": umbral, "resultado_revision": "", "discrepancia": ""})
        # ventanas sin detección cercanas al umbral
        for k, (veh, trk) in enumerate(piloto.sample(min(N_CASOS, len(piloto)),
                                                     random_state=int(rng.integers(1e9)))
                                       [["vehicle_id", "track_id"]].itertuples(index=False), 1):
            df = cargar(veh, trk)
            val = valor_regla(df, tipo, ventana)
            bajo = np.where(val < umbral, val, np.nan)
            if np.all(np.isnan(bajo)):
                continue
            i = int(np.nanargmax(bajo))
            nombre = f"{tipo}_sin_deteccion_{k}"
            grafico(df, val, df["t"].iloc[i], tipo, umbral, nombre)
            filas.append({"caso": nombre, "tipo": tipo, "ventana_s": ventana, "detectado": False,
                          "vehicle_id": veh, "track_id": trk, "inicio_epoch": df["t"].iloc[i],
                          "valor_maximo": float(bajo[i]), "umbral": umbral,
                          "resultado_revision": "", "discrepancia": ""})
    ficha = pd.DataFrame(filas)
    ficha.to_csv(config.SALIDAS / "revision_manual" / "ficha_revision_manual.csv", index=False)
    print(f"{len(ficha)} casos preparados en salidas/revision_manual/")


if __name__ == "__main__":
    main()
