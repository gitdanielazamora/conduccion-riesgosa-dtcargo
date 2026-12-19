"""Acceso a los archivos de DT-CARGO sin descomprimir todo el conjunto.

Funciona con:
  * el zip de Zenodo (dt_cargo.zip), que puede traer speed.zip adentro o la carpeta speed/;
  * una carpeta con fleet.csv, tracks.csv y speed.zip (muestra pública del repositorio).
"""
from __future__ import annotations

import io
import re
import shutil
import zipfile
from pathlib import Path

import pandas as pd

import config

_PATRON_PERFIL = re.compile(r"(?:^|/)speed/(\d+)/(\d+)\.csv$")


class FuenteDTCargo:
    def __init__(self, ruta: Path | str = config.FUENTE):
        self.ruta = Path(ruta)
        if not self.ruta.exists():
            raise FileNotFoundError(
                f"No se encontró la fuente {self.ruta}. Ejecute primero 00_descargar_datos.py "
                "o cambie FUENTE en config.py."
            )
        self._externo = None      # zip de Zenodo
        self._perfiles = None     # zip que contiene speed/{vehicle}/{track}.csv
        self._prefijo = ""
        self._indice = None
        self._abrir()

    # ------------------------------------------------------------ apertura
    def _abrir(self):
        if self.ruta.is_dir():
            self._leer_csv = lambda nombre: pd.read_csv(self.ruta / nombre)
            speed = self.ruta / "speed.zip"
            self._perfiles = zipfile.ZipFile(speed) if speed.exists() else None
            return
        self._externo = zipfile.ZipFile(self.ruta)
        nombres = self._externo.namelist()

        def buscar(nombre):
            for n in nombres:
                if n.split("/")[-1] == nombre:
                    return n
            raise FileNotFoundError(f"{nombre} no está dentro de {self.ruta.name}")

        self._leer_csv = lambda nombre: pd.read_csv(self._externo.open(buscar(nombre)))
        internos = [n for n in nombres if n.split("/")[-1] == "speed.zip"]
        if internos:
            # speed.zip anidado: se extrae una sola vez para leer perfiles con acceso directo
            destino = self.ruta.parent / "speed.zip"
            if not destino.exists():
                print(f"Extrayendo {internos[0]} a {destino} (una sola vez)...")
                with self._externo.open(internos[0]) as src, open(destino, "wb") as dst:
                    shutil.copyfileobj(src, dst, length=16 * 1024 * 1024)
            self._perfiles = zipfile.ZipFile(destino)
        else:
            self._perfiles = self._externo   # perfiles sueltos dentro del zip principal

    # ------------------------------------------------------------ tablas
    def fleet(self) -> pd.DataFrame:
        return self._leer_csv("fleet.csv")

    def tracks(self) -> pd.DataFrame:
        return self._leer_csv("tracks.csv")

    # ------------------------------------------------------------ perfiles
    def indice_perfiles(self) -> pd.DataFrame:
        """vehicle_id, track_id y nombre interno de cada perfil disponible."""
        if self._indice is None:
            filas = []
            if self._perfiles is not None:
                for n in self._perfiles.namelist():
                    m = _PATRON_PERFIL.search(n)
                    if m:
                        filas.append((int(m.group(1)), int(m.group(2)), n))
            self._indice = pd.DataFrame(filas, columns=["vehicle_id", "track_id", "miembro"])
        return self._indice

    def perfil(self, miembro: str) -> pd.DataFrame:
        with self._perfiles.open(miembro) as f:
            return pd.read_csv(io.BytesIO(f.read()))
