@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

set "NEW_VER=%~1"
set "MSG=%~2"
if "%NEW_VER%"=="" (
    echo Использование: scripts\publish_update.bat ^<версия^> [описание]
    echo Пример:        scripts\publish_update.bat 1.2.1 "Улучшение точности"
    exit /b 1
)
if "%MSG%"=="" set "MSG=Release v%NEW_VER%"

echo [1/3] Обновление версии до %NEW_VER%...
powershell -NoProfile -Command "$v = '%NEW_VER%'; $p1 = 'src\voicetype\__init__.py'; $t1 = [System.IO.File]::ReadAllText($p1, [System.Text.Encoding]::UTF8) -replace 'APP_VERSION\s*=\s*\"[^\"]*\"', ('APP_VERSION = \"' + $v + '\"'); [System.IO.File]::WriteAllText($p1, $t1, (New-Object System.Text.UTF8Encoding($false))); $p2 = 'packaging\setup.iss'; $t2 = ([System.IO.File]::ReadAllText($p2, [System.Text.Encoding]::UTF8) -replace '#define MyAppVersion \"[^\"]*\"', ('#define MyAppVersion \"' + $v + '\"')) -replace \"`r?`n\", \"`r`n\"; [System.IO.File]::WriteAllText($p2, $t2, (New-Object System.Text.UTF8Encoding($true)))"
if errorlevel 1 exit /b 1

echo [2/3] Запуск автотестов...
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 exit /b 1

echo [3/3] Отправка обновления в GitHub (origin/main)...
git add -A
git commit -m "%MSG% (v%NEW_VER%)"
git push -u origin main
if errorlevel 1 (
    echo.
    echo [ВНИМАНИЕ] Не удалось отправить на GitHub. Проверьте, что репозиторий создан и привязан к origin.
    exit /b 1
)
echo.
echo Готово! GitHub Actions автоматически соберёт и опубликует VoiceType_Setup.exe v%NEW_VER%.
