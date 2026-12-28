@echo off
chcp 65001 >nul
setlocal
set "PAW_DIR=%~dp0"
if "%PAW_DIR:~-1%"=="\" set "PAW_DIR=%PAW_DIR:~0,-1%"
if not exist "%PAW_DIR%\lan_room\room_server.py" (
  echo [ERROR] 未找到 lan_room\room_server.py，请确认已完整解压 H5 包。
  pause
  exit /b 1
)
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%PAW_DIR%\lan_room\room_server.py" --root "%PAW_DIR%" %*
) else (
  python "%PAW_DIR%\lan_room\room_server.py" --root "%PAW_DIR%" %*
)
if errorlevel 1 pause
