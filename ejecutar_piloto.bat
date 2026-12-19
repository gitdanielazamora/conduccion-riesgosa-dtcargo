@echo off
REM Pasos 0 a 5 sobre el piloto (80 recorridos). Ejecutar despues de instalar_entorno.bat
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python 00_descargar_datos.py || goto :error
python 01_inventario.py || goto :error
python 02_seleccionar_piloto.py || goto :error
python 03_procesar_perfiles.py --modo piloto || goto :error
python 04_tasas_y_prioridad.py --modo piloto || goto :error
python 05_revision_manual.py || goto :error
echo Piloto terminado. Revise salidas\revision_manual y salidas\tablas\piloto
pause
exit /b 0
:error
echo Se detuvo por un error. Copie el mensaje y reviselo antes de seguir.
pause
