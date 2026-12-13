@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File ".\ops\stop-local.ps1"
if errorlevel 1 pause
