@echo off
REM تشغيل كل الاختبارات على ويندوز (محتاج PostgreSQL شغال وإعدادات config.ini)
cd /d "%~dp0"
set QT_QPA_PLATFORM=offscreen
for %%S in (test_arch: fabric_t test_biz: fabric_b) do echo
python tests\test_arch.py
python tests\test_biz.py
python tests\test_perms.py
python tests\test_prices.py
python tests\test_pricing.py
python tests\test_accounting.py
python tests\test_stock.py
python tests\test_printing.py
python tests\test_labels.py
python tests\test_samples.py
python tests\test_cash.py
python tests\test_opening.py
python tests\test_financials.py
python tests\test_selfcheck.py
python tests\ui_smoke.py
pause
