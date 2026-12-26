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


PARTIES = ("dyehouse", "supplier", "treasury")


def _lot_family(cur, lot_id):
    """اللوط وكل الأجزاء اللي اتفصلت منه بتحويل مخازن ساري (نفس البضاعة).

    اللوطات اللي طلعت من استلام مصبغة تاني ليها تكلفتها ومش داخلة هنا.
    """
    cur.execute(
        "WITH RECURSIVE tree(id) AS ("
        "  SELECT %s::int "
        "  UNION "
        "  SELECT tl.new_lot_id FROM tree "
        "  JOIN transfer_lines tl ON tl.lot_id = tree.id AND tl.new_lot_id <> tl.lot_id "
        "  JOIN transfers t ON t.id = tl.doc_id AND t.status <> 'cancelled'"
        ") SELECT l.* FROM tree JOIN lots l ON l.id = tree.id "
        "ORDER BY l.id FOR UPDATE OF l", (lot_id,))
    return cur.fetchall()


def _stock_and_sold(cur, lot_id):
    """(الرصيد الحالي، صافي المباع): المرتجعات والإلغاءات محسوبة، ومن غير سقف."""
    cur.execute("SELECT COALESCE(sum(kilos), 0) AS k FROM stock_balances "
                "WHERE lot_id = %s", (lot_id,))
    stock_kilos = D(cur.fetchone()["k"])
    cur.execute(
        "SELECT COALESCE(-sum(kilos), 0) AS k FROM stock_ledger WHERE lot_id = %s "
        "AND doc_type IN ('sale', 'sales_invoices_reverse', 'return_customer', "
        "'returns_customer_reverse')", (lot_id,))
    return stock_kilos, D(cur.fetchone()["k"])


def lots_for_correction(warehouse_id=None):
    """اللوطات الجاهزة اللي ليها رصيد أو مبيعات (المباع كله كمان)."""
    sql = ("SELECT l.id, l.lot_no, p.name AS product, c.name AS color, l.cost_per_kg, "
           "COALESCE((SELECT sum(sb.kilos) FROM stock_balances sb "
           "WHERE sb.lot_id = l.id), 0) AS kilos "
           "FROM lots l JOIN products p ON p.id = l.product_id "
           "LEFT JOIN colors c ON c.id = l.color_id "
           "WHERE l.status = 'active' AND l.stage <> 'raw' "
           "AND EXISTS (SELECT 1 FROM stock_ledger s WHERE s.lot_id = l.id ")
    args = []
    if warehouse_id:
        sql += "AND s.warehouse_id = %s "
        args.append(warehouse_id)
    sql += ") ORDER BY l.lot_no"
    return db.query(sql, tuple(args))


