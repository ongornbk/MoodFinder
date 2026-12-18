@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto dependencies
where py >nul 2>nul
if errorlevel 1 goto python_fallback
py -3 -m venv .venv
if errorlevel 1 goto failed
goto dependencies
:python_fallback
where python >nul 2>nul
if errorlevel 1 (
    echo Zainstaluj Python 3.10 lub nowszy i dodaj go do PATH.
    goto failed
)
python -m venv .venv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -c "from PySide6.QtWidgets import QApplication" >nul 2>nul
if not errorlevel 1 goto launch
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:launch
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Nie udalo sie uruchomic MoodFinder. Sprawdz komunikaty powyzej.
pause
exit /b 1
