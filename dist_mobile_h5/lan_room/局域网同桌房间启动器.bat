@echo off
rem PAW Companion - LAN Gomoku room server launcher (Windows)
rem Runs room_server.py from the folder containing this script.
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 room_server.py %*
  set "EXITCODE=%ERRORLEVEL%"
  goto :done
)
where python >nul 2>nul
if not errorlevel 1 (
  python room_server.py %*
  set "EXITCODE=%ERRORLEVEL%"
  goto :done
)
echo Python 3.9+ was not found. Please install Python from python.org and enable "Add Python to PATH".
set "EXITCODE=1"
:done
if not "%EXITCODE%"=="0" (
  echo.
  echo The room server stopped with exit code %EXITCODE%.
  pause
)
exit /b %EXITCODE%
