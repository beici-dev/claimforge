@echo off
rem Run the claimforge harness from a copy of the repository.
rem The desktop shortcut calls this file so the logic stays versioned with the code.
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo No .venv found. From the repository root run:
  echo     py -3.11 -m venv .venv
  echo     .venv\Scripts\python.exe -m pip install -e ".[docx,test]"
  pause
  exit /b 2
)
".venv\Scripts\python.exe" eval\run.py
set code=%ERRORLEVEL%
echo.
if "%code%"=="0" (echo RESULT: PASS - every case matched) else (echo RESULT: FAIL - see the table above)
echo.
pause
exit /b %code%