def create(doc_date, reason, lines, notes="", party_type=None, party_id=None):
    """lines: [{"lot_id": .., "new_cost": ..}] — التكلفة الجديدة لكل لوط.

    party_type/party_id: الطرف اللي الفرق عليه (مصبغة/مورد/خزينة). فاضي = 5160.
    """
    perm.require("stock_revaluation", "add")
    lock.check(doc_date)
    reason = (reason or "").strip()
    if not reason:
        raise BusinessError("اكتب سبب تصحيح التكلفة.")
    if not lines:
        raise BusinessError("مفيش سطور — اختار لوط واحد على الأقل.")
    if not perm.can_see_prices():
        raise BusinessError("تصحيح التكلفة محتاج صلاحية «يشوف الأسعار».")
    if party_type and (party_type not in PARTIES or not party_id):
        raise BusinessError("اختار الطرف المقابل: مصبغة أو مورد أو خزينة.")
    party_id = party_id if party_type else None

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "cost_corrections")
        cur.execute(
            "INSERT INTO cost_corrections(sys_no, doc_date, reason, notes, "
            "party_type, party_id) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, reason, notes or "", party_type, party_id))
        doc_id = cur.fetchone()["id"]
        total_inv = Decimal("0")
        total_cogs = Decimal("0")
        used = 0
        for i, ln in enumerate(lines, 1):
            new_cost = D(ln.get("new_cost"))
            family = _lot_family(cur, ln.get("lot_id"))
            if not family:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            root = next(x for x in family if x["id"] == ln.get("lot_id"))
            if root["stage"] == "raw":
                raise BusinessError(
                    f"سطر {i} (لوط {root['lot_no']}): تصحيح التكلفة للمخزون الجاهز "
                    "بس — الخام صحّحه من أمر الشراء.")
            if new_cost <= 0:
                raise BusinessError(
                    f"سطر {i} (لوط {root['lot_no']}): التكلفة الجديدة لازم تكون "
                    "أكبر من صفر.")
            quantities = [(lot, *_stock_and_sold(cur, lot["id"])) for lot in family]
            if all(k == 0 and sold == 0 for _lot, k, sold in quantities):
                if D(root["cost_per_kg"]) == new_cost:
                    continue
                raise BusinessError(
                    f"سطر {i} (لوط {root['lot_no']}): مفيش رصيد ولا مبيعات تتصحح.")
            for lot, kilos, sold in quantities:
                old_cost = D(lot["cost_per_kg"])
                if new_cost == old_cost:
                    continue
                inv_diff = money(kilos * (new_cost - old_cost))
                cogs_diff = money(sold * (new_cost - old_cost))
                cur.execute(
                    "INSERT INTO cost_correction_lines(doc_id, lot_id, old_cost, "
                    "new_cost, kilos, sold_kilos, inv_diff, cogs_diff) "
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
        if total_cogs < 0 and D(acc.account_balance(acc.COGS)) + total_cogs < 0:
            raise BusinessError(
                "تخفيض تكلفة المباع أكتر من تكلفة المبيعات المقيدة — راجع التكلفة "
                "الجديدة.")
        cur.execute("UPDATE cost_corrections SET total_inventory = %s, total_cogs = %s "
                    "WHERE id = %s", (total_inv, total_cogs, doc_id))
        total = money(total_inv + total_cogs)
        entry = []
        for account_code, value, text in ((acc.INVENTORY, total_inv, "فرق تكلفة المخزون"),
                                          (acc.COGS, total_cogs, "فرق تكلفة المباع")):
            if value != 0:
                account_id = acc.account(account_code)["id"]
                entry.append((account_id, value, 0, text) if value > 0
                             else (account_id, 0, -value, text))
        if total != 0:
            other = (acc.party_account(cur, party_type, party_id) if party_type
                     else acc.account("5160")["id"])
            entry.append((other, 0, total, "فرق تصحيح تكلفة") if total > 0
                         else (other, -total, 0, "فرق تصحيح تكلفة"))
        if entry:
            acc.post_entry(cur, doc_date, f"تصحيح تكلفة {sys_no} — {reason}",
                           entry, source_type="cost_corrections", source_id=doc_id)
        audit.record(cur, "create", "cost_corrections", doc_id, str(sys_no),
                     f"تصحيح تكلفة {used} لوط — {reason} — مخزون {money(total_inv)} "
                     f"ومبيعات {money(total_cogs)}")
    return {"doc_id": doc_id, "sys_no": sys_no, "inventory": total_inv,
            "cogs": total_cogs, "lines": used}


def with_transferred_parts(cur, lot_ids):
    """اللوطات دي ومعاها كل جزء اتفصل منها بتحويل مخازن ساري."""
    found = set()
    for lot_id in lot_ids:
        found.update(row["id"] for row in _lot_family(cur, lot_id))
    return list(found)


def refuse_if_corrected_after(cur, lot_ids, since):
    """إعادة كتابة تكلفة قديمة بعد تصحيح ساري بتكسر مطابقة المخزون."""
    cur.execute(
        "SELECT c.sys_no, c.doc_date FROM cost_corrections c "
        "JOIN cost_correction_lines l ON l.doc_id = c.id "
        "WHERE l.lot_id = ANY(%s) AND c.status <> 'cancelled' AND c.created_at > %s "
        "ORDER BY c.created_at LIMIT 1", (with_transferred_parts(cur, lot_ids), since))
    found = cur.fetchone()
    if found:
        raise BusinessError(
            f"اللوط ده اتعمله تصحيح تكلفة رقم {found['sys_no']} بتاريخ "
            f"{found['doc_date']} — الغي التصحيح الأول، وبعدها اعمل التعديل.")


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
