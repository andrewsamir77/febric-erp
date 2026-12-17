"""القوائم المالية (§7.5): ميزان المراجعة، قائمة الدخل، الميزانية العمومية."""

from app import db
from app.money import D
from app.services import perm

# أنواع الحسابات في دليل الحسابات
ASSET, LIABILITY, EQUITY, REVENUE, EXPENSE = ("asset", "liability", "equity",
                                             "revenue", "expense")


def _require():
    perm.require("financials", "inquire")


def trial_balance(date_from=None, date_to=None):
    """ميزان المراجعة: مدين ودائن ورصيد لكل حساب تفصيلي اتحرك."""
    _require()
    where, args = [], []
    if date_from:
        where.append("e.entry_date >= %s")
        args.append(date_from)
    if date_to:
        where.append("e.entry_date <= %s")
        args.append(date_to)
    cond = ("WHERE " + " AND ".join(where)) if where else ""
    return perm.hide_money(db.query(
        "SELECT a.code, a.name, a.kind, "
        "COALESCE(SUM(l.debit), 0) AS debit, COALESCE(SUM(l.credit), 0) AS credit, "
        "COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS balance "
        "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
        "JOIN journal_entries e ON e.id = l.entry_id " + cond +
        " GROUP BY a.code, a.name, a.kind ORDER BY a.code", tuple(args)))


def income_statement(date_from, date_to):
    """قائمة الدخل: الإيرادات - المصروفات = صافي الربح."""
    _require()
    rows = db.query(
        "SELECT a.kind, COALESCE(SUM(l.debit), 0) AS debit, "
        "COALESCE(SUM(l.credit), 0) AS credit FROM journal_lines l "
        "JOIN accounts a ON a.id = l.account_id "
        "JOIN journal_entries e ON e.id = l.entry_id "
        "WHERE e.entry_date BETWEEN %s AND %s AND a.kind IN ('revenue', 'expense') "
        "GROUP BY a.kind", (date_from, date_to))
    totals = {r["kind"]: D(r["credit"]) - D(r["debit"]) for r in rows}
    revenue = totals.get(REVENUE, D(0))
    expense = -totals.get(EXPENSE, D(0))
    return {"revenue": revenue, "expense": expense, "profit": revenue - expense,
            "rows": perm.hide_money(_statement_rows(date_from, date_to))}


def _statement_rows(date_from, date_to):
    return db.query(
        "SELECT a.code, a.name, a.kind, "
        "COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS balance "
        "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
        "JOIN journal_entries e ON e.id = l.entry_id "
        "WHERE e.entry_date BETWEEN %s AND %s AND a.kind IN ('revenue', 'expense') "
        "GROUP BY a.code, a.name, a.kind ORDER BY a.code", (date_from, date_to))


def balance_sheet(as_of):
    """الميزانية العمومية: الأصول = الخصوم + حقوق الملكية + ربح الفترة."""
    _require()
    rows = db.query(
        "SELECT a.kind, COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS balance "
        "FROM journal_lines l JOIN accounts a ON a.id = l.account_id "
        "JOIN journal_entries e ON e.id = l.entry_id WHERE e.entry_date <= %s "
        "GROUP BY a.kind", (as_of,))
    got = {r["kind"]: D(r["balance"]) for r in rows}
    assets = got.get(ASSET, D(0))
    liabilities = -got.get(LIABILITY, D(0))
    equity = -got.get(EQUITY, D(0))
    revenue = -got.get(REVENUE, D(0))
    expense = got.get(EXPENSE, D(0))
    profit = revenue - expense
    return {"assets": assets, "liabilities": liabilities, "equity": equity,
            "profit": profit, "total_side": liabilities + equity + profit,
            "balanced": assets == liabilities + equity + profit}


def accounts_tree():
    """الحسابات بالترتيب مع أرصدتها الحالية (للعرض في شجرة)."""
    _require()
    return perm.hide_money(db.query(
        "SELECT a.code, a.name, a.kind, a.parent_code, a.is_group, "
        "COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS balance "
        "FROM accounts a LEFT JOIN journal_lines l ON l.account_id = a.id "
        "GROUP BY a.code, a.name, a.kind, a.parent_code, a.is_group "
        "ORDER BY a.code"))
