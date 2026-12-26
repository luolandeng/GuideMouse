@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "gm=%~dp0setup_guide.py"
if not exist "%gm%" (
  echo Please extract the entire GuideMouse ZIP first.
  exit /b 2
)
for %%V in (3.12 3.11) do (
  py.exe -%%V -I -c "import sys;sys.exit(sys.maxsize < 2**32)" >nul 2>&1
  if not errorlevel 1 (
    py.exe -%%V -I -X utf8 "%gm%" %*
    goto done
  )
)
python.exe -I -X utf8 "%gm%" %*
:done
set "rc=%errorlevel%"
if %rc% equ 9009 echo Install Python 3.12 x64 from python.org first, then retry.
if "%~1"=="" pause
exit /b %rc%
