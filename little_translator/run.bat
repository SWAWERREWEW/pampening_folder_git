@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Сначала запустите setup.bat
    pause
    exit /b 1
)

if not exist "models\en-ru\model.bin" (
    echo Модели не найдены. Сначала запустите setup.bat
    pause
    exit /b 1
)

".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
