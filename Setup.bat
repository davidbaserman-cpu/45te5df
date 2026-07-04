@echo off
REM ============================================================
REM  One-time / anytime configuration editor (admin only).
REM  Opens .env so you can change BOT_TOKEN and ADMIN_IDS.
REM  ASCII only on purpose (see note in Start.bat).
REM ============================================================
setlocal enableextensions
cd /d "%~dp0"

if not exist ".env" (
    echo [SETUP] .env not found, creating it from .env.example ...
    copy /y ".env.example" ".env" >nul
)

echo ============================================================
echo  Edit your bot settings (admin only):
echo    BOT_TOKEN=  token from @BotFather
echo    ADMIN_IDS=  your Telegram numeric ID
echo  Save the file and close Notepad when done.
echo ============================================================
notepad ".env"

echo.
echo Done. These values are stored in .env and reused on every start.
echo Press any key to close . . .
pause >nul
endlocal
