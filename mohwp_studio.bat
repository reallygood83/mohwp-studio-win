@echo off
chcp 65001 >nul 2>&1
set PYTHONUTF8=1
set PATH=%PATH%;%APPDATA%\Python\Python312\Scripts;%ProgramFiles%\Python312;%ProgramFiles%\Python312\Scripts;%APPDATA%\npm;%ProgramFiles%\nodejs
echo.
echo ============================================
echo   한글의 달인 Studio 시작 중...
echo   Claude Code CLI 경로 포함
echo ============================================
echo.
mohwp.exe studio
pause
