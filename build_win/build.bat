@echo off
REM Build the demo (Windows). Line endings must stay CRLF - cmd.exe breaks on LF.
REM
REM Trial length = TRIAL_DAYS below. To change it, edit that number,
REM or run:  build.bat 14
setlocal
cd /d "%~dp0.."

set TRIAL_DAYS=7
if not "%~1"=="" set TRIAL_DAYS=%~1

if not exist "build_win\pgsql\bin\initdb.exe" (
  echo [ERROR] Put the PostgreSQL files in build_win\pgsql first ^(needs bin\initdb.exe^)
  exit /b 1
)

rem Trial length is written into a python module that becomes pyc inside the exe.
> "app\trial_build.py" echo TRIAL_DAYS = %TRIAL_DAYS%
python -c "import importlib.util,sys;spec=importlib.util.spec_from_file_location('t','app/trial_build.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);ok=isinstance(m.TRIAL_DAYS,int) and m.TRIAL_DAYS>0;print('TRIAL_DAYS =',m.TRIAL_DAYS);sys.exit(0 if ok else 1)"
if errorlevel 1 (
  echo [ERROR] TRIAL_DAYS is not a positive number: %TRIAL_DAYS%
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

rem Copy PostgreSQL, then verify the important files really landed.
robocopy "build_win\pgsql" "dist\AlGehanyTexDemo\pgsql" /MIR /NFL /NDL /NJH /NJS /NP
if errorlevel 8 (
  echo [ERROR] Copying PostgreSQL failed. Run CMD as Administrator and try again.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgsql\share\postgres.bki" (
  echo [ERROR] postgres.bki missing in dist - the copy is incomplete.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgsql\bin\initdb.exe" (
  echo [ERROR] initdb.exe missing in dist - the copy is incomplete.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)

rem Ready-made database: initdb runs once here, on the build machine.
rem The client machine copies this folder instead of running initdb itself.
if exist "dist\AlGehanyTexDemo\pgdata_template" rmdir /s /q "dist\AlGehanyTexDemo\pgdata_template"
set PGSHARE=dist\AlGehanyTexDemo\pgsql\share
set INITDB_L=
if exist "%PGSHARE%\postgres.bki" set INITDB_L=-L "%PGSHARE%"
"dist\AlGehanyTexDemo\pgsql\bin\initdb.exe" -D "dist\AlGehanyTexDemo\pgdata_template" -U fabric -A trust -E UTF8 --locale=C %INITDB_L%
if errorlevel 1 (
  echo.
  echo [ERROR] initdb failed ON THIS BUILD MACHINE - the pgsql files themselves are bad.
  echo Send the message above, or extract the PostgreSQL zip again inside Windows.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)
if not exist "dist\AlGehanyTexDemo\pgdata_template\PG_VERSION" (
  echo [ERROR] pgdata_template was not created.
  del "app\trial_build.py" >nul 2>&1
  exit /b 1
)

echo demo > "dist\AlGehanyTexDemo\trial.flag"
rem If the built app was run from dist, a trial mark is written inside it.
rem That mark must not ship, or the client trial starts at the build date.
del "dist\AlGehanyTexDemo\trial.dat" >nul 2>&1
del "dist\AlGehanyTexDemo\trial2.dat" >nul 2>&1
del "app\trial_build.py" >nul 2>&1
echo.
echo Done: dist\AlGehanyTexDemo  (trial days: %TRIAL_DAYS%)
endlocal
