@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "PYTHONPATH=%CD%\src"
set "UV_PROJECT_ENVIRONMENT="
if /i "%~1"=="setup" goto setup
if /i not "%~1"=="aws" goto help
if not exist ".venv\Scripts\python.exe" goto help
if /i "%~2"=="skku" goto run
if /i "%~2"=="check" goto check
:help
echo Run .\demo.cmd setup, set KAFKA_BOOTSTRAP_SERVERS and OPENROUTER_API_KEY in site.env, then .\demo.cmd aws check or .\demo.cmd aws skku
exit /b 1
:setup
uv sync --frozen --python 3.12
if errorlevel 1 exit /b 1
if not exist "site.env" copy /-Y "site.env.example" "site.env" >nul
if not exist "site.env" exit /b 1
echo Set KAFKA_BOOTSTRAP_SERVERS and OPENROUTER_API_KEY in site.env and run .\demo.cmd aws skku
exit /b 0
:check
.venv\Scripts\python.exe -m skku.worker --check
exit /b %errorlevel%
:run
.venv\Scripts\python.exe -m skku.worker
exit /b %errorlevel%
