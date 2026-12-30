#!/usr/bin/env bash
# تشغيل كل الاختبارات على PostgreSQL حقيقي (§13.1).
# كل سويت بياخد قاعدة نظيفة، والنتيجة بتتجمع في الآخر.
#
# الاستخدام:
#   ./run_all_tests.sh                    # بيستخدم إعدادات PGHOST/PGPORT/PGUSER
#   PGPORT=5432 PGUSER=postgres ./run_all_tests.sh
set -uo pipefail

PGHOST="${PGHOST:-127.0.0.1}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-postgres}"
SUITES=(
  "test_arch.py:fabric_t"
  "test_biz.py:fabric_b"
  "test_perms.py:fabric_p"
  "test_prices.py:fabric_pr"
  "test_pricing.py:fabric_pc"
  "test_accounting.py:fabric_acc"
  "test_stock.py:fabric_st"
  "test_printing.py:fabric_prt"
  "test_labels.py:fabric_lab"
  "test_oversell_repeat.py:fabric_lab"
  "test_addition_multi_batch.py:fabric_lab"
  "test_dye_transfer_available.py:fabric_dt"
  "test_edit_return_race.py:fabric_err"
  "test_dye_update_twice.py:fabric_du"
  "test_dye_receipt_committed.py:fabric_drc"
  "test_cancel_unpriced_receipt_keeps_cost.py:fabric_cuc"
  "test_cancel_transfer_revaluation.py:fabric_ctr"
  "test_purchase_reprice_unpriced_receipt.py:fabric_prp"
  "test_purchase_reprice_after_revaluation.py:fabric_prv"
  "test_dye_reprice_after_revaluation.py:fabric_dpr"
  "test_customer_profits_filter.py:fabric_cpf"
  "test_cancel_transfer_after_revaluation_order.py:fabric_cto"
  "test_count_spin_arabic.py:fabric_csa"
  "test_opening_import_unknown_code.py:fabric_opn2"
  "test_opening_import_validation.py:fabric_opn3"
  "test_concurrent_accounts.py:fabric_conc"
  "test_cancel_extra_docs.py:fabric_cx"
  "test_import_stock_openings.py:fabric_imp"
  "test_cancel_order.py:fabric_ord"
  "test_cost_correction_scope.py:fabric_ccs"
  "test_opening_readd.py:fabric_opr"
  "test_cancel_closed_month_ui.py:fabric_cm"
  "test_random_sequences.py:fabric_rnd"
  "test_dye_update_cancelled_receipt.py:fabric_dcr"
  "test_cost_correction.py:fabric_cc"
  "test_adjustment.py:fabric_adj"
  "test_revaluation.py:fabric_rev"
  "test_small_ops.py:fabric_ops"
  "test_extra_reports.py:fabric_rep"
  "test_dye_basis.py:fabric_basis"
  "test_dye_partial.py:fabric_dp"
  "test_stock_screens.py:fabric_ss"
  "test_nav.py:fabric_nav"
  "test_two_flows.py:fabric_flows"
  "test_reports2.py:fabric_rep2"
  "test_reports3.py:fabric_rep3"
  "test_trial.py:fabric_trial"
  "test_planning.py:fabric_plan"
  "test_samples.py:fabric_sm"
  "test_cash.py:fabric_cash"
  "test_opening.py:fabric_op"
  "test_financials.py:fabric_fin"
  "test_embedded.py:fabric_emb"
  "test_splash.py:fabric_spl"
  "test_build_files.py:fabric_bf"
  "test_selfcheck.py:fabric_chk"
  "test_color_stage.py:fabric_cs"
  "test_return_value.py:fabric_rv"
  "test_sale_price.py:fabric_sp"
  "test_text_fit.py:fabric_tf"
  "test_routes.py:fabric_rt"
  "test_first_run.py:fabric_fr"
  "test_profit_split.py:fabric_pf"
  "test_quick_customer.py:fabric_qc"
  "test_layout.py:fabric_lay"
  "test_transfer_ui.py:fabric_tui"
  "test_search_combo.py:fabric_sc"
  "ui_smoke.py:fabric_ui"
  "test_atomicity.py:fabric_atom"
  "test_reverse.py:fabric_rev"
  "test_pricing_fixes.py:fabric_pfix"
  "test_dye_raw_value.py:fabric_drv"
  "test_pricing_queue_lot.py:fabric_pql"
  "test_sale_refuses_unpriced.py:fabric_sru"
  "test_statements_ledger.py:fabric_stl"
  "test_opening_dye_raw.py:fabric_odr"
  "test_edit_cancel_ui.py:fabric_ecu"
  "test_period_lock.py:fabric_lock"
  "test_pricing_sublots.py:fabric_sub"
  "test_moved_lot_lock.py:fabric_mv"
  "test_adjust_negative.py:fab_adj"
  "test_cancelled_return.py:fab_cr"
  "test_sale_treasury.py:fab_tr"
  "test_statement_cancelled.py:fab_sc"
  "test_profit_snapshot.py:fab_ps"
  "test_dye_basis_house.py:fab_db"
  "test_added_cost_split.py:fab_add"
  "test_returns_fixes.py:fab_ret"
  "test_raw_no_warehouse.py:fab_raw"
  "test_below_cost.py:fab_bc"
  "test_invoice_discount.py:fab_disc"
)

total_pass=0
total_fail=0
failed_suites=()

for pair in "${SUITES[@]}"; do
  file="${pair%%:*}"
  db="${pair##*:}"
  psql -q -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -c "DROP DATABASE IF EXISTS $db;" \
       -c "CREATE DATABASE $db ENCODING 'UTF8';" >/dev/null 2>&1
  cat > config.local.ini <<INI
[database]
host = $PGHOST
port = $PGPORT
name = $db
user = $PGUSER
password =
INI
  out=$(QT_QPA_PLATFORM=offscreen python3 "tests/$file" 2>&1)
  code=$?
  rm -f config.local.ini
  pass=$(echo "$out" | grep -c '^PASS')
  fail=$(echo "$out" | grep -c '^FAIL')
  # السويت اللي بيقع في النص (استثناء) كان بيتحسب ناجح — بنمسكه هنا
  if [ "$code" -ne 0 ] && [ "$fail" -eq 0 ]; then
    fail=1
    echo "FAIL $file وقع قبل ما يخلص (exit $code)"
    echo "$out" | grep -E 'Traceback|Error|error' | head -5
  fi
  total_pass=$((total_pass + pass))
  total_fail=$((total_fail + fail))
  printf '%-22s %3d نجح / %d فشل\n' "$file" "$pass" "$fail"
  if [ "$fail" -ne 0 ]; then
    failed_suites+=("$file")
    echo "$out" | grep -E '^FAIL' | head -5
  fi
done

echo "--------------------------------------------------"
echo "الإجمالي: $total_pass تأكيد ناجح، $total_fail فاشل"
if [ ${#failed_suites[@]} -ne 0 ]; then
  echo "سويتات فيها فشل: ${failed_suites[*]}"
  exit 1
fi
echo "كل الاختبارات خضراء."
