@echo off
setlocal
cd /d "%~dp0"
py -3 "%~dp0clipboard_vault.pyw" --stop
if errorlevel 1 pause
endlocal
