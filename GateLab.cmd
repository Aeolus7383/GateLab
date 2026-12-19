@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto ready
echo Preparing a local Python environment for GateLab...
py -3 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto install
set "runtime=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\selected-framework"
if not exist "%runtime%" goto systempython
set /p "framework="<"%runtime%"
if not exist "%framework%\dependencies\python\python.exe" goto systempython
"%framework%\dependencies\python\python.exe" -m venv .venv
if exist ".venv\Scripts\python.exe" goto install
:systempython
python -m venv .venv
if not "%errorlevel%"=="0" goto failed
:ready
".venv\Scripts\python.exe" -c "import flask, jwt, requests, cryptography, playwright" 2>nul
if not errorlevel 1 goto launch
:install
echo Installing dependencies...
".venv\Scripts\python.exe" -u -m pip --disable-pip-version-check --no-input install --progress-bar off --retries 2 --timeout 20 -r requirements.txt
if not "%errorlevel%"=="0" goto failed
:launch
if /i "%~1"=="--test" goto tests
".venv\Scripts\python.exe" -m gatelab --open --port 0
if not "%errorlevel%"=="0" goto failed
exit /b 0
:tests
".venv\Scripts\python.exe" -m unittest discover -v
exit /b %errorlevel%
:failed
echo GateLab requires Python 3.12 with venv and pip. See README.md for setup.
pause
exit /b 1
