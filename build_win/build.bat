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

rem نسخ PostgreSQL — robocopy وبعدها تأكيد إن الملفات المهمة موجودة
robocopy "build_win\pgsql" "dist\AlGehanyTexDemo\pgsql" /MIR /NFL /NDL /NJH /NJS /NP
if errorlevel 8 (
  echo [خطأ] نسخ ملفات PostgreSQL فشل. شغّل CMD كـ Administrator وحاول تاني.
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgsql\share\postgres.bki" (
  echo [خطأ] postgres.bki مش موجود في dist — النسخ ناقص.
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgsql\bin\initdb.exe" (
  echo [خطأ] initdb.exe مش موجود في dist — النسخ ناقص.
  exit /b 1
)
echo demo > "dist\AlGehanyTexDemo\trial.flag"
echo.
echo تم: dist\AlGehanyTexDemo
endlocal
