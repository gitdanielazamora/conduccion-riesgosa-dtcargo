@echo off
REM Censo de todos los recorridos elegibles (1 a 2 horas). Se puede interrumpir y reanudar.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python 03_procesar_perfiles.py --modo censo --reanudar || goto :error
python 04_tasas_y_prioridad.py --modo censo || goto :error
echo Censo terminado. Abra el tablero con: abrir_tablero.bat
pause
exit /b 0
:error
echo Se detuvo por un error.
pause
