@echo off
cd /d "%~dp0"
echo ======================================
echo   AZRAX AI PRO v5.0
echo ======================================
echo.
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
)
python azrax.py
pause
