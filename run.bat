@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python was not found on PATH.
    echo Install Python 3.10 or newer from https://python.org and try again.
    pause
    exit /b 1
)

python -m gamedock %*
if errorlevel 1 (
    echo.
    echo GameDock exited with an error. Check the log in %%APPDATA%%\GameDock\logs\
    pause
)
