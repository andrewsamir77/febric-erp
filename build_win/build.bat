@echo off
REM Build the demo (Windows). This file must stay CRLF and ASCII only.
REM
REM Trial length = TRIAL_DAYS below. To change it, edit that number,
REM or run:  build.bat 14
REM
REM All paths below are absolute (%ROOT%, %DIST%) - initdb rejects relative -L.
setlocal
cd /d "%~dp0.."
set "ROOT=%CD%"
set "DIST=%ROOT%\dist\AlGehanyTexDemo"
set "PGSRC=%ROOT%\build_win\pgsql"

rem Every build starts from a clean dist folder: nothing left from a previous
rem run (trial.dat, logs, an old template) can end up in the shipped package.
if exist "%DIST%" rmdir /s /q "%DIST%"

set TRIAL_DAYS=7
if not "%~1"=="" set TRIAL_DAYS=%~1

if exist "%PGSRC%\bin\initdb.exe" goto :have_pgsql
echo.
echo [*] build_win\pgsql is missing - looking for an existing PostgreSQL on this PC...
python "%ROOT%\tools\find_pgsql.py"
if errorlevel 1 goto :no_pgsql
:have_pgsql
if not exist "%PGSRC%\bin\initdb.exe" goto :no_pgsql

rem Trial length is written into a python module that becomes pyc inside the exe.
> "%ROOT%\app\trial_build.py" echo TRIAL_DAYS = %TRIAL_DAYS%
>> "%ROOT%\app\trial_build.py" echo BUILD_ID = "b%RANDOM%-%RANDOM%"
python -c "import importlib.util,sys;spec=importlib.util.spec_from_file_location('t',r'%ROOT%\app\trial_build.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);ok=isinstance(m.TRIAL_DAYS,int) and m.TRIAL_DAYS>0;print('TRIAL_DAYS =',m.TRIAL_DAYS);sys.exit(0 if ok else 1)"
if errorlevel 1 goto :bad_days

if exist "%ROOT%\app\__pycache__" del /q "%ROOT%\app\__pycache__\trial_build*" >nul 2>&1

rem PyInstaller is called from a python helper: it finds an interpreter that has
rem PySide6 + psycopg2 + openpyxl + PyInstaller, instead of relying on PATH.
python "%ROOT%\tools\build_exe.py"
if errorlevel 1 goto :fail

rem /XD data: a PostgreSQL cluster folder must never ship. The app keeps its own
rem database under %LOCALAPPDATA% and the shipped template in pgdata_template.
robocopy "%PGSRC%" "%DIST%\pgsql" /MIR /XD "%PGSRC%\data" /NFL /NDL /NJH /NJS /NP
if errorlevel 8 goto :bad_copy
if not exist "%DIST%\pgsql\share\postgres.bki" goto :bad_copy
if not exist "%DIST%\pgsql\bin\initdb.exe" goto :bad_copy

rem Ready-made database: initdb runs once here, on the build machine.
rem The client machine copies this folder instead of running initdb itself.
python "%ROOT%\tools\make_template.py" --dist "%DIST%"
if errorlevel 1 goto :bad_template
if not exist "%DIST%\pgdata_template\PG_VERSION" goto :bad_template

rem Safety gate: the shipped folder must not contain a live cluster or trial state.
if exist "%DIST%\pgsql\data" goto :dirty
rem Version stamp in the shipped folder: which commit this build came from.
set "COMMIT=unknown"
for /f %%i in ('git rev-parse --short HEAD 2^>nul') do set "COMMIT=%%i"
> "%DIST%\VERSION.txt" echo AlGehanyTex demo build
>> "%DIST%\VERSION.txt" echo commit: %COMMIT%
>> "%DIST%\VERSION.txt" echo built: %DATE% %TIME%
>> "%DIST%\VERSION.txt" echo trial: %TRIAL_DAYS% days from the first run
echo demo > "%DIST%\trial.flag"
rem If the built app was run from dist, a trial mark is written inside it.
rem That mark must not ship, or the client trial starts at the build date.
del "%DIST%\trial.dat" >nul 2>&1
del "%DIST%\trial2.dat" >nul 2>&1
del "%ROOT%\app\trial_build.py" >nul 2>&1
echo.
echo Done: %DIST%
echo Trial days: %TRIAL_DAYS%
echo Ship the whole folder (or a zip of it). Do not ship trial.dat.
endlocal
exit /b 0

:no_pgsql
echo [ERROR] No usable PostgreSQL found.
echo         Searched Downloads, Desktop, Documents and this project folder for a
echo         pgsql folder with bin\initdb.exe and share\postgres.bki.
echo         Fix: extract the official PostgreSQL zip inside Windows and copy its
echo         pgsql folder to build_win\pgsql, then run build.bat again.
del "%ROOT%\app\trial_build.py" >nul 2>&1
endlocal
exit /b 1

:bad_days
echo [ERROR] TRIAL_DAYS is not a positive number: %TRIAL_DAYS%
del "%ROOT%\app\trial_build.py" >nul 2>&1
endlocal
exit /b 1

:fail
echo [ERROR] pyinstaller failed - see the messages above.
del "%ROOT%\app\trial_build.py" >nul 2>&1
endlocal
exit /b 1

:bad_copy
echo [ERROR] Copying PostgreSQL failed or files are missing in dist.
echo         Run CMD as Administrator and try again.
del "%ROOT%\app\trial_build.py" >nul 2>&1
endlocal
exit /b 1

:bad_template
echo.
echo [ERROR] The ready-made database (pgdata_template) was NOT created.
echo         Do not ship this build. Check the initdb messages above.
echo         If initdb says the files are damaged, extract the PostgreSQL zip
echo         again inside Windows and run build.bat again.
del "%ROOT%\app\trial_build.py" >nul 2>&1
endlocal
exit /b 1

:dirty
echo.
echo [ERROR] dist\AlGehanyTexDemo\pgsql\data exists - a PostgreSQL cluster would ship.
echo [ERROR] Delete build_win\pgsql\data and build again. Nothing was packaged.
rmdir /s /q "%DIST%\pgsql\data" >nul 2>&1
del "%ROOT%\app\trial_build.py" >nul 2>&1
endlocal
exit /b 1
