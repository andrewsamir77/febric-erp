@echo off
REM بناء نسخة الديمو على ويندوز
REM
REM مدة النسخة التجريبية = الرقم اللي تحت (TRIAL_DAYS).
REM عايز مدة تانية؟ غيّر الرقم ده وبس، أو شغّل:  build.bat 14
setlocal
cd /d "%~dp0.."

set TRIAL_DAYS=7
if not "%~1"=="" set TRIAL_DAYS=%~1

if not exist "build_win\pgsql\bin\initdb.exe" (
  echo [خطأ] حط ملفات PostgreSQL في build_win\pgsql أول (لازم يكون فيها bin\initdb.exe)
  exit /b 1
)

rem مدة التجربة بتتكتب في ملف بايثون بيتحوّل لـ pyc جوه الـ exe (مش ملف جنبه)
> "app\trial_build.py" echo TRIAL_DAYS = %TRIAL_DAYS%
python -c "import importlib.util,sys;spec=importlib.util.spec_from_file_location('t','app/trial_build.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);ok=isinstance(m.TRIAL_DAYS,int) and m.TRIAL_DAYS>0;print('مدة النسخة التجريبية:',m.TRIAL_DAYS,'يوم');sys.exit(0 if ok else 1)"
if errorlevel 1 (
  echo [خطأ] مدة النسخة التجريبية غلط: %TRIAL_DAYS% — لازم رقم صحيح أكبر من صفر.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)

del "app\__pycache__\trial_build*" >nul 2>&1

pyinstaller --noconfirm --clean --windowed --name AlGehanyTexDemo ^
  --add-data "app\migrations;app\migrations" ^
  --add-data "config.ini;." ^
  --add-data "sample_data.sql;." ^
  --hidden-import psycopg2 ^
  --hidden-import openpyxl ^
  --hidden-import app.trial_build ^
  main.py

if errorlevel 1 (
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)

rem نسخ PostgreSQL — robocopy وبعدها تأكيد إن الملفات المهمة موجودة
robocopy "build_win\pgsql" "dist\AlGehanyTexDemo\pgsql" /MIR /NFL /NDL /NJH /NJS /NP
if errorlevel 8 (
  echo [خطأ] نسخ ملفات PostgreSQL فشل. شغّل CMD كـ Administrator وحاول تاني.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgsql\share\postgres.bki" (
  echo [خطأ] postgres.bki مش موجود في dist — النسخ ناقص.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgsql\bin\initdb.exe" (
  echo [خطأ] initdb.exe مش موجود في dist — النسخ ناقص.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)
rem قاعدة بيانات جاهزة: initdb بيتشغّل مرة واحدة هنا على جهاز البناء،
rem والعميل بينسخ المجلد الجاهز بدل ما يشغّل initdb على جهازه.
if exist "dist\AlGehanyTexDemo\pgdata_template" rmdir /s /q "dist\AlGehanyTexDemo\pgdata_template"
set PGSHARE=dist\AlGehanyTexDemo\pgsql\share
set INITDB_L=
if exist "%PGSHARE%\postgres.bki" set INITDB_L=-L "%PGSHARE%"
"dist\AlGehanyTexDemo\pgsql\bin\initdb.exe" -D "dist\AlGehanyTexDemo\pgdata_template" -U fabric -A trust -E UTF8 --locale=C %INITDB_L%
if errorlevel 1 (
  echo.
  echo [خطأ] initdb فشل على جهاز البناء — يعني ملفات pgsql نفسها فيها مشكلة.
  echo ابعت الرسالة اللي فوق، أو أعد فك ضغط PostgreSQL من جديد.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgdata_template\PG_VERSION" (
  echo [خطأ] قاعدة البيانات الجاهزة ماتعملتش.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)

echo demo > "dist\AlGehanyTexDemo\trial.flag"
rem لو البرنامج اتشغّل من مجلد البناء، بصمة التجربة بتتكتب جواه — لازم تتمسح قبل التسليم
del "dist\AlGehanyTexDemo\trial.dat" >nul 2>&1
del "dist\AlGehanyTexDemo\trial2.dat" >nul 2>&1
del "app\trial_build.py" >nul 2>&1
echo.
echo تم: dist\AlGehanyTexDemo  (مدة التجربة: %TRIAL_DAYS% يوم)
endlocal
