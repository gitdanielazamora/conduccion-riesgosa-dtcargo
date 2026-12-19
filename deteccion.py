"""Reglas de cálculo del proyecto: depuración, tramos, detección, episodios y exposición.

Cada función corresponde a un paso descrito en el anexo C del documento, para que
la revisión manual del piloto pueda contrastar el código con el texto.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import config

SEG_FRANJA = 6 * 3600   # duración de una franja en segundos


# ------------------------------------------------------------------ C.2 calidad
def limpiar(perfil: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Ordena, elimina duplicados idénticos, invalida marcas contradictorias y
    asigna un número de tramo continuo a cada lectura válida.

    Devuelve columnas t (s, hora local como epoch), v (m/s), hdop y tramo.
    """
    log = {"lecturas_originales": len(perfil)}
    df = perfil.rename(columns={"epoch": "t", "speed": "v"})[["t", "v", "hdop"]].apply(
        pd.to_numeric, errors="coerce")
    df = df.sort_values("t", kind="mergesort").drop_duplicates()
    log["duplicados_identicos"] = log["lecturas_originales"] - len(df)

    # misma marca temporal con valores distintos -> se invalida y se corta el tramo
    # (los duplicados idénticos ya se eliminaron, así que lo que queda repetido difiere)
    contradictorias = df.loc[df["t"].duplicated(keep=False), "t"].unique()
    log["marcas_contradictorias"] = int(len(contradictorias))
    df = df.drop_duplicates("t", keep="first").copy()
    df.loc[df["t"].isin(contradictorias), "v"] = np.nan

    valida = (np.isfinite(df["t"]) & np.isfinite(df["v"]) & np.isfinite(df["hdop"])
              & (df["v"] >= 0) & (df["v"] <= config.VEL_MAX_MS)
              & (df["hdop"] >= 0) & (df["hdop"] < config.HDOP_MAX_M))
    log["lecturas_invalidas"] = int((~valida).sum())

    # una lectura inválida cierra el tramo
    corte_invalida = (~valida).cumsum()
    df = df.assign(_bloque=corte_invalida)[valida].copy()
    if df.empty:
        log["tramos"] = 0
        return df.assign(tramo=pd.Series(dtype=int))[["t", "v", "hdop", "tramo"]], log

    # una separación de al menos tres periodos medianos también cierra el tramo
    dt = df["t"].diff()
    mediana = float(dt[dt > 0].median()) if (dt > 0).any() else 0.1
    log["periodo_mediano_s"] = mediana
    nuevo = (df["_bloque"].diff().fillna(1) != 0) | (dt >= config.FACTOR_CORTE * mediana)
    df["tramo"] = nuevo.cumsum().astype(int)
    log["tramos"] = int(df["tramo"].nunique())
    log["lecturas_validas"] = len(df)
    return df[["t", "v", "hdop", "tramo"]].reset_index(drop=True), log


# ------------------------------------------------------------------ C.2 ventana
def aceleracion_media(df: pd.DataFrame, ventana: float) -> np.ndarray:
    """[v(t) - v(t - w)] / w con interpolación lineal dentro del tramo.
    Devuelve NaN cuando t - w cae antes del inicio del tramo."""
    a = np.full(len(df), np.nan)
    for _, idx in df.groupby("tramo", sort=False).indices.items():
        t = df["t"].to_numpy()[idx]
        v = df["v"].to_numpy()[idx]
        tw = t - ventana
        ok = tw >= t[0] - config.TOLERANCIA
        if ok.any():
            v_ant = np.interp(tw[ok], t, v)
            a[idx[ok]] = (v[ok] - v_ant) / ventana
    return a


def detectar(df: pd.DataFrame, tipo: str, umbral: float, ventana: float | None,
             inclusivo: bool) -> np.ndarray:
    """Marca las lecturas que cumplen la regla del escenario."""
    if tipo == "velocidad":
        valor = df["v"].to_numpy() * 3.6
    else:
        a = aceleracion_media(df, ventana)
        valor = -a if tipo == "frenada" else a
    with np.errstate(invalid="ignore"):
        if inclusivo:
            return valor >= umbral - config.TOLERANCIA
        return valor > umbral + config.TOLERANCIA


