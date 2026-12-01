@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Instalando FacturaGas ===
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || (echo No se encontro Python. Instalalo desde python.org & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
echo.
echo Listo. Abre FacturaGas con "Iniciar FacturaGas.bat".
pause
