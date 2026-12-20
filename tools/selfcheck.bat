@echo off
REM Quick self check: ledger balance, stock, treasury (spec 8.4)
cd /d "%~dp0\.."
python -m app.services.selfcheck
pause
