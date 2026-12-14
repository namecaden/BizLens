@echo off
rem ============================================================
rem  BizLens UI - double-click launcher (no console window)
rem  Already running? Just re-opens the browser page.
rem  Logic: scripts\win_launch.py  Log: data\ui_launch.log
rem ============================================================
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo [BizLens] .venv not found. Create it first:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install -e ".[dev,ui]"
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "scripts\win_launch.py"
endlocal