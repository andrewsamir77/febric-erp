@echo off
REM فحص ذاتي سريع: توازن القيود، المخزون، الخزائن (spec 8.4)
cd /d "%~dp0\.."
python -m app.services.selfcheck
pause
