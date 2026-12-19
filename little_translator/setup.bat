@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python не найден. Установите Python 3.11 или новее и повторите попытку.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Создаю виртуальное окружение...
    python -m venv .venv
    if errorlevel 1 goto :fail
)

echo Устанавливаю зависимости...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements-setup.txt
if errorlevel 1 goto :fail

echo Скачиваю и подготавливаю модели OPUS-MT...
".venv\Scripts\python.exe" setup_models.py
if errorlevel 1 goto :fail

echo.
echo Готово. Запустите run.bat
pause
exit /b 0

:fail
echo.
echo Установка завершилась с ошибкой.
pause
exit /b 1
