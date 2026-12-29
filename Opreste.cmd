@echo off
cd /d "%~dp0"
python local.py stop
if errorlevel 1 pause
