@echo off
setlocal
cd /d "%~dp0"

set "PY=D:\Programs\pythons\python_3.12.10\python.exe"
set "PYW=D:\Programs\pythons\python_3.12.10\pythonw.exe"

if not exist "%PY%" set "PY=python"
if not exist "%PYW%" set "PYW=pythonw"

"%PY%" -c "import tkinter,pynput,pystray,PIL" 1>nul 2>nul
if errorlevel 1 (
  echo Installing dependencies...
  "%PY%" -m venv .venv
  .\.venv\Scripts\activate.bat
  "%PY%" -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 (
    echo Failed to install packages.
    pause
    exit /b 1
  )
)

start "" "%PYW%" "%~dp0keyboard_overlay.py"
endlocal
