# Resultados agregados

Tablas generadas por `01_inventario.py` (carpeta `inventario/`) y `04_tasas_y_prioridad.py --modo censo` (carpeta `censo/`).

- `tasas_por_grupo.csv`: eventos, km, horas, tasa por 1.000 km y variación entre camiones, por variable, grupo, escenario y tipo de evento.
- `prioridades.csv`: corte del percentil y grupos priorizados por escenario (P70, P75, P80).
- `sensibilidad.csv`: cambio de cada tasa frente a la regla principal.
- `comprobacion_totales.csv`: verificación de que la suma de los grupos coincide con el total.

Se omiten las filas de grupos con menos de 3 camiones.

Contiene información de DT-CARGO v1.0 (https://doi.org/10.5281/zenodo.7599687), disponible bajo la Open Database License (ODbL) 1.0. Esta base de datos derivada se distribuye bajo la misma licencia: https://opendatacommons.org/licenses/odbl/1-0/
