@echo off
REM Database backup on Windows (needs pg_dump on PATH)
cd /d "%~dp0\.."
set STAMP=%date:~-4%%date:~3,2%%date:~0,2%-%time:~0,2%%time:~3,2%
set STAMP=%STAMP: =0%
if not exist backups mkdir backups
pgsql\bin\pg_dump.exe -h 127.0.0.1 -p 55433 -U fabric -d fabric_demo -f "backups\fabric_demo-%STAMP%.sql"
echo Backup written to backups\fabric_demo-%STAMP%.sql
pause
