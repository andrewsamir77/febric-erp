@echo off
REM نسخة احتياطية لقاعدة البيانات على ويندوز (محتاج pg_dump في ال PATH)
cd /d "%~dp0\.."
set STAMP=%date:~-4%%date:~3,2%%date:~0,2%-%time:~0,2%%time:~3,2%
set STAMP=%STAMP: =0%
if not exist backups mkdir backups
pg_dump -h 127.0.0.1 -U postgres -d fabric -f "backups\fabric-%STAMP%.sql"
echo تم عمل النسخة في backups\fabric-%STAMP%.sql
pause
