# Eventos de conducción riesgosa en flotas de carga (DT-CARGO)

Producto tecnológico del proyecto de grado *Frecuencia de eventos de conducción riesgosa en flotas alemanas de carga por carretera, 2021–2022: datos abiertos para el seguimiento preventivo* (Trabajo de Grado 3, CUN, 2026).

El código descarga y verifica los datos abiertos de DT-CARGO, depura los perfiles de velocidad a 10 Hz, detecta frenadas bruscas, aceleraciones bruscas y velocidad superior a 80 km/h, calcula tasas por 1.000 km por flota, clase de ejes, día y franja horaria, prioriza los grupos por encima del percentil 75 y presenta los agregados en un tablero de Streamlit.

## Fases (CRISP-DM)

| Fase | Qué se hace | Script |
|---|---|---|
| Comprensión de los datos | Descarga de DT-CARGO 1.0, verificación MD5 y ficha de procedencia | `00_descargar_datos.py` |
| Comprensión de los datos | Inventario, elegibilidad, exclusiones y cobertura por flota y clase de ejes | `01_inventario.py` |
| Preparación | Selección del piloto (2 camiones por flota, hasta 10 recorridos, semilla 55570) | `02_seleccionar_piloto.py` |
| Modelado | Depuración, tramos, episodios y km válidos por bloque de 6 h | `03_procesar_perfiles.py` |
| Evaluación | Revisión manual de episodios detectados y no detectados cerca del umbral | `05_revision_manual.py` |
| Evaluación | Tasas, variación entre camiones, P75 (contraste P70/P80) y sensibilidad | `04_tasas_y_prioridad.py` |
| Despliegue | Tablero local con agregados | `app_tablero.py` |

Módulos de apoyo: `config.py` (umbrales y parámetros), `fuente.py` (lectura del zip o carpeta), `deteccion.py` (reglas de detección y exposición), `util.py` (bitácora). Las pruebas están en `pruebas/`.

## Reglas de detección

- Frenada brusca: disminución ≥ 8 km/h en 1 s (2,22 m/s², incluida la igualdad).
- Aceleración brusca: > 2,82 m/s² en 1 s.
- Velocidad superior al umbral: > 80 km/h.
- Episodios del mismo tipo separados por menos de 3 s dentro del mismo recorrido se cuentan como uno. Este ajuste salió del piloto: el ruido del GPS (±0,5 km/h) partía un mismo evento en muchos episodios de 0,1 a 0,3 s.
- Lecturas válidas: velocidad entre 0 y 75 m/s y HDOP menor de 50 m. Un tramo se cierra con una lectura inválida o con una separación de 3 periodos medianos o más.
- Km válidos por regla del trapecio, repartidos entre franjas de 6 horas.
- Priorización: tasa estrictamente superior al P75 (interpolación lineal, tipo 7 de Hyndman y Fan), solo en grupos con al menos 1.000 km y 3 camiones.
- Sensibilidad: umbrales alternativos (1,8288 m/s², 2,538 m/s², 72 km/h), umbrales +10 %, ventanas de 0,5 y 2 s, y uniones de 0, 1 y 5 s.

`epoch` en DT-CARGO es la hora local de Europe/Berlin escrita como segundos Unix; se verificó contra `start_time` de `tracks.csv`.

## Instalación (Windows)

1. Instalar Python 3.12 (64 bits) y marcar *Add python.exe to PATH*. pandas 2.2.3 no es compatible con Python 3.14.
2. Dejar la carpeta en un disco con al menos 15 GB libres (el zip de datos pesa 5,7 GB).
3. Ejecutar `instalar_entorno.bat`. Crea `.venv`, instala `requirements.txt` y corre las pruebas.

## Ejecución

| Paso | Cómo |
|---|---|
| Prueba sin descargar | `python crear_datos_demo.py`, luego `set DTCARGO_FUENTE=datos\demo` y los scripts 01 a 05. Los datos demo son sintéticos. |
| Piloto | `ejecutar_piloto.bat` (incluye la descarga, que se reanuda si se corta) |
| Censo | `ejecutar_censo.bat` (se puede reanudar) |
| Tablero | `abrir_tablero.bat`, en http://localhost:8501. Si no se ha ejecutado el procesamiento, el tablero usa las tablas publicadas en `resultados/`. |

Los datos (`datos/`) y las salidas completas (`salidas/`) no se incluyen en el repositorio.

## Resultados del censo

La carpeta `resultados/` contiene las tablas agregadas del censo: 19.095 recorridos elegibles de 53 camiones en 4 flotas, 1.237.165 km válidos. Las filas de grupos con menos de 3 camiones se omiten, las clases de ejes 9 y 97 se presentan agrupadas y las fechas se publican sin hora. El % del tiempo sobre 80 km/h se mide sin unir episodios (escenario `sin_union`), porque la unión sumaría las pausas breves entre ellos.

| Flota | Km válidos | Frenadas / 1.000 km | Aceleraciones / 1.000 km | Excesos > 80 km/h / 1.000 km | % del tiempo > 80 km/h |
|---|---|---|---|---|---|
| 1 | 359.088 | 47,1 | 6,5 | 119,9 | 29,8 % |
| 2 | 134.391 | 39,1 | 5,9 | 117,7 | 31,0 % |
| 3 | 167.187 | 50,1 | 8,6 | 46,2 | 6,4 % |
| 4 | 576.500 | 9,7 | 1,9 | 150,1 | 54,1 % |

## Fuente de los datos y licencias

Datos: DT-CARGO v1.0, Technical University of Munich, Institute of Automotive Technology. Zenodo, https://doi.org/10.5281/zenodo.7599687. Licencia Open Database License (ODbL) 1.0.

- Las tablas de `resultados/` son una base de datos derivada de DT-CARGO y se distribuyen bajo la misma licencia ODbL 1.0.
- El código se distribuye bajo licencia MIT (archivo `LICENSE`).
