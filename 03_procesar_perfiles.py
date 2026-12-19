"""Paso 3 (objetivo 2). Detección de episodios y exposición, recorrido por recorrido.

Uso:
    python 03_procesar_perfiles.py --modo piloto    # 80 recorridos como máximo
    python 03_procesar_perfiles.py --modo censo     # todos los recorridos elegibles
    python 03_procesar_perfiles.py --modo censo --reanudar   # continúa un censo interrumpido

Lee un perfil a la vez (bajo uso de memoria) y guarda por lotes en
datos/intermedios/<modo>/ :
    exposicion_*.parquet   km y segundos válidos por recorrido y bloque de 6 h
    eventos_*.parquet      episodios por recorrido, bloque, escenario y tipo
    episodios_*.parquet    lista de episodios (para la revisión manual)
    log_*.parquet          registro de depuración por recorrido
"""
import argparse
import time
import tracemalloc

import pandas as pd

import config
import deteccion as det
from fuente import FuenteDTCargo
from util import bitacora

TAMANO_LOTE = 500


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["piloto", "censo"], required=True)
    ap.add_argument("--reanudar", action="store_true")
    args = ap.parse_args()

    if args.modo == "piloto":
        lista = pd.read_csv(config.INTERMEDIOS / "piloto.csv")
    else:
        lista = pd.read_parquet(config.INTERMEDIOS / "recorridos_elegibles.parquet")
    fuente = FuenteDTCargo()
    indice = fuente.indice_perfiles().set_index(["vehicle_id", "track_id"])["miembro"]
    salida = config.INTERMEDIOS / args.modo
    salida.mkdir(parents=True, exist_ok=True)

    hechos = set()
    if not args.reanudar:
        # una ejecución nueva reemplaza la anterior: no se mezclan resultados de dos versiones
        for f in salida.glob("*.parquet"):
            f.unlink()
    if args.reanudar:
        for f in salida.glob("log_*.parquet"):
            hechos |= set(pd.read_parquet(f)["track_id"])
    pendientes = lista[~lista["track_id"].isin(hechos)]
    print(f"{len(pendientes)} recorridos por procesar ({len(hechos)} ya procesados)")

    tracemalloc.start()
    inicio = time.time()
    lote = len(list(salida.glob("log_*.parquet")))
    buf = {"exposicion": [], "eventos": [], "episodios": [], "log": []}

    def volcar():
        nonlocal lote
        if not buf["log"]:
            return
        for nombre, partes in buf.items():
            if partes:
                pd.concat(partes, ignore_index=True).to_parquet(
                    salida / f"{nombre}_{lote:04d}.parquet", index=False)
            buf[nombre] = []
        lote += 1

    for i, (veh, trk) in enumerate(pendientes[["vehicle_id", "track_id"]].itertuples(index=False), 1):
        clave = {"vehicle_id": int(veh), "track_id": int(trk)}
        try:
            perfil = fuente.perfil(indice.loc[(veh, trk)])
            expo, ev, eps, log = det.procesar_recorrido(perfil)
            estado = "ok"
        except Exception as e:   # se registra y se sigue con el siguiente
            expo = ev = eps = pd.DataFrame()
            log, estado = {}, f"error: {e}"
        buf["log"].append(pd.DataFrame([{**clave, "estado": estado, **log}]))
        if not expo.empty:
            buf["exposicion"].append(expo.assign(**clave))
        if not ev.empty:
            buf["eventos"].append(ev.assign(**clave))
        if not eps.empty:
            buf["episodios"].append(eps.assign(**clave))
        if i % TAMANO_LOTE == 0:
            volcar()
            print(f"  {i}/{len(pendientes)} recorridos ({time.time()-inicio:,.0f} s)", flush=True)
    volcar()
    _, pico = tracemalloc.get_traced_memory()
    bitacora(f"03_procesar_{args.modo}", recorridos=len(pendientes),
             segundos=time.time() - inicio, memoria_pico_mb=pico / 1e6)
    print(f"Listo en {time.time()-inicio:,.0f} s. Resultados en {salida}")


if __name__ == "__main__":
    main()
