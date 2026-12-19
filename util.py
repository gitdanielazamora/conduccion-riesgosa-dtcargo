"""Utilidades comunes: bitácora de depuración y lectura/escritura de tablas."""
import csv
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

import config


def bitacora(etapa: str, **datos):
    """Agrega una fila a salidas/bitacora/bitacora_depuracion.csv."""
    config.BITACORA.mkdir(parents=True, exist_ok=True)
    ruta = config.BITACORA / "bitacora_depuracion.csv"
    fila = {"fecha": datetime.now().isoformat(timespec="seconds"), "etapa": etapa}
    fila.update({k: (round(v, 4) if isinstance(v, float) else v) for k, v in datos.items()})
    existentes = None
    if ruta.exists():
        with open(ruta, encoding="utf-8") as f:
            existentes = next(csv.reader(f), None)
    campos = list(dict.fromkeys((existentes or []) + list(fila)))
    if existentes and campos != existentes:
        antiguo = pd.read_csv(ruta)
        pd.concat([antiguo, pd.DataFrame([fila])], ignore_index=True).to_csv(ruta, index=False)
        return
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        if not existentes:
            w.writeheader()
        w.writerow(fila)


def guardar(df: pd.DataFrame, nombre: str, carpeta: Path = config.INTERMEDIOS) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / nombre
    if ruta.suffix == ".parquet":
        df.to_parquet(ruta, index=False)
    else:
        df.to_csv(ruta, index=False, encoding="utf-8")
    return ruta


class Cronometro:
    def __enter__(self):
        self.t = time.time()
        return self

    def __exit__(self, *a):
        self.segundos = time.time() - self.t
