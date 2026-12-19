@echo off
REM Crea el entorno virtual del proyecto e instala las librerias (Windows).
REM Requiere Python 3.12 (o 3.13) instalado desde python.org con "Add python.exe to PATH".
cd /d "%~dp0"

set "PY="
py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
if not defined PY py -3.13 --version >nul 2>&1 && set "PY=py -3.13"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY goto :sinpython

%PY% -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3,12),(3,13)) else 1)"
if errorlevel 1 goto :version

echo Usando:
%PY% --version
if not exist .venv\Scripts\activate.bat (
    %PY% -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip || goto :error
pip install -r requirements.txt || goto :error
python -m pytest -q pruebas || goto :error
echo.
echo Entorno listo. Para usarlo en una consola nueva:  .venv\Scripts\activate
pause
exit /b 0

:sinpython
echo.
echo No se encontro Python instalado.
echo Instale Python 3.12.10 (64 bits) desde:
echo   https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe
echo En la primera pantalla marque "Add python.exe to PATH" y luego "Install Now".
echo Despues cierre esta ventana y vuelva a ejecutar instalar_entorno.bat
pause
exit /b 1

:version
echo.
echo La version de Python instalada no es 3.12 ni 3.13 (pandas 2.2.3 no la soporta).
echo Instale Python 3.12.10 (64 bits):
echo   https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe
pause
exit /b 1

:error
echo.
echo La instalacion se detuvo por un error. Copie el mensaje de arriba y envielo.
pause
exit /b 1
