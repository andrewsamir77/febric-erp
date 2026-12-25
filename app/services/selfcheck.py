"""فحص ذاتي واحد (§8.4): التوازن، الحسابات التفصيلية، قيمة المخزون، الأرصدة السالبة،
وأرصدة الخزائن — بيطبع «سليم» أو المشاكل بالتفصيل."""

from decimal import Decimal

from app import db
from decimal import Decimal

from app.money import D, money
from app.services import accounting as acc


def _unbalanced_entries():
    return db.query(
        "SELECT e.id, e.entry_date, e.description, sum(l.debit) AS debit, "
        "sum(l.credit) AS credit FROM journal_entries e "
        "JOIN journal_lines l ON l.entry_id = e.id "
        "GROUP BY e.id, e.entry_date, e.description "
        "HAVING sum(l.debit) <> sum(l.credit) ORDER BY e.id")


def _parent_mismatch():
    """مجموع الحسابات التفصيلية لازم يساوي الحساب الرئيسي (لو اتحرك)."""
    rows = db.query(
        "SELECT a.parent_code AS parent, "
        "COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS children "
        "FROM accounts a JOIN journal_lines l ON l.account_id = a.id "
        "WHERE a.parent_code IS NOT NULL AND a.parent_code <> '' "
        "GROUP BY a.parent_code")
    bad = []
    for r in rows:
        parent_rows = db.query(
            "SELECT COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS own "
            "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
            "WHERE a.code = %s", (r["parent"],))
        own = D(parent_rows[0]["own"]) if parent_rows else D(0)
        if own != D(0) and own != D(r["children"]):
            bad.append({"parent": r["parent"], "own": own, "children": D(r["children"])})
    return bad


def _stock_value_diff():
    """قيمة المخزون في الحسابات (1300 + 1310) مقابل قيمة دفتر المخزون."""
    inventory = D(acc.account_balance(acc.INVENTORY)) + D(acc.account_balance(acc.RAW_AT_DYERS))
    # بنفس تقريب تقرير المخزون: ROUND لكل لوط في كل مخزن، مش تقريب واحد على
    # الإجمالي — وإلا الفحص الذاتي هيفرق قروش عن القيود اللي بتقرّب كده.
    ledger = db.query(
        "SELECT COALESCE(SUM(ROUND(b.kilos * COALESCE(l.cost_per_kg, 0), 2)), 0) AS ready "
        "FROM stock_balances b JOIN lots l ON l.id = b.lot_id")
    ready = D(ledger[0]["ready"]) if ledger else D(0)
    raw = db.query(
        "SELECT COALESCE(SUM(ROUND(l.kilos_available * COALESCE(l.cost_per_kg, 0), 2)), 0) "
        "AS raw FROM lots l WHERE l.stage = 'raw' AND l.status = 'active'")
    raw_value = D(raw[0]["raw"]) if raw else D(0)
    return {"accounts": inventory, "ledger": ready + raw_value,
            "diff": inventory - (ready + raw_value)}


def _negative_balances():
    return db.query(
        "SELECT l.lot_no, b.warehouse_id, b.kilos FROM stock_balances b "
        "JOIN lots l ON l.id = b.lot_id WHERE b.kilos < 0 ORDER BY b.kilos")


def _treasury_negative():
    """خزينة رصيدها سالب (دفع أكتر من اللي دخلها)."""
    rows = db.query(
        "SELECT a.code, a.name, "
        "COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS balance "
        "FROM accounts a JOIN journal_lines l ON l.account_id = a.id "
        "WHERE a.code LIKE '1100-%' OR a.code LIKE '1110-%' "
        "GROUP BY a.code, a.name HAVING COALESCE(SUM(l.debit), 0) "
        "- COALESCE(SUM(l.credit), 0) < 0")
    return rows


def run():
    """بيرجع (سليم؟، قايمة المشاكل)."""
    problems = []
    for r in _unbalanced_entries():
        problems.append(f"قيد غير متوازن رقم {r['id']} ({r['description']}): "
                        f"مدين {r['debit']} / دائن {r['credit']}")
    for r in _parent_mismatch():
        problems.append(f"الحساب الرئيسي {r['parent']} رصيده {r['own']} "
                        f"ومجموع التفصيلي {r['children']}")
    diff = _stock_value_diff()
    # فروق التقريب (تكلفة الكيلو 4 خانات × آلاف الكيلو) — مش خطأ لحد 5 قروش
    if abs(D(diff["diff"])) >= Decimal("0.05"):
        problems.append(f"قيمة المخزون في الحسابات {diff['accounts']} "
                        f"مختلفة عن دفتر المخزون {diff['ledger']}")
    for r in _negative_balances():
        problems.append(f"لوط {r['lot_no']} في مخزن {r['warehouse_id']} "
                        f"رصيده سالب ({r['kilos']})")
    for r in _treasury_negative():
        problems.append(f"خزينة {r['name']} رصيدها سالب ({r['balance']})")
    return (not problems, problems)


def report():
    """نص جاهز للطبع في الطرفية."""
    ok, problems = run()
    if ok:
        return "سليم — كل الفحوصات عدّت."
    lines = ["فيه مشاكل:"]
    lines += [f"  - {p}" for p in problems]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
