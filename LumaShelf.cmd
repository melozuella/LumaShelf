@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv\ready-0.1.0" if exist ".venv\Scripts\python.exe" goto run
echo First launch creates a local environment and installs dependencies from PyPI.
python -c "import sys;sys.exit(sys.version_info[:2] != (3,13))" || goto missing
python -m venv .venv || goto fail
".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements.txt || goto fail
echo ready>".venv\ready-0.1.0"
:run
".venv\Scripts\python.exe" -B main.py
if errorlevel 1 goto fail
exit /b 0
:missing
echo Please install Python 3.13 x64 and add it to PATH.
:fail
pause
exit /b 1
