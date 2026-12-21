@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
title Subway Surfers Tactical AR Mask
echo =====================================================================
echo    [AR HUD] Subway Surfers Tactical AR Visor Mask
echo =====================================================================
echo [*] Starting AR Vision Engine...
echo.

set "RUNNER_PYTHON=%~dp0.venv-gpu\Scripts\python.exe"
if exist "%RUNNER_PYTHON%" goto run
set "RUNNER_PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%RUNNER_PYTHON%" goto run
set "RUNNER_PYTHON=C:\Python313\python.exe"
if exist "%RUNNER_PYTHON%" goto run
set "RUNNER_PYTHON="
for %%I in (python.exe) do set "RUNNER_PYTHON=%%~$PATH:I"
if not defined RUNNER_PYTHON (
    echo [ERROR] Python was not found. Install Python 3.10 or newer.
    exit /b 1
)

:run
"%RUNNER_PYTHON%" -X utf8 -u "%~dp0play_ar_mask.py" %*
set "RUNNER_EXIT_CODE=%errorlevel%"

if not "%RUNNER_EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] Program exited with code %RUNNER_EXIT_CODE%.
)
exit /b %RUNNER_EXIT_CODE%
