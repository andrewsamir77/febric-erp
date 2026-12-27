@echo off
REM Run all tests on Windows (needs PostgreSQL running and config.ini set up)
cd /d "%~dp0"
set QT_QPA_PLATFORM=offscreen
for %%T in (test_arch test_biz test_perms test_prices test_pricing test_accounting test_stock test_printing test_labels test_yarn test_manufacturing test_shaping test_adjustment test_revaluation test_small_ops test_extra_reports test_dye_basis test_trial test_planning test_samples test_cash test_opening test_financials test_selfcheck test_build_files test_dye_receipt_committed test_cancel_unpriced_receipt_keeps_cost test_cancel_transfer_revaluation test_purchase_reprice_unpriced_receipt test_cancel_transfer_after_revaluation_order test_count_spin_arabic) do (
  echo === %%T ===
  python tests\%%T.py
)
echo === ui_smoke ===
python tests\ui_smoke.py
pause
