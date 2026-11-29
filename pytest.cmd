@echo off
setlocal
set "runner=python"
if exist "%~dp0.venv\Scripts\python.exe" set "runner=%~dp0.venv\Scripts\python.exe"
"%runner%" -m pytest %*
exit /b %errorlevel%
