@echo off
chcp 65001 >nul
title 地铁跑酷 · AR战术目镜透视覆盖系统
echo =====================================================================
echo    🕶️ 地铁跑酷 · 战术目镜 AR 覆盖系统 (AR Tactical Visor)
echo =====================================================================
echo [*] 正在启动 AR 战术透视引擎...
echo.

set PYTHON_CMD=C:\Python313\python.exe
if not exist "%PYTHON_CMD%" (
    set PYTHON_CMD=python
)

"%PYTHON_CMD%" "%~dp0play_ar_mask.py" %*

if %errorlevel% neq 0 (
    echo.
    echo [!] 运行发生异常，请检查错误提示。
    pause
)
