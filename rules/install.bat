@echo off
rem  Double-click to install the agent rules (continuity-lattice-v1).
rem  Keep this file in the same folder as agentctl.py, AGENTS.md and BOOTSTRAP.txt.
setlocal
cd /d "%~dp0"

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python 3 is not installed. Get it from https://www.python.org/downloads/
  echo During setup, tick "Add python.exe to PATH". Then double-click this file again.
  pause
  exit /b 1
)
where git >nul 2>nul
if errorlevel 1 (
  echo Git is not installed. Get it from https://git-scm.com/download/win
  echo Then double-click this file again.
  pause
  exit /b 1
)

echo.
set /p PROJECT="Drag a project folder here and press Enter (or just press Enter to skip): "
if defined PROJECT (
  %PY% agentctl.py install --project %PROJECT%
) else (
  %PY% agentctl.py install
)
echo.
pause
