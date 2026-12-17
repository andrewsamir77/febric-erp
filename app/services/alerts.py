"""تنبيهات الشاشة الرئيسية (§7.6): أصناف قربت تخلص، شيكات مستحقة، بضاعة بدون سعر،
عملاء عدّوا حد الائتمان."""

from app import db
from app.services import cash, perm, settings


def low_stock():
    """أصناف عندها حد أدنى بالكيلو ورصيدها أقل منه."""
    rows = db.query(
        "SELECT p.id, p.name, p.min_kilos, "
        "COALESCE(SUM(b.kilos), 0) AS kilos FROM products p "
        "LEFT JOIN lots l ON l.product_id = p.id AND l.status = 'active' "
        "LEFT JOIN stock_balances b ON b.lot_id = l.id "
        "WHERE p.active AND p.min_kilos IS NOT NULL "
        "GROUP BY p.id, p.name, p.min_kilos "
        "HAVING COALESCE(SUM(b.kilos), 0) <= p.min_kilos ORDER BY p.name")
    return rows


def cheques_due():
    days = 3
    try:
        days = int(settings.get("cheque_alert_days") or 3)
    except Exception:
        days = 3
    return cash.cheques_due(days)


def unpriced():
    """مستندات مستنية تسعير (شراء جاهز/خام + استلام مصبغة)."""
    from app.services import dye, purchases
    rows = list(purchases.unpriced_docs("ready", 200))
    rows += list(purchases.unpriced_docs("raw", 200))
    rows += list(dye.unpriced_docs(200))
    return rows


def over_credit_limit():
    """عملاء رصيدهم المدين عدّى حد الائتمان."""
    if not perm.can_see_prices():
        return []
    return db.query(
        "SELECT c.id, c.name, c.credit_limit, "
        "COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS balance "
        "FROM customers c JOIN accounts a ON a.code = '1200-' || c.id "
        "LEFT JOIN journal_lines l ON l.account_id = a.id "
        "WHERE c.active AND c.credit_limit IS NOT NULL AND c.credit_limit > 0 "
        "GROUP BY c.id, c.name, c.credit_limit "
        "HAVING COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) > c.credit_limit "
        "ORDER BY c.name")


def all_alerts():
    """كل التنبيهات في شكل واحد للشاشة الرئيسية."""
    out = []
    for r in low_stock():
        out.append(("low_stock", f"الصنف {r['name']} قرب يخلص",
                    f"المتاح {r['kilos']} كيلو — الحد الأدنى {r['min_kilos']}", "stock_inquiry"))
    for r in cheques_due():
        out.append(("cheque", f"شيك مستحق {r['cheque_no']}",
                    f"الاستحقاق {r['due_on']} — المبلغ {r['amount']}", "cheques"))
    for r in unpriced():
        out.append(("unpriced", f"مستند مستني تسعير ({r.get('sys_no')})",
                    "لازم موظف التسعير يدخل السعر", "pricing_ready"))
    for r in over_credit_limit():
        out.append(("credit", f"العميل {r['name']} عدّى حد الائتمان",
                    f"الرصيد {r['balance']} — الحد {r['credit_limit']}", "customers"))
    return out