# ------------------------------------------------------------------ C.3 episodios
def episodios(df: pd.DataFrame, marca: np.ndarray) -> pd.DataFrame:
    """Agrupa lecturas consecutivas que cumplen la regla dentro del mismo tramo.

    El episodio termina en la primera lectura que deja de cumplir la regla; si el
    tramo se cierra antes, se usa la última lectura válida y se marca incompleto.
    """
    t = df["t"].to_numpy()
    tramo = df["tramo"].to_numpy()
    m = np.asarray(marca, dtype=bool)
    n = len(m)
    if n == 0 or not m.any():
        return pd.DataFrame(columns=["tramo", "inicio", "fin", "duracion_s", "incompleto"])
    prev_m = np.r_[False, m[:-1]] & np.r_[False, tramo[1:] == tramo[:-1]]
    next_m = np.r_[m[1:], False] & np.r_[tramo[1:] == tramo[:-1], False]
    inicios = np.flatnonzero(m & ~prev_m)
    finales = np.flatnonzero(m & ~next_m)
    sig = finales + 1
    hay_sig = (sig < n) & (tramo[np.minimum(sig, n - 1)] == tramo[finales])
    fin = np.where(hay_sig, t[np.minimum(sig, n - 1)], t[finales])
    return pd.DataFrame({
        "tramo": tramo[inicios],
        "inicio": t[inicios],
        "fin": fin,
        "duracion_s": fin - t[inicios],
        "incompleto": ~hay_sig,
    })


def unir_episodios(ep: pd.DataFrame, separacion: float) -> pd.DataFrame:
    """Une episodios del mismo recorrido separados por menos de `separacion` segundos
    (desde el fin de uno hasta el inicio del siguiente), aunque entre ellos haya un
    corte breve de señal: un hueco de 0,3 s no convierte un mismo exceso en dos.
    Las pérdidas de señal largas no se unen porque superan la separación.
    El episodio unido va del primer inicio al último fin; queda incompleto si su
    última parte terminó por cierre del tramo."""
    if ep.empty or separacion <= 0:
        return ep.assign(partes=1) if not ep.empty else ep
    ep = ep.sort_values("inicio").reset_index(drop=True)
    nuevo = ep["inicio"] - ep["fin"].shift() >= separacion - config.TOLERANCIA
    nuevo.iloc[0] = True
    out = ep.groupby(nuevo.cumsum()).agg(
        tramo=("tramo", "first"), inicio=("inicio", "first"), fin=("fin", "max"),
        incompleto=("incompleto", "last"), partes=("inicio", "size")).reset_index(drop=True)
    out["duracion_s"] = out["fin"] - out["inicio"]
    return out[["tramo", "inicio", "fin", "duracion_s", "incompleto", "partes"]]


# ------------------------------------------------------------------ C.4 exposición
def _franja(segundos: np.ndarray) -> np.ndarray:
    return np.floor(segundos / SEG_FRANJA).astype(np.int64)


