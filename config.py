"""Parámetros del proyecto (ACA 3).

Todas las reglas de detección, cortes y rutas están aquí para que el análisis
sea reproducible: si se cambia un valor, se cambia en un solo lugar y queda
registrado en la bitácora de cada ejecución.
"""
import os
from pathlib import Path

# ---------------------------------------------------------------- rutas
BASE = Path(__file__).resolve().parent
DATOS = BASE / "datos"
CRUDOS = DATOS / "crudos"            # archivo descargado de Zenodo (no se modifica)
INTERMEDIOS = DATOS / "intermedios"  # inventario, piloto, episodios y exposición por recorrido
SALIDAS = BASE / "salidas"           # tablas agregadas, figuras y tablas para el documento
BITACORA = SALIDAS / "bitacora"      # ficha de procedencia, diccionario y bitácora de depuración

# --------------------------------------------------------- fuente de datos
# DT-CARGO versión 1.0 (Balke & Adenaw, 2023a)
ZENODO_RECORD = "7599687"
DOI = "10.5281/zenodo.7599687"
ARCHIVO_ZENODO = "dt_cargo.zip"
URL_DESCARGA = f"https://zenodo.org/records/{ZENODO_RECORD}/files/{ARCHIVO_ZENODO}?download=1"
MD5_ESPERADO = "6d04f09dd018e802b85f04e1b324959b"   # publicado en la ficha de Zenodo
TAMANO_APROX_GB = 5.7
LICENCIA = "Open Database License (ODbL) 1.0"
AVISO_ODBL = (
    "Contiene información de DT-CARGO (Balke & Adenaw, 2023), "
    "disponible bajo la Open Database License (ODbL) 1.0."
)

# Fuente activa. Puede ser:
#   - el zip descargado de Zenodo:            CRUDOS / "dt_cargo.zip"
#   - una carpeta con fleet.csv, tracks.csv y speed.zip (p. ej. la muestra pública
#     del repositorio github.com/TUMFTM/dt-cargo, carpeta input/public)
#   (también se puede indicar con la variable de entorno DTCARGO_FUENTE)
FUENTE = Path(os.environ.get("DTCARGO_FUENTE", CRUDOS / ARCHIVO_ZENODO))

# ------------------------------------------------- selección y elegibilidad
SEMILLA = 55570
CAMIONES_PILOTO_POR_FLOTA = 2
RECORRIDOS_PILOTO_POR_CAMION = 10
DISTANCIA_MIN_M = 1000           # recorridos de más de 1 km
MAX_PERDIDA_SENAL = 0.10         # r_signal_loss en [0, 1] y <= 10 %

# ------------------------------------------------- calidad de las lecturas
VEL_MAX_MS = 75.0                # velocidad finita entre 0 y 75 m/s
HDOP_MAX_M = 50.0                # precisión horizontal registrada entre 0 y < 50 m
FACTOR_CORTE = 3                 # separación >= 3 periodos medianos cierra el tramo

# ------------------------------------------------- tiempo
# En DT-CARGO, "epoch" es la hora local de Europe/Berlin escrita como segundos Unix
# (se verificó contra start_time de tracks.csv). Por eso la hora local se obtiene
# leyendo epoch como hora de pared, sin conversión de zona.
FRANJAS_H = (0, 6, 12, 18)       # cuatro franjas de seis horas
NOMBRES_FRANJA = {0: "00:00-05:59", 1: "06:00-11:59", 2: "12:00-17:59", 3: "18:00-23:59"}
DIAS = {0: "lunes", 1: "martes", 2: "miércoles", 3: "jueves", 4: "viernes", 5: "sábado", 6: "domingo"}

# ------------------------------------------------- reglas de detección
# Cada escenario: tipo de evento, umbral, ventana (s) y si incluye la igualdad.
# frenada y aceleración: umbral en m/s² sobre la aceleración media [v(t) - v(t-w)] / w
# velocidad: umbral en km/h sobre la lectura
FRENADA_PRINCIPAL = 8 / 3.6      # caída de 8 km/h en 1 s = 2,2222 m/s² (se incluye la igualdad)

# Unión de episodios (ajuste tras el piloto): dos episodios del mismo tipo dentro del
# mismo recorrido se cuentan como uno si los separa menos de SEPARACION_UNION_S segundos.
# En el piloto, el ruido del GPS (±0,5 km/h) partía un mismo exceso de velocidad o una
# misma frenada en muchos episodios de 0,1 a 0,3 s.
SEPARACION_UNION_S = 3.0

ESCENARIOS = [
    # nombre,         tipo,          umbral,            ventana, inclusivo, unión (s)
    ("principal",     "frenada",     FRENADA_PRINCIPAL, 1.0,  True,  SEPARACION_UNION_S),
    ("principal",     "aceleracion", 2.82,              1.0,  False, SEPARACION_UNION_S),
    ("principal",     "velocidad",   80.0,              None, False, SEPARACION_UNION_S),
    ("alternativa",   "frenada",     1.8288,            1.0,  False, SEPARACION_UNION_S),
    ("alternativa",   "aceleracion", 2.538,             1.0,  False, SEPARACION_UNION_S),
    ("alternativa",   "velocidad",   72.0,              None, False, SEPARACION_UNION_S),
    ("mas10",         "aceleracion", 3.102,             1.0,  False, SEPARACION_UNION_S),
    ("mas10",         "velocidad",   88.0,              None, False, SEPARACION_UNION_S),
    ("ventana_0.5s",  "frenada",     FRENADA_PRINCIPAL, 0.5,  True,  SEPARACION_UNION_S),
    ("ventana_0.5s",  "aceleracion", 2.82,              0.5,  False, SEPARACION_UNION_S),
    ("ventana_2s",    "frenada",     FRENADA_PRINCIPAL, 2.0,  True,  SEPARACION_UNION_S),
    ("ventana_2s",    "aceleracion", 2.82,              2.0,  False, SEPARACION_UNION_S),
    ("sin_union",     "frenada",     FRENADA_PRINCIPAL, 1.0,  True,  0.0),
    ("sin_union",     "aceleracion", 2.82,              1.0,  False, 0.0),
    ("sin_union",     "velocidad",   80.0,              None, False, 0.0),
    ("union_1s",      "frenada",     FRENADA_PRINCIPAL, 1.0,  True,  1.0),
    ("union_1s",      "velocidad",   80.0,              None, False, 1.0),
    ("union_5s",      "frenada",     FRENADA_PRINCIPAL, 1.0,  True,  5.0),
    ("union_5s",      "velocidad",   80.0,              None, False, 5.0),
]
TOLERANCIA = 1e-9                # para comparar igualdades con números decimales

# ------------------------------------------------- priorización (objetivo 4)
PERCENTIL_PRINCIPAL = 75
PERCENTILES_CONTRASTE = (70, 80)
MIN_KM_GRUPO = 1000
MIN_CAMIONES_GRUPO = 3
VARIABLES_GRUPO = ("fleet_test_id", "axle_class", "dia_semana", "franja")
