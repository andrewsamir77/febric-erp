"""العينات (§5.2): عينة لازم تطلع من لوط، بتتخصم كيلو/عدد، وتتقيّد تكلفة عينات 5300."""

from app import db
from app.errors import BusinessError
from app.money import D
from app.repos import docs, samples as repo
from app.services import audit, lock, entries, perm, stock
from app.services import stock_value as sv


def lots_for_sample(warehouse_id):
    return repo.lots_for_sample(warehouse_id)


def create_sample(doc_date, customer_id, warehouse_id, serial, notes, lines):
    perm.require("samples", "add")
    lock.check(doc_date)
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي العينة هتخرج منه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")
    for i, ln in enumerate(lines, 1):
        if not ln.get("lot_id"):
            raise BusinessError(f"سطر {i}: العينة لازم تطلع من لوط")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "samples")
        doc_id = repo.insert(cur, sys_no, serial, doc_date, customer_id, warehouse_id, notes)
        cost = D(0)
        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] not in ("ready", "dyed"):
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش منتج جاهز")
            if lot["status"] != "active":
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} ملغي")
            kilos = D(ln["kilos"])
            count = int(ln.get("count_tops") or 0)
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            stock.check_available(cur, lot["id"], warehouse_id, kilos, count, lot["lot_no"])
            stock.post(cur, "sample", doc_id, lot["id"], warehouse_id, -kilos, -count,
                       doc_line_id=lot["id"], doc_date=doc_date)
            repo.insert_line(cur, doc_id, lot["id"], kilos, count)
            cost += kilos * D(lot["cost_per_kg"])

        # تكلفة العينة = تغيّر قيمة اللوط المقرّبة من حركة المخزن نفسها
        cost = -sv.movement_value(cur, "sample", doc_id)
        customer_name = ""
        if customer_id:
            rows = db.query("SELECT name FROM customers WHERE id = %s", (customer_id,))
            customer_name = rows[0]["name"] if rows else ""
        entries.sample(cur, doc_id, doc_date, customer_id, cost, f"{sys_no}/{serial}",
                       customer_name)
        audit.record(cur, "create", "samples", doc_id, f"{sys_no}/{serial}",
                     f"{len(lines)} سطر — تكلفة {cost}")
    return {"sys_no": sys_no, "doc_id": doc_id, "cost": cost}


def sample_docs(limit=200):
    return repo.docs(limit)


def sample_lines(doc_id):
    return repo.lines(doc_id)
