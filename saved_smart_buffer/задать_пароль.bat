@echo off
setlocal
cd /d "%~dp0"
pyw -3 "%~dp0clipboard_vault.pyw" --set-password
endlocal
