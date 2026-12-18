@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
title Профессиональная очистка кэша и временных файлов

:: --- 1. Права администратора ---
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Требуются права администратора. Перезапуск...
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

set "LOCAL=%LOCALAPPDATA%"
set "ROAMING=%APPDATA%"
set "USERPROFILE_DIR=%USERPROFILE%"
set "PROGRAMFILES_X86=%ProgramFiles(x86)%"

:: --- 2. Замер свободного места ДО (в байтах) ---
for /f %%A in ('powershell -NoProfile -Command "(Get-PSDrive C).Free"') do set "FREE_BEFORE=%%A"

echo Начинаю очистку. Некоторые файлы могут быть заняты — они будут пропущены.
echo.

:: ============================================================
:: 3. TEMP (Local + LocalLow + Системный)
:: ============================================================
echo [1/16] Temp (Local / LocalLow / Windows)...
call :CleanPath "%LOCAL%\Temp" "Local\Temp"
call :CleanPath "%USERPROFILE_DIR%\AppData\LocalLow\Temp" "LocalLow\Temp"
call :CleanPath "C:\Windows\Temp" "Windows\Temp"

:: ============================================================
:: 4. CrashDumps + WER + Дампы памяти
:: ============================================================
echo [2/16] Дампы сбоев и памяти...
call :CleanPath "%LOCAL%\CrashDumps" "CrashDumps"
call :CleanPath "%LOCAL%\Microsoft\Windows\WER" "WER"
if exist "C:\Windows\Memory.dmp" del /f /q "C:\Windows\Memory.dmp" >nul 2>&1
if exist "C:\Windows\Minidump" call :CleanPath "C:\Windows\Minidump" "Minidump"

:: ============================================================
:: 5. Кэш шейдеров GPU
:: ============================================================
echo [3/16] Кэш шейдеров (NVIDIA / AMD)...
call :CleanPath "%LOCAL%\NVIDIA\DXCache" "NVIDIA DXCache"
call :CleanPath "%LOCAL%\NVIDIA\GLCache" "NVIDIA GLCache"
call :CleanPath "%LOCAL%\AMD\DxCache" "AMD DxCache"

:: ============================================================
:: 6. Кэш пакетных менеджеров
:: ============================================================
echo [4/16] Кэш pip / npm / NuGet...
call :CleanPath "%LOCAL%\pip\cache" "pip cache"
python -m pip cache purge >nul 2>&1
call :CleanPath "%LOCAL%\npm-cache" "npm cache"
call :CleanPath "%LOCAL%\NuGet\v3-cache" "NuGet v3-cache"

:: ============================================================
:: 7. Кэш браузеров (Chrome + Edge)
:: ============================================================
echo [5/16] Кэш браузеров (Chrome / Edge)...
echo   Для полной очистки закройте браузеры. Продолжить? (Y/N)
choice /c YN /n /m "> "
if !errorlevel! equ 2 goto skip_browsers
taskkill /f /im chrome.exe >nul 2>&1
taskkill /f /im msedge.exe >nul 2>&1
timeout /t 2 >nul
for %%B in ("%LOCAL%\Google\Chrome\User Data" "%LOCAL%\Microsoft\Edge\User Data") do (
    if exist "%%~B" (
        for /d %%P in ("%%~B\*") do (
            call :CleanPath "%%P\Cache\Cache_Data" "Cache_Data (%%~nxP)"
            call :CleanPath "%%P\Code Cache\js" "Code Cache\js (%%~nxP)"
            call :CleanPath "%%P\Code Cache\wasm" "Code Cache\wasm (%%~nxP)"
            call :CleanPath "%%P\Service Worker\ScriptCache" "SW ScriptCache (%%~nxP)"
            call :CleanPath "%%P\Service Worker\CacheStorage" "SW CacheStorage (%%~nxP)"
        )
    )
)
:skip_browsers

