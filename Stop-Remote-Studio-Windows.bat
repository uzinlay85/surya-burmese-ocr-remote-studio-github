@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo   Stopping Surya Remote Studio (Port 8766) and Clearing Cache
echo ============================================================
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8766" ^| findstr "LISTENING"') do (
    echo Stopping Studio server PID %%a ...
    taskkill /F /PID %%a >nul 2>&1
)
if exist "app\__pycache__" (
    echo Clearing Python cache ...
    rmdir /s /q "app\__pycache__"
)
echo Done! Studio stopped and cache cleared.
timeout /t 2 >nul
exit /b 0
