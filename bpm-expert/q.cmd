@echo off
rem ============================================================
rem  AWS6 BPM Expert - command line entry
rem  Usage:  q.cmd "your question"
rem          q.cmd "signature participants" --top 5
rem          q.cmd "cron scheduled job" --code
rem          q.cmd --api createProcessInstance
rem  NOTE: keep this file pure ASCII. Non-ASCII bytes in .cmd files
rem        break cmd.exe parsing (it reads them as ANSI/GBK).
rem ============================================================
setlocal
chcp 65001 >nul 2>&1
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "BPM_HOME=%~dp0"
if "%BPM_HOME:~-1%"=="\" set "BPM_HOME=%BPM_HOME:~0,-1%"

set "PYEXE="
if exist "%BPM_HOME%\runtime\python.txt" (
  set /p PYEXE=<"%BPM_HOME%\runtime\python.txt"
)
if not defined PYEXE set "PYEXE=python"
if defined PYEXE if not exist "%PYEXE%" set "PYEXE=python"

"%PYEXE%" "%BPM_HOME%\scripts\ask.py" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [hint] python not found or index missing.
  echo   1^) check:  python --version
  echo   2^) reinstall:  powershell -ExecutionPolicy Bypass -File "%BPM_HOME%\install.ps1" -Home "%BPM_HOME%"
)
endlocal & exit /b %RC%
