@echo off
rem Starts USER SNIPE. Finds Python, and offers to install it if it is missing.
setlocal
cd /d "%~dp0"

rem Test that Python really runs, not just that a "py" or "python" file exists
rem (Windows ships stand-ins that exist but have no Python behind them).
py -3 --version >nul 2>nul && (py -3 discord_sniper.py %* & goto :ran)
python --version >nul 2>nul && (python discord_sniper.py %* & goto :ran)

echo.
echo   USER SNIPE needs Python 3.9 or newer, and it is not installed.
echo.
where winget >nul 2>nul || (
  echo   Get it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^),
  echo   then run this file again.
  goto :end
)
set /p ANSWER=  Install it now with winget? [Y/n] 
if /i "%ANSWER%"=="n" goto :end
winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
echo.
echo   Done. Close this window and run run.bat again so Windows picks up Python.
goto :end

:ran
rem Normal exit: close the window. An error (exit code 1 or more): stay open so you can read it.
if errorlevel 1 goto :end
exit /b 0

:end
echo.
pause
