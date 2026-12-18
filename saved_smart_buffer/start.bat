@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo Не найден py.exe. Установите Python 3.10 или новее с python.org и включите py launcher.
  pause
  exit /b 1
)

py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo Нужен Python 3.10 или новее.
  pause
  exit /b 1
)

py -3 -c "import cryptography" 1>nul 2>nul
if errorlevel 1 (
  echo Устанавливаю библиотеки...
  py -3 -m pip install -r "%~dp0req.txt"
  if errorlevel 1 (
    echo Не удалось установить библиотеки.
    pause
    exit /b 1
  )
)

start "" pyw -3 "%~dp0clipboard_vault.pyw"
endlocal
