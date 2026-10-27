@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
python -X utf8 play_subway_surfers_sandbox.py %*
exit /b %errorlevel%
