@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  call install.cmd --check
  if errorlevel 1 goto end
)
set "apps="
echo Selecciona las integraciones locales que quieres modificar.
choice /m "Claude Code" /c SN
if errorlevel 2 goto codex
set "apps=claude"
:codex
choice /m "Codex" /c SN
if errorlevel 2 goto cursor
set "apps=%apps% codex"
:cursor
choice /m "Cursor" /c SN
if errorlevel 2 goto apply
set "apps=%apps% cursor"
:apply
if not defined apps goto end
".venv\Scripts\python.exe" hooks.py preview %apps%
if errorlevel 1 goto end
echo Isla guarda estado, carpeta, hora e identificador resumido en este equipo.
echo Se creara una copia de cada configuracion existente que cambie.
choice /c IQC /m "Instalar, Quitar o Cancelar"
if errorlevel 3 goto end
if errorlevel 2 (
  ".venv\Scripts\python.exe" hooks.py remove %apps%
) else (
  ".venv\Scripts\python.exe" hooks.py install %apps%
)
if not errorlevel 1 echo Listo. Reinicia las apps y revisa los hooks en cada una.
:end
pause
