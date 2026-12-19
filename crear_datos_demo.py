"""Crea un conjunto SINTÉTICO con la misma estructura de DT-CARGO para probar
toda la cadena (pasos 1 a 5 y el tablero) antes de descargar los 5,7 GB.

Los valores son inventados: NO se usan en el documento ni en los resultados.

Uso:
    python crear_datos_demo.py
    set DTCARGO_FUENTE=datos\\demo          (Windows)   |   export DTCARGO_FUENTE=datos/demo
"""
import io
import zipfile

import numpy as np
import pandas as pd

import config

DESTINO = config.DATOS / "demo"


def perfil(rng, inicio_local, minutos, agresividad):
    n = int(minutos * 60 * 10)
    t = inicio_local + np.arange(n) * 0.1
    objetivo = np.clip(rng.normal(19, 4, n // 600 + 1).repeat(600)[:n], 0, 25)
    v = np.zeros(n)
    forzado, pasos = 0.0, 0
    for i in range(1, n):
        a = np.clip(0.4 * (objetivo[i] - v[i - 1]), -1.2, 1.0)
        if pasos == 0 and rng.random() < agresividad / 6000:   # frenada brusca de 1,5 a 3 s
            forzado, pasos = -rng.uniform(1.6, 3.5), int(rng.integers(15, 30))
        elif pasos == 0 and rng.random() < agresividad / 9000:  # aceleración brusca de 1,5 a 2,5 s
            forzado, pasos = rng.uniform(2.3, 3.3), int(rng.integers(15, 25))
        if pasos > 0:
            a, pasos = forzado, pasos - 1
        v[i] = max(v[i - 1] + a * 0.1, 0)
    hdop = np.round(rng.uniform(0.4, 1.2, n), 1)
    df = pd.DataFrame({"epoch": t, "speed": np.round(v, 2), "hdop": hdop})
    if rng.random() < 0.3:                               # pérdida de señal simulada
        k = rng.integers(n // 4, 3 * n // 4)
        df = df.drop(df.index[k:k + 80])
    return df


def main():
    rng = np.random.default_rng(1)
    DESTINO.mkdir(parents=True, exist_ok=True)
    fleet, tracks = [], []
    clases = {1: [98, 98, 41, 98], 2: [98, 98, 98, 9], 3: [12, 98, 12, 97], 4: [42, 42, 42, 42]}
    tid = 0
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        veh = 0
        for flota, cls in clases.items():
            agresividad = {1: 1.0, 2: 1.6, 3: 0.8, 4: 1.2}[flota]
            for c in cls:
                veh += 1
                fleet.append({"vehicle_id": veh, "fleet_test_id": flota, "gross_vehicle_weight": 18000,
                              "total_mass_with_trailer": 40000, "axle_class": c})
                for _ in range(12):
                    dia = rng.integers(0, 60)
                    hora = rng.uniform(0, 23)
                    ini = pd.Timestamp("2021-10-01").timestamp() + dia * 86400 + hora * 3600
                    p = perfil(rng, ini, rng.uniform(15, 45), agresividad)
                    dist = float(((p.speed + p.speed.shift()) / 2 * p.epoch.diff()).sum())
                    z.writestr(f"speed/{veh}/{tid}.csv", p.to_csv(index=False))
                    st = pd.to_datetime(p.epoch.min(), unit="s").strftime("%Y-%m-%d %H:%M:%S.%f")
                    sp = pd.to_datetime(p.epoch.max(), unit="s").strftime("%Y-%m-%d %H:%M:%S.%f")
                    tracks.append({"track_id": tid, "vehicle_id": veh, "tour_id": tid,
                                   "start_time": st + "+02:00", "stop_time": sp + "+02:00",
                                   "distance": round(dist), "r_signal_loss": 0.0 if len(p) % 10 else 0.02,
                                   "avg_hdop": 0.7})
                    tid += 1
    (DESTINO / "speed.zip").write_bytes(buf.getvalue())
    pd.DataFrame(fleet).to_csv(DESTINO / "fleet.csv", index=False)
    pd.DataFrame(tracks).to_csv(DESTINO / "tracks.csv", index=False)
    print(f"Datos sintéticos en {DESTINO}: {len(fleet)} camiones, {len(tracks)} recorridos")


if __name__ == "__main__":
    main()
