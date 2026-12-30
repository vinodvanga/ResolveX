@echo off
cd /d "%~dp0"
py -3 www\server.py
if errorlevel 1 python www\server.py
pause
