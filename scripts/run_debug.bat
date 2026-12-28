@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
echo Запуск VoiceType (с консолью)...
"%CD%\.venv\Scripts\python.exe" "%CD%\src\main.py"
if errorlevel 1 (
    echo.
    echo Произошла ошибка. Подробности в файле voicetype.log
    pause
)
