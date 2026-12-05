@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Stopping RoadDocs AI
echo ============================================================

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop.ps1"
exit /b %errorlevel%
