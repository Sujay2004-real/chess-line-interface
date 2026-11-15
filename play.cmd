@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel% equ 0 (
    py -3 "%~dp0play.py" %*
) else (
    python "%~dp0play.py" %*
)
if errorlevel 1 (
    echo.
    echo Could not launch Chess Line Interface. See README.md for setup instructions.
    pause
)