:: ============================================================
:: 8. Discord
:: ============================================================
echo [6/16] Кэш Discord...
echo   Закройте Discord для полной очистки. Продолжить? (Y/N)
choice /c YN /n /m "> "
if !errorlevel! equ 2 goto skip_discord
taskkill /f /im Discord.exe >nul 2>&1
timeout /t 2 >nul
call :CleanPath "%ROAMING%\discord\Cache\Cache_Data" "Discord Cache_Data"
call :CleanPath "%ROAMING%\discord\Code Cache" "Discord Code Cache"
call :CleanPath "%ROAMING%\discord\GPUCache" "Discord GPUCache"
:skip_discord

:: ============================================================
:: 9. Spotify
:: ============================================================
echo [7/16] Кэш Spotify...
if exist "%LOCAL%\Spotify\Data" (
    taskkill /f /im Spotify.exe >nul 2>&1
    timeout /t 2 >nul
    call :CleanPath "%LOCAL%\Spotify\Data" "Spotify Data"
)

:: ============================================================
:: 10. Microsoft Teams (новый клиент)
:: ============================================================
echo [8/16] Кэш Microsoft Teams...
if exist "%LOCAL%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache" (
    taskkill /f /im ms-teams.exe >nul 2>&1
    timeout /t 2 >nul
    call :CleanPath "%LOCAL%\Packages\MSTeams_8wekyb3d8bbwe\LocalCache" "Teams LocalCache"
)

:: ============================================================
:: 11. UWP-кэш (TempState / LocalCache)
:: ============================================================
echo [9/16] UWP-кэш (TempState / LocalCache)...
for /d %%P in ("%LOCAL%\Packages\*") do (
    if exist "%%P\TempState" call :CleanPath "%%P\TempState" "UWP TempState (%%~nxP)"
    if exist "%%P\LocalCache" call :CleanPath "%%P\LocalCache" "UWP LocalCache (%%~nxP)"
)

:: ============================================================
:: 12. Thumbcache (с предупреждением)
:: ============================================================
echo [10/16] Кэш эскизов (thumbcache)...
echo   Проводник будет остановлен на несколько секунд. Продолжить? (Y/N)
choice /c YN /n /m "> "
if !errorlevel! equ 2 goto skip_thumb
if exist "%LOCAL%\Microsoft\Windows\Explorer\thumbcache_*.db" (
    echo   Останавливаю Проводник...
    taskkill /f /im explorer.exe >nul 2>&1
    timeout /t 2 >nul
    del /f /s /q "%LOCAL%\Microsoft\Windows\Explorer\thumbcache_*.db" >nul 2>&1
    start explorer.exe
    echo   Проводник перезапущен.
) else (
    echo   thumbcache не найден или уже пуст.
)
:skip_thumb

:: ============================================================
:: 13. Telegram Desktop (проверка обоих путей: Roaming и Local)
:: ============================================================
echo [11/16] Кэш Telegram Desktop...
if exist "%APPDATA%\Telegram Desktop\tdata" (
    call :CleanPath "%APPDATA%\Telegram Desktop\tdata\temp" "Telegram temp (Roaming)"
    call :CleanPath "%APPDATA%\Telegram Desktop\tdata\cache" "Telegram cache (Roaming)"
)
if exist "%LOCAL%\Telegram Desktop\tdata" (
    call :CleanPath "%LOCAL%\Telegram Desktop\tdata\temp" "Telegram temp (Local)"
    call :CleanPath "%LOCAL%\Telegram Desktop\tdata\cache" "Telegram cache (Local)"
)

:: ============================================================
:: 14. Adobe Media Cache
:: ============================================================
echo [12/16] Adobe Media Cache...
call :CleanPath "%ROAMING%\Adobe\Common\Media Cache" "Adobe Media Cache"
call :CleanPath "%ROAMING%\Adobe\Common\Media Cache Files" "Adobe Media Cache Files"

:: ============================================================
:: 15. Steam
:: ============================================================
echo [13/16] Кэш Steam...
call :CleanPath "%LOCAL%\Steam\htmlcache" "Steam htmlcache"
if exist "%PROGRAMFILES_X86%\Steam\appcache" (
    call :CleanPath "%PROGRAMFILES_X86%\Steam\appcache" "Steam appcache"
)

