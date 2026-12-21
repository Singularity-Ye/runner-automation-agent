@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
title Bear Run YOLO Labeler

set "RUNNER_PYTHON=%~dp0.venv-gpu\Scripts\python.exe"
if exist "%RUNNER_PYTHON%" goto run
set "RUNNER_PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%RUNNER_PYTHON%" goto run
set "RUNNER_PYTHON=python"

:run
"%RUNNER_PYTHON%" -X utf8 "%~dp0tools\quick_label_yolo.py" --dataset-dir "%~dp0datasets\bear-run\seed_v1" %*
exit /b %errorlevel%
