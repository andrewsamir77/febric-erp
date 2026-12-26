"""مستند «تصحيح تكلفة» (مراجعة 26 ديسمبر): بيعدّل تكلفة اللوط ويوزّع الفرق.

الجزء اللي لسه في المخزن بيتحمل على 1300، والجزء اللي اتباع على 5100 (تكلفة
المبيعات)، والفرق كله على 5160 فروق إعادة التقييم — من غير ما نلمس أي فاتورة.
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError
from app.money import D, money
from app.repos import docs
from app.services import accounting as acc
from app.services import audit, lock, perm


def _sold_kilos(cur, lot_id):
    """الكيلو اللي خرج من اللوط في بيع مرحّل وناقص اللي رجع بمرتجع عميل."""
    cur.execute(
        "WITH RECURSIVE tree AS ("
        "  SELECT id FROM lots WHERE id = %s"
        "  UNION ALL"
        "  SELECT l.id FROM lots l JOIN tree t ON l.parent_lot_id = t.id"
        ") SELECT COALESCE(-sum(s.kilos), 0) AS sold FROM tree t "
        "JOIN stock_ledger s ON s.lot_id = t.id "
        "WHERE s.doc_type IN ('sale', 'sales_invoices_reverse', 'return_customer')",
        (lot_id,))
    sold = D(cur.fetchone()["sold"])
    return sold if sold > 0 else Decimal("0")


def create(doc_date, reason, lines, notes=""):
    """lines: [{"lot_id": .., "new_cost": ..}] — التكلفة الجديدة لكل لوط."""
    perm.require("stock_revaluation", "add")
    lock.check(doc_date)
    reason = (reason or "").strip()
    if not reason:
        raise BusinessError("اكتب سبب تصحيح التكلفة.")
    if not lines:
        raise BusinessError("مفيش سطور — اختار لوط واحد على الأقل.")
    if not perm.can_see_prices():
        raise BusinessError("تصحيح التكلفة محتاج صلاحية «يشوف الأسعار».")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "cost_corrections")
        cur.execute(
            "INSERT INTO cost_corrections(sys_no, doc_date, reason, notes) "
            "VALUES (%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, reason, notes or ""))
        doc_id = cur.fetchone()["id"]
        total_inv = Decimal("0")
        total_cogs = Decimal("0")
        used = 0
        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln.get("lot_id"),))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            new_cost = D(ln.get("new_cost"))
            if new_cost <= 0:
                raise BusinessError(
                    f"سطر {i} (لوط {lot['lot_no']}): التكلفة الجديدة لازم تكون "
                    "أكبر من صفر.")
            old_cost = D(lot["cost_per_kg"])
            if new_cost == old_cost:
                continue
            cur.execute("SELECT COALESCE(sum(kilos), 0) AS k FROM stock_balances "
                        "WHERE lot_id = %s", (lot["id"],))
            kilos = D(cur.fetchone()["k"])
            if kilos <= 0:
                raise BusinessError(
                    f"سطر {i} (لوط {lot['lot_no']}): مفيش رصيد في المخزن، فمفيش "
                    "حاجة تتصحح.")
            sold = _sold_kilos(cur, lot["id"])
            if sold > kilos:
                sold = kilos
            inv_diff = money(kilos * (new_cost - old_cost))
            cogs_diff = money(sold * (new_cost - old_cost))
            if cogs_diff < 0 and D(acc.account_balance(acc.COGS)) + cogs_diff < 0:
                raise BusinessError(
                    f"سطر {i} (لوط {lot['lot_no']}): تخفيض تكلفة المباع أكتر من "
                    "تكلفة المبيعات المقيدة — الأرقام هتبقى سالبة. راجع التكلفة "
                    "الجديدة.")
            cur.execute(
                "INSERT INTO cost_correction_lines(doc_id, lot_id, old_cost, new_cost, "
                "kilos, sold_kilos, inv_diff, cogs_diff) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], old_cost, new_cost, kilos, sold, inv_diff,
                 cogs_diff))
            cur.execute("UPDATE lots SET cost_per_kg = %s WHERE id = %s",
                        (new_cost, lot["id"]))
            total_inv += inv_diff
            total_cogs += cogs_diff
            used += 1
        if used == 0:
            raise BusinessError("كل اللوطات اللي اخترتها تكلفتها زي ما هي — "
                                "مفيش حاجة تتصحح.")
        cur.execute("UPDATE cost_corrections SET total_inventory = %s, total_cogs = %s "
                    "WHERE id = %s", (total_inv, total_cogs, doc_id))
        total = money(total_inv + total_cogs)
        if total != 0:
            inv = acc.account(acc.INVENTORY)["id"]
            cogs = acc.account(acc.COGS)["id"]
            rev = acc.account("5160")["id"]
            entry = []
            if total_inv != 0:
                entry.append((inv, total_inv, 0, "فرق تكلفة المخزون")
                             if total_inv > 0 else
                             (inv, 0, -total_inv, "فرق تكلفة المخزون"))
            if total_cogs != 0:
                entry.append((cogs, total_cogs, 0, "فرق تكلفة المباع")
                             if total_cogs > 0 else
                             (cogs, 0, -total_cogs, "فرق تكلفة المباع"))
            if total > 0:
                entry.append((rev, 0, total, "فرق تصحيح تكلفة"))
            else:
                entry.append((rev, -total, 0, "فرق تصحيح تكلفة"))
            acc.post_entry(cur, doc_date, f"تصحيح تكلفة {sys_no} — {reason}",
                           entry, source_type="cost_corrections", source_id=doc_id)
        audit.record(cur, "create", "cost_corrections", doc_id, str(sys_no),
                     f"تصحيح تكلفة {used} لوط — {reason} — مخزون {money(total_inv)} "
                     f"ومبيعات {money(total_cogs)}")
    return {"doc_id": doc_id, "sys_no": sys_no, "inventory": total_inv,
            "cogs": total_cogs, "lines": used}


def documents(limit=200):
    return perm.hide_money(db.query(
        "SELECT c.id, c.sys_no, c.doc_date, c.reason, c.notes, c.status, "
        "c.total_inventory, c.total_cogs, count(l.id) AS lines "
        "FROM cost_corrections c LEFT JOIN cost_correction_lines l ON l.doc_id = c.id "
        "GROUP BY c.id ORDER BY c.id DESC LIMIT %s", (limit,)))


def lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, lt.lot_no, l.old_cost, l.new_cost, l.kilos, l.sold_kilos, "
        "l.inv_diff, l.cogs_diff FROM cost_correction_lines l "
        "JOIN lots lt ON lt.id = l.lot_id WHERE l.doc_id = %s ORDER BY l.id",
        (doc_id,)))


def restore_costs(cur, doc_id):
    """إلغاء المستند: تكلفة كل لوط بترجع زي ما كانت."""
    cur.execute("SELECT lot_id, old_cost FROM cost_correction_lines WHERE doc_id = %s",
                (doc_id,))
    for r in cur.fetchall():
        cur.execute("UPDATE lots SET cost_per_kg = %s WHERE id = %s",
                    (r["old_cost"], r["lot_id"]))