:: ============================================================
:: 16. OneDrive logs
:: ============================================================
echo [14/16] Логи OneDrive...
call :CleanPath "%LOCAL%\Microsoft\OneDrive\logs" "OneDrive logs"

:: ============================================================
:: 17. WINDOWS UPDATE + DELIVERY OPTIMIZATION (С ПРОВЕРКОЙ СЛУЖБ)
:: ============================================================
echo [15/20] Windows Update / Delivery Optimization...
:: Проверяем, была ли служба wuauserv запущена до очистки (код 4 = SERVICE_RUNNING, не зависит от языка)
sc query wuauserv | find "4" >nul && set "WUASERV_WAS_RUNNING=1" || set "WUASERV_WAS_RUNNING=0"
net stop wuauserv >nul 2>&1
net stop DoSvc >nul 2>&1
if exist "C:\Windows\SoftwareDistribution\Download" (
    call :CleanPath "C:\Windows\SoftwareDistribution\Download" "Windows Update Download"
)
if exist "C:\Windows\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache" (
    call :CleanPath "C:\Windows\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache" "Delivery Optimization Cache"
)
:: Запускаем службу обратно, только если она была активна
if "!WUASERV_WAS_RUNNING!"=="1" net start wuauserv >nul 2>&1
net start DoSvc >nul 2>&1

:: ============================================================
:: 18. Windows Search (с остановкой службы)
:: ============================================================
echo [16/17] Кэш Windows Search...
net stop WSearch >nul 2>&1
if exist "C:\ProgramData\Microsoft\Search\Data\Applications\Windows" (
    call :CleanPath "C:\ProgramData\Microsoft\Search\Data\Applications\Windows" "Windows Search"
)
if exist "C:\ProgramData\Microsoft\Search\Data\Temp" (
    call :CleanPath "C:\ProgramData\Microsoft\Search\Data\Temp" "Search Temp"
)
net start WSearch >nul 2>&1

:: ============================================================
:: 19. Корзина (с подтверждением)
:: ============================================================
echo [17/17] Корзина...
echo   Очистить корзину? (Y/N)
choice /c YN /n /m "> "
if !errorlevel! equ 1 (
    powershell -NoProfile -Command "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"
    echo   Корзина очищена.
)

:: ============================================================
:: (ОПЦИОНАЛЬНО) Кэш Windows Defender
:: Раскомментируйте, если хотите очищать историю сканирований.
:: ============================================================
:: echo [Опционально] История Windows Defender...
:: if exist "C:\ProgramData\Microsoft\Windows Defender\Scans\History" (
::     call :CleanPath "C:\ProgramData\Microsoft\Windows Defender\Scans\History" "Defender History"
:: )

:: ============================================================
:: (НЕ РЕКОМЕНДУЕТСЯ) Prefetch
:: Удаление замедляет первый запуск программ. Оставлено закомментированным.
:: ============================================================
:: if exist "C:\Windows\Prefetch" (
::     call :CleanPath "C:\Windows\Prefetch" "Prefetch"
:: )

:: ============================================================
:: ИТОГ (расчёт в PowerShell для избежания переполнения)
:: ============================================================
for /f %%A in ('powershell -NoProfile -Command "(Get-PSDrive C).Free"') do set "FREE_AFTER=%%A"
for /f %%A in ('powershell -NoProfile -Command "[math]::Round((%FREE_AFTER% - %FREE_BEFORE%) / 1MB)"') do set "FREED_MB=%%A"

echo.
echo ============================================
echo Очистка завершена.
echo Освобождено суммарно: !FREED_MB! МБ.
echo Некоторые файлы могли быть пропущены, если были заняты.
echo Рекомендуется перезагрузить компьютер.
echo ============================================
pause
endlocal
exit /b

:: ============================================================
:: ПОДПРОГРАММА ОЧИСТКИ
:: ============================================================
:CleanPath
if not exist "%~1" (
    echo   Пропуск: %~2 не найден.
    exit /b
)
del /f /s /q "%~1\*" >nul 2>&1
for /d %%P in ("%~1\*") do rmdir "%%P" /s /q >nul 2>&1
echo   %~2: очищено.
exit /b
