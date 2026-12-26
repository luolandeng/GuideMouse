@echo off
setlocal
chcp 65001 >nul
set "gm_py=%~dp0.venv\Scripts\python.exe"
if not exist "%gm_py%" set "gm_py=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%gm_py%" set "gm_py=python.exe"
"%gm_py%" -B -X utf8 "%~dp0ask_here.py"
if errorlevel 1 pause
