@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
python -c "import sys,struct;sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,14) and struct.calcsize('P') == 8))" >nul 2>&1
if not errorlevel 1 (
  python -m venv .venv
  if errorlevel 1 goto failed
  goto deps
)
for %%V in (3.14 3.13 3.12 3.11) do (
  py -%%V -c "import struct; assert struct.calcsize('P')==8" >nul 2>&1
  if not errorlevel 1 (
    py -%%V -m venv .venv
    if errorlevel 1 goto failed
    goto deps
  )
)
echo Instala Python 3.11 a 3.14 x64 desde https://www.python.org/downloads/windows/
echo Activa Add Python to PATH y vuelve a ejecutar install.cmd.
goto failed
:deps
".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import isla, art; from PySide6.QtWidgets import QApplication"
if errorlevel 1 goto failed
echo Isla instalada. Usa Isla.cmd para iniciar o Demo.cmd para probar.
if /i "%~1"=="--check" exit /b 0
call Isla.cmd
exit /b 0
:failed
echo No se pudo instalar Isla.
if /i not "%~1"=="--check" pause
exit /b 1
