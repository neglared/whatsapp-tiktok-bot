@echo off
title Bot Telegram TikTok
cd /d "%~dp0"
echo Demarrage du bot Telegram...
.\.venv\Scripts\python.exe telegram_bot.py
pause
