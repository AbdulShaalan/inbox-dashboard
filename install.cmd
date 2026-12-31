@echo off
rem Windows blocks downloaded scripts by default. This allows only the ones in this folder.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
pause
