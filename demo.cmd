@echo off
rem Double-click to run the Polymath demo. Pass -Refresh to pull fresh papers first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0demo.ps1" %*
pause
