@echo off
rem Abre la interfaz de pruebas de relés en el navegador (usa el Python de cmc_bridge).
set "PYTHONUTF8=1"
"%~dp0..\cmc_bridge\.venv\Scripts\python.exe" "%~dp0interfaz.py" --abrir %*
pause