def exposicion(df: pd.DataFrame) -> pd.DataFrame:
    """Kilómetros y segundos válidos por bloque de seis horas.

    La distancia de cada intervalo es la velocidad media de sus extremos por el
    tiempo transcurrido. Si el intervalo cruza un límite de franja, se interpola
    la velocidad en el límite y se reparte."""
    t = df["t"].to_numpy()
    v = df["v"].to_numpy()
    mismo = df["tramo"].to_numpy()[1:] == df["tramo"].to_numpy()[:-1]
    t0, t1, v0, v1 = t[:-1][mismo], t[1:][mismo], v[:-1][mismo], v[1:][mismo]
    b0, b1 = _franja(t0), _franja(t1)
    filas_b, filas_km, filas_s = [], [], []

    igual = b0 == b1
    dt = t1[igual] - t0[igual]
    filas_b.append(b0[igual])
    filas_km.append((v0[igual] + v1[igual]) / 2 * dt / 1000)
    filas_s.append(dt)

    for i in np.flatnonzero(~igual):     # pocos casos: intervalos que cruzan un límite
        puntos = [t0[i]] + [k * SEG_FRANJA for k in range(b0[i] + 1, b1[i] + 1)] + [t1[i]]
        vels = np.interp(puntos, [t0[i], t1[i]], [v0[i], v1[i]])
        for a, b, va, vb in zip(puntos[:-1], puntos[1:], vels[:-1], vels[1:]):
            filas_b.append(np.array([_franja(np.array([a]))[0]]))
            filas_km.append(np.array([(va + vb) / 2 * (b - a) / 1000]))
            filas_s.append(np.array([b - a]))

    out = pd.DataFrame({"bloque": np.concatenate(filas_b) if filas_b else [],
                        "km": np.concatenate(filas_km) if filas_km else [],
                        "segundos": np.concatenate(filas_s) if filas_s else []})
    return out.groupby("bloque", as_index=False).sum()


def reparto_episodios(ep: pd.DataFrame) -> pd.DataFrame:
    """Cada episodio cuenta una vez en el bloque de su inicio; su duración se
    reparte entre los bloques que atraviesa."""
    if ep.empty:
        return pd.DataFrame(columns=["bloque", "eventos", "duracion_s", "incompletos"])
    filas = []
    for ini, fin, inc in ep[["inicio", "fin", "incompleto"]].itertuples(index=False):
        b_ini, b_fin = int(_franja(np.array([ini]))[0]), int(_franja(np.array([fin]))[0])
        filas.append((b_ini, 1, 0.0, int(inc)))
        cortes = [ini] + [k * SEG_FRANJA for k in range(b_ini + 1, b_fin + 1)] + [fin]
        for a, b in zip(cortes[:-1], cortes[1:]):
            filas.append((int(_franja(np.array([a]))[0]), 0, b - a, 0))
    return (pd.DataFrame(filas, columns=["bloque", "eventos", "duracion_s", "incompletos"])
            .groupby("bloque", as_index=False).sum())


def describir_bloque(tabla: pd.DataFrame) -> pd.DataFrame:
    """Añade fecha, día de la semana y franja a partir del número de bloque."""
    inicio = pd.to_datetime(tabla["bloque"] * SEG_FRANJA, unit="s")
    return tabla.assign(fecha=inicio.dt.date.astype(str),
                        dia_semana=inicio.dt.dayofweek.map(config.DIAS),
                        franja=(tabla["bloque"] % 4).map(config.NOMBRES_FRANJA))


# ------------------------------------------------------------------ recorrido completo
def procesar_recorrido(perfil: pd.DataFrame, escenarios=config.ESCENARIOS):
    """Devuelve (exposición por bloque, eventos por bloque y escenario,
    lista de episodios, registro de depuración)."""
    df, log = limpiar(perfil)
    if df.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), log
    expo = exposicion(df)
    log["km_validos"] = float(expo["km"].sum())
    ev_tablas, ep_tablas = [], []
    for nombre, tipo, umbral, ventana, inclusivo, union in escenarios:
        ep = unir_episodios(episodios(df, detectar(df, tipo, umbral, ventana, inclusivo)), union)
        if ep.empty:
            continue
        ep = ep.assign(escenario=nombre, tipo=tipo)
        ep_tablas.append(ep)
        ev_tablas.append(reparto_episodios(ep).assign(escenario=nombre, tipo=tipo))
    eventos = pd.concat(ev_tablas, ignore_index=True) if ev_tablas else pd.DataFrame()
    lista = pd.concat(ep_tablas, ignore_index=True) if ep_tablas else pd.DataFrame()
    return expo, eventos, lista, log
