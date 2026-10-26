@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Subway Surfers Manual Play

echo ========================================================
echo   Subway Surfers Manual Game Launcher
echo ========================================================
echo.
echo [*] 正在为仙尊启动独立沙盒浏览器窗口 (加载 browser_user_data 存档)...
python launch_manual_play.py
if %errorlevel% neq 0 (
    echo.
    echo [!] 沙盒调起受阻，正在自动调起系统默认浏览器...
    start https://poki.com/en/g/subway-surfers
    pause
)
