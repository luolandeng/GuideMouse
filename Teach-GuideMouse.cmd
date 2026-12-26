@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "gm_py=%~dp0.venv\Scripts\python.exe"
if not exist "%gm_py%" set "gm_py=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%gm_py%" set "gm_py=python.exe"
"%gm_py%" -B -X utf8 "%~dp0teach_here.py"
set "gm_result=%errorlevel%"
pause
exit /b %gm_result%
