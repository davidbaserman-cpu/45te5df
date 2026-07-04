@echo off
REM ============================================================
REM  Telegram Subscription Bot - launcher (Windows)
REM  ASCII only on purpose: non-ASCII characters in a .bat file
REM  can break cmd.exe parsing and make the window close instantly.
REM ============================================================
setlocal enableextensions
cd /d "%~dp0"

set "VENV_DIR=venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"

REM ---- 1. Find a base Python interpreter ----
set "PY_LAUNCHER="
where py >nul 2>nul && set "PY_LAUNCHER=py -3"
if not defined PY_LAUNCHER (
    where python >nul 2>nul && set "PY_LAUNCHER=python"
)
if not defined PY_LAUNCHER (
    echo [ERROR] Python was not found. Install Python 3.11+ from https://www.python.org/downloads/
    echo         and enable "Add python.exe to PATH" during installation.
    goto :end
)

REM ---- 2. Create virtual environment on first run ----
if not exist "%VENV_PY%" (
    echo [SETUP] Creating virtual environment in "%VENV_DIR%" ...
    %PY_LAUNCHER% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERROR] Failed to create the virtual environment.
        goto :end
    )
)

if not exist "%VENV_PY%" (
    echo [ERROR] Virtual environment python not found at "%VENV_PY%".
    goto :end
)

REM ---- 3. Install / update dependencies ----
echo [SETUP] Installing dependencies from requirements.txt ...
"%VENV_PY%" -m pip install --upgrade pip >nul
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies. Check your internet connection.
    goto :end
)

REM ---- 4. First-time config: create .env and open it for editing ----
if not exist ".env" (
    echo [SETUP] First run: creating .env from .env.example ...
    copy /y ".env.example" ".env" >nul
    echo.
    echo ============================================================
    echo  ONE-TIME SETUP (admin only)
    echo  Notepad will now open the .env file. Fill in:
    echo    BOT_TOKEN=  your bot token from @BotFather
    echo    ADMIN_IDS=  your Telegram numeric ID
    echo  Save the file, close Notepad, then press any key here.
    echo ============================================================
    echo.
    notepad ".env"
    pause
)

REM ---- 5. Run the bot (errors are captured into error.log / bot.log) ----
echo [RUN] Starting the bot ...
"%VENV_PY%" -m app.main
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] The bot stopped with exit code %EXIT_CODE%.
    echo         See error.log and bot.log in this folder for the full traceback.
)

:end
echo.
echo Press any key to close this window . . .
pause >nul
endlocal
