"""إعادة تقييم المخزون (شاشة 31).

• بتغيّر تكلفة الكيلو للوط، والفرق بيتحسب على **الرصيد الحالي** (الكيلو الموجود في
  كل المخازن) — مفيش أي تغيير في الكميات.
• التكلفة الجديدة لازم تكون أكبر من صفر.
• محتاجة صلاحية الأسعار، وكل تعديل بيتسجل في سجل التدقيق.
• القيد: فرق موجب → مدين 1300 / دائن 5160، وفرق سالب بالعكس.
"""

from app import db
from app.errors import BusinessError, NotAllowed
from app.money import D, money, qty
from app.repos import docs
from app.services import accounting as acc
from app.services import audit, lock, perm

ACCT_REVALUATION = "5160"


def lots_for_revaluation(warehouse_id=None):
    """اللوطات اللي ليها رصيد حالي (اختياري: في مخزن معيّن) بتكلفتها الحالية."""
    sql = ("SELECT l.id, l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, "
           "l.cost_per_kg, COALESCE(sum(sb.kilos), 0) AS kilos "
           "FROM lots l JOIN products p ON p.id = l.product_id "
           "LEFT JOIN colors c ON c.id = l.color_id "
           "JOIN stock_balances sb ON sb.lot_id = l.id ")
    args = []
    if warehouse_id:
        sql += "WHERE sb.warehouse_id = %s "
        args.append(warehouse_id)
    sql += ("GROUP BY l.id, l.lot_no, p.name, c.name, l.cost_per_kg "
            "HAVING COALESCE(sum(sb.kilos), 0) > 0 ORDER BY l.lot_no")
    return db.query(sql, tuple(args))


def create(doc_date, warehouse_id, notes, lines):
    """lines: [{"lot_id": .., "new_cost": ..}] — بيتجاهل اللي تكلفته زي القديمة."""
    perm.require("stock_revaluation", "add")
    lock.check(doc_date)
    if not perm.can_see_prices():
        raise NotAllowed("إعادة التقييم محتاجة صلاحية «يشوف الأسعار».")
    if not lines:
        raise BusinessError("مفيش سطور — غيّر تكلفة لوط واحد على الأقل.")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "revaluations")
        cur.execute(
            "INSERT INTO revaluations(sys_no, doc_date, warehouse_id, notes) "
            "VALUES (%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, warehouse_id or None, notes or ""))
        doc_id = cur.fetchone()["id"]
        total = D(0)
        used = 0
        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE",
                        (ln.get("lot_id"),))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            new_cost = D(ln.get("new_cost"))
            if new_cost <= 0:
                raise BusinessError(
                    f"سطر {i} (لوط {lot['lot_no']}): التكلفة الجديدة لازم تكون "
                    "أكبر من صفر.")
            old_cost = D(lot["cost_per_kg"])
            cur.execute("SELECT COALESCE(sum(kilos), 0) AS k FROM stock_balances "
                        "WHERE lot_id = %s", (lot["id"],))
            kilos = D(cur.fetchone()["k"])
            if kilos <= 0:
                raise BusinessError(
                    f"سطر {i} (لوط {lot['lot_no']}): مفيش رصيد حالي في المخزن، "
                    "فمفيش حاجة تتقيّم.")
            if new_cost == old_cost:
                continue
            diff = money(kilos * (new_cost - old_cost))
            cur.execute(
                "INSERT INTO revaluation_lines(doc_id, lot_id, kilos, old_cost, "
                "new_cost, diff_value) VALUES (%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], kilos, old_cost, new_cost, diff))
            cur.execute("UPDATE lots SET cost_per_kg = %s WHERE id = %s",
                        (new_cost, lot["id"]))
            total += diff
            used += 1
        if used == 0:
            raise BusinessError("كل اللوطات اللي اخترتها تكلفتها زي ما هي — "
                                "مفيش حاجة تتقيّم.")
        cur.execute("UPDATE revaluations SET total_value = %s WHERE id = %s",
                    (total, doc_id))
        if total != 0:
            inv = acc.account(acc.INVENTORY)["id"]
            rev = acc.account(ACCT_REVALUATION)["id"]
            value = total if total > 0 else -total
            if total > 0:
                entry = [(inv, value, 0, "زيادة قيمة مخزون"),
                         (rev, 0, value, "فرق إعادة تقييم")]
            else:
                entry = [(rev, value, 0, "فرق إعادة تقييم"),
                         (inv, 0, value, "نقص قيمة مخزون")]
            acc.post_entry(cur, doc_date, f"إعادة تقييم مخزون {sys_no}", entry,
                           source_type="revaluations", source_id=doc_id)
        audit.record(cur, "create", "revaluations", doc_id, str(sys_no),
                     f"{used} لوط — الفرق {money(total)}")
    return {"sys_no": sys_no, "doc_id": doc_id, "value": total, "lines": used}


def documents(limit=200):
    return perm.hide_money(db.query(
        "SELECT r.id, r.sys_no, r.doc_date, COALESCE(w.name, 'كل المخازن') AS warehouse, "
        "r.notes, r.total_value, r.status, count(l.id) AS lines, "
        "COALESCE(sum(l.kilos), 0) AS kilos "
        "FROM revaluations r LEFT JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN revaluation_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, w.name ORDER BY r.id DESC LIMIT %s", (limit,)))


def lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, lt.lot_no, p.name AS product, l.kilos, l.old_cost, l.new_cost, "
        "l.diff_value FROM revaluation_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id WHERE l.doc_id = %s ORDER BY l.id",
        (doc_id,)))
