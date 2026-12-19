@echo off
REM بناء نسخة الديمو على ويندوز
setlocal
cd /d "%~dp0.."

if not exist "build_win\pgsql\bin\initdb.exe" (
  echo [خطأ] حط ملفات PostgreSQL في build_win\pgsql أول (لازم يكون فيها bin\initdb.exe)
  exit /b 1
)

pyinstaller --noconfirm --clean --windowed --name AlGehanyTexDemo ^
  --add-data "app\migrations;app\migrations" ^
  --add-data "config.ini;." ^
  --add-data "sample_data.sql;." ^
  --hidden-import psycopg2 ^
  --hidden-import openpyxl ^
  main.py

if errorlevel 1 exit /b 1

xcopy /E /I /Y "build_win\pgsql" "dist\AlGehanyTexDemo\pgsql" >nul
echo demo > "dist\AlGehanyTexDemo\trial.flag"
echo.
echo تم: dist\AlGehanyTexDemo
endlocal
