@echo off
chcp 65001 >nul
title 地铁跑酷 AI 自动游玩灵傀
cd /d "%~dp0"
python play_subway_surfers.py
pause
