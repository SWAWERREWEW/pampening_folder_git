@echo off
cd /d "%~dp0"
python -c "import pystray,PIL,win32gui" 1>nul 2>nul
if errorlevel 1 (
    python -m pip install -r "%~dp0requirements.txt"
    if errorlevel 1 (
        echo Could not install libraries. Run: pip install -r requirements.txt
        pause
        exit /b 1
    )
)
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%~dp0air_windows.py"
    exit /b 0
)
start "" python "%~dp0air_windows.py"
