@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set "NEW_VER=%~1"
set "MSG=%~2"
set "NOTES_FILE=%~3"
if "%NEW_VER%"=="" (
    echo Использование: scripts\publish_update.bat ^<версия^> [описание] [файл_списка_изменений]
    echo Пример:        scripts\publish_update.bat 1.2.2 "Улучшение точности" notes.md
    exit /b 1
)
if "%MSG%"=="" set "MSG=Release v%NEW_VER%"

echo [1/3] Обновление версии до %NEW_VER%...
".venv\Scripts\python.exe" "scripts\bump_version.py" "%NEW_VER%"
if errorlevel 1 exit /b 1

echo [2/3] Запуск автотестов...
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 exit /b 1

echo [3/3] Отправка кода и релизного тега v%NEW_VER% в GitHub...
git add -A
git commit -m "%MSG%"
git push -u origin main
if errorlevel 1 exit /b 1
if not "%NOTES_FILE%"=="" (
    if exist "%NOTES_FILE%" (
        git tag -a -f "v%NEW_VER%" -F "%NOTES_FILE%"
    ) else (
        git tag -a -f "v%NEW_VER%" -m "%MSG%"
    )
) else (
    git tag -a -f "v%NEW_VER%" -m "%MSG%"
)
git push -f origin "v%NEW_VER%"
if errorlevel 1 exit /b 1
echo.
echo Готово! GitHub Actions автоматически соберёт и опубликует публичный релиз VoiceType_Setup.exe v%NEW_VER%.
