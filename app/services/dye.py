"""الاستلام من المصبغة (شاشة 10)."""

from decimal import Decimal

from app import db
from app.errors import BusinessError
from app.money import D, money
from app.repos import docs, dye as repo
from app.services import audit, perm, stock


def raw_lots_for_dyehouse(dyehouse_id):
    return repo.raw_lots(dyehouse_id)


def create_dye_receipt(doc_date, dyehouse_id, warehouse_id, serial, notes, lines):
    perm.require("dye_receipt", "add")
    if not dyehouse_id:
        raise BusinessError("اختار المصبغة")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي الشغل هيدخل فيه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "dye_receipts")
        doc_id = repo.insert(cur, sys_no, serial, doc_date, dyehouse_id, warehouse_id, notes)

        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] != "raw":
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش خام")
            if lot["dyehouse_id"] != dyehouse_id:
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} اتبعت لمصبغة تانية")
            if lot["received"]:
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} اتستلم قبل كده")
            if lot["cost_per_kg"] is None:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} سعره لسه ما اتحددش — "
                    "لازم تسعير أمر الشراء الأول علشان التكلفة تتحسب صح.")

            raw_k = D(ln["raw_kilos"])
            fin_k = D(ln["finished_kilos"])
            count = int(ln["count_tops"])
            dye_p = D(ln["dye_price"])
            pack_p = D(ln["pack_price"])
            if raw_k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو الخام لازم يكون أكبر من صفر")

            back = repo.returned_kilos(cur, lot["id"])
            base_k = D(lot["kilos"]) - D(back["k"])
            base_c = int(lot["count_tops"]) - int(back["c"])
            if raw_k > base_k:
                raise BusinessError(
                    f"سطر {i}: الكيلو الخام أكبر من اللي اتبعت للمصبغة "
                    f"({base_k} كيلو متبقي للوط {lot['lot_no']})")
            if count > base_c:
                raise BusinessError(
                    f"سطر {i}: العدد أكبر من اللي اتبعت للمصبغة "
                    f"({base_c} توب متبقي للوط {lot['lot_no']})")
            if fin_k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو النهائي لازم يكون أكبر من صفر")
            if count < 0 or dye_p < 0 or pack_p < 0:
                raise BusinessError(f"سطر {i}: الأرقام ما ينفعش تكون سالبة")

            raw_cost = base_k * D(lot["cost_per_kg"])
            total = raw_cost + raw_k * dye_p + D(count) * pack_p
            cost_per_kg = (total / fin_k).quantize(Decimal("0.0001"))

            repo.insert_line(cur, doc_id, lot["id"], raw_k, fin_k, count, dye_p, pack_p,
                             money(total), cost_per_kg)
            # الرصيد بيتحدّث من دفتر المخزون تحت (stock.post)، مش هنا،
            # علشان مايتحسبش مرتين
            cur.execute(
                "UPDATE lots SET stage = 'dyed', received = TRUE, warehouse_id = %s, "
                "cost_per_kg = %s, color_id = COALESCE(%s, color_id) WHERE id = %s",
                (warehouse_id, cost_per_kg, ln.get("color_id"), lot["id"]))
            stock.post(cur, "dye_receipt", doc_id, lot["id"], warehouse_id, fin_k, count,
                       doc_line_id=lot["id"])
        audit.record(cur, "create", "dye_receipts", doc_id, f"{sys_no}/{serial}",
                     f"{len(lines)} سطر")
    return {"sys_no": sys_no, "doc_id": doc_id}


def dye_docs(limit=200):
    return perm.hide_money(repo.docs(limit))


def dye_lines(doc_id):
    return perm.hide_money(repo.lines(doc_id))
