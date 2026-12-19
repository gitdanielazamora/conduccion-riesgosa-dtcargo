"""Paso 0. Descarga DT-CARGO 1.0 desde Zenodo y llena la ficha de procedencia.

Uso:
    python 00_descargar_datos.py            # descarga (reanuda si se interrumpe) y verifica MD5
    python 00_descargar_datos.py --solo-verificar

El archivo pesa unos 5,7 GB. La descarga se puede interrumpir y volver a lanzar:
continúa desde donde quedó.
"""
import argparse
import csv
import hashlib
import time
from datetime import datetime
from pathlib import Path

import requests

import config


def md5(ruta: Path, bloque=8 * 1024 * 1024) -> str:
    h = hashlib.md5()
    with open(ruta, "rb") as f:
        for parte in iter(lambda: f.read(bloque), b""):
            h.update(parte)
    return h.hexdigest()


def descargar(destino: Path, intentos=30):
    """Reintenta automáticamente si Zenodo deja de responder; cada intento
    continúa desde los bytes ya guardados en el archivo .parcial."""
    for n in range(1, intentos + 1):
        try:
            _descargar_una_vez(destino)
            return
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout,
                requests.exceptions.ChunkedEncodingError) as e:
            espera = min(10 * n, 120)
            print(f"  Conexión interrumpida ({type(e).__name__}). Intento {n}/{intentos}; "
                  f"se reanuda en {espera} s...", flush=True)
            time.sleep(espera)
    raise SystemExit("Zenodo no respondió tras varios intentos. Vuelva a ejecutar más tarde: "
                     "la descarga continúa donde quedó.")


def _descargar_una_vez(destino: Path):
    parcial = destino.with_suffix(destino.suffix + ".parcial")
    ya = parcial.stat().st_size if parcial.exists() else 0
    cab = {"Range": f"bytes={ya}-"} if ya else {}
    with requests.get(config.URL_DESCARGA, headers=cab, stream=True, timeout=(30, 180)) as r:
        if r.status_code == 416:          # ya estaba completo
            parcial.rename(destino)
            return
        r.raise_for_status()
        total = int(r.headers.get("Content-Length", 0)) + ya
        modo = "ab" if ya and r.status_code == 206 else "wb"
        hecho = ya if modo == "ab" else 0
        inicio, ultimo = time.time(), 0.0
        with open(parcial, modo) as f:
            for parte in r.iter_content(chunk_size=4 * 1024 * 1024):
                f.write(parte)
                hecho += len(parte)
                if time.time() - ultimo > 5:
                    vel = (hecho - ya) / max(time.time() - inicio, 1) / 1e6
                    print(f"  {hecho/1e9:5.2f} / {total/1e9:5.2f} GB  ({vel:4.1f} MB/s)", flush=True)
                    ultimo = time.time()
    parcial.rename(destino)


def registrar_procedencia(destino: Path, suma: str):
    config.BITACORA.mkdir(parents=True, exist_ok=True)
    ficha = config.BITACORA / "ficha_procedencia.csv"
    fila = {
        "fecha_registro": datetime.now().isoformat(timespec="seconds"),
        "conjunto": "DT-CARGO (Dataset of Trucks' Anonymized Recorded Driving and Operation)",
        "version": "1.0",
        "doi": config.DOI,
        "url": config.URL_DESCARGA,
        "licencia": config.LICENCIA,
        "archivo": destino.name,
        "tamano_bytes": destino.stat().st_size,
        "md5_calculado": suma,
        "md5_publicado": config.MD5_ESPERADO,
        "coincide": suma == config.MD5_ESPERADO,
    }
    nuevo = not ficha.exists()
    with open(ficha, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(fila))
        if nuevo:
            w.writeheader()
        w.writerow(fila)
    print(f"Ficha de procedencia actualizada: {ficha}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo-verificar", action="store_true")
    args = ap.parse_args()
    config.CRUDOS.mkdir(parents=True, exist_ok=True)
    destino = config.CRUDOS / config.ARCHIVO_ZENODO
    if not args.solo_verificar and not destino.exists():
        print(f"Descargando {config.ARCHIVO_ZENODO} (~{config.TAMANO_APROX_GB} GB) desde Zenodo...")
        descargar(destino)
    if not destino.exists():
        raise SystemExit("No hay archivo para verificar.")
    ficha = config.BITACORA / "ficha_procedencia.csv"
    if not args.solo_verificar and ficha.exists():
        previas = list(csv.DictReader(open(ficha, encoding="utf-8")))
        if any(p["coincide"] == "True" and int(p["tamano_bytes"]) == destino.stat().st_size for p in previas):
            print("El archivo ya estaba descargado y verificado (ver ficha de procedencia).")
            return
    print("Calculando MD5 (puede tardar unos minutos)...")
    suma = md5(destino)
    print(f"  MD5 calculado: {suma}\n  MD5 publicado: {config.MD5_ESPERADO}")
    registrar_procedencia(destino, suma)
    if suma != config.MD5_ESPERADO:
        raise SystemExit("La suma no coincide: borre el archivo y vuelva a descargarlo.")
    print("Descarga verificada.")


if __name__ == "__main__":
    main()
