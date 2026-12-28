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
".venv\Scripts\python.exe" -c "import re, sys, pathlib; v = sys.argv[1]; p1 = pathlib.Path(r'src/voicetype/__init__.py'); t1 = re.sub(r'APP_VERSION\s*=\s*\"[^\"]+\"', f'APP_VERSION = \"{v}\"', p1.read_text('utf-8')); p1.write_text(t1, 'utf-8'); p2 = pathlib.Path(r'packaging/setup.iss'); t2 = re.sub(r'#define MyAppVersion \"[^\"]+\"', f'#define MyAppVersion \"{v}\"', p2.read_text('utf-8-sig')); p2.write_text(t2, 'utf-8-sig', newline='\r\n')" "%NEW_VER%"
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
