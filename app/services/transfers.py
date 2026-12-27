"""التحويل بين المخازن (15) والتحويل بين المصابغ (16)."""

from app import db
from app.errors import BusinessError
from app.money import D
from app.repos import docs, dye as dye_repo, transfers as repo
from app.services import lock, audit, lock, perm, stock


def lots_in_warehouse(warehouse_id):
    return repo.lots_in_warehouse(warehouse_id)


def create_warehouse_transfer(doc_date, from_wh, to_wh, serial, notes, lines):
    perm.require("transfer_wh", "add")
    lock.check(doc_date)
    if not from_wh or not to_wh:
        raise BusinessError("اختار المخزن اللي منه واللي إليه")
    if from_wh == to_wh:
        raise BusinessError("المخزن اللي منه واللي إليه واحد")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "transfers")
        doc_id = repo.insert(cur, sys_no, serial, doc_date, from_wh, to_wh, notes)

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
            count = int(ln["count_tops"])
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            avail_k, avail_c = stock.check_available(cur, lot["id"], from_wh, kilos, count,
                                                     lot["lot_no"])

            elsewhere = [w for w in stock.warehouses_of_lot(cur, lot["id"]) if w != from_wh]
            if kilos == avail_k and count == avail_c and not elsewhere:
                # اللوط كله بيتنقل بنفس رقمه: حركة خارج وداخل في الدفتر
                stock.post(cur, "transfer_out", doc_id, lot["id"], from_wh, -kilos, -count,
                           doc_line_id=lot["id"], doc_date=doc_date)
                stock.post(cur, "transfer_in", doc_id, lot["id"], to_wh, kilos, count,
                           doc_line_id=lot["id"], doc_date=doc_date)
                repo.set_lot_warehouse(cur, lot["id"], to_wh)
                new_lot_id = lot["id"]
            else:
                n = repo.sublot_count(cur, lot["id"]) + 1
                new_no = f"{lot['lot_no']}#{n}"
                new_lot_id = repo.insert_sublot(
                    cur, new_no, lot["product_id"], lot["color_id"], lot["stage"],
                    lot["supplier_id"], lot["dyehouse_id"], to_wh, kilos, count,
                    lot["cost_per_kg"], lot["received"], lot["id"],
                    lot.get("sale_price"))
                stock.post(cur, "transfer_in", doc_id, new_lot_id, to_wh, kilos, count,
                           doc_line_id=new_lot_id, doc_date=doc_date)
                stock.post(cur, "transfer_out", doc_id, lot["id"], from_wh, -kilos, -count,
                           doc_line_id=new_lot_id, doc_date=doc_date)

            repo.insert_line(cur, doc_id, lot["id"], new_lot_id, kilos, count)
        audit.record(cur, "create", "transfers", doc_id, f"{sys_no}/{serial}",
                     f"{len(lines)} سطر — من {from_wh} إلى {to_wh}")
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= 16: تحويل بين المصابغ =================
def raw_lots_at_dyehouse(dyehouse_id):
    return repo.raw_lots_at_dyehouse(dyehouse_id)


def create_dye_transfer(doc_date, from_dh, to_dh, serial, notes, lines):
    perm.require("transfer_dye", "add")
    lock.check(doc_date)
    if not from_dh or not to_dh:
        raise BusinessError("اختار المصبغة اللي منها واللي إليها")
    if from_dh == to_dh:
        raise BusinessError("المصبغة اللي منها واللي إليها واحدة")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "dye_transfers")
        doc_id = repo.insert_dye_transfer(cur, sys_no, serial, doc_date, from_dh, to_dh, notes)

        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] != "raw" or lot["received"]:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} اتصبغ واتستلم، مينفعش يتحول")
            if lot["dyehouse_id"] != from_dh:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} مش عند المصبغة اللي منها")
            # الكيلو اللي على إذن استلام ساري (مسعّر أو لأ) محسوب مستهلك،
            # فما ينفعش يتحول لمصبغة تانية.
            hold = dye_repo.open_commitment(cur, lot["id"])
            avail_k = D(lot["kilos"]) - D(hold["k"])
            avail_c = int(lot["count_tops"]) - int(hold["c"])
            want = D(ln.get("kilos") or avail_k)
            want_c = int(ln.get("count_tops") if ln.get("count_tops") is not None
                         else avail_c)
            if want <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            if want > avail_k:
                held = dye_repo.commitment_label(hold)
                if held and D(hold["k"]) > 0:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} عليه إذن استلام {held} لسه "
                        f"ما اتسعرش — الكيلو ده محسوب مستهلك. المتاح للتحويل "
                        f"{avail_k} كيلو. سعّر الإذن {held} أو الغيه الأول.")
                raise BusinessError(
                    f"سطر {i}: الكيلو المطلوب أكبر من اللي عند المصبغة "
                    f"({avail_k} كيلو في اللوط {lot['lot_no']})")
            if want_c > avail_c:
                held = dye_repo.commitment_label(hold)
                if held and int(hold["c"]) > 0:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} عليه إذن استلام {held} لسه "
                        f"ما اتسعرش — عدد الأتواب ده محسوب مستهلك. المتاح "
                        f"{avail_c} توب.")
                raise BusinessError(
                    f"سطر {i}: عدد الأتواب المطلوب أكبر من اللي عند المصبغة "
                    f"({avail_c} توب في اللوط {lot['lot_no']})")
            if want == avail_k and want_c == avail_c:
                # اللوط كله بيتنقل بنفس رقمه
                repo.set_lot_dyehouse(cur, lot["id"], to_dh)
                repo.insert_dye_transfer_line(cur, doc_id, lot["id"], lot["kilos"],
                                              lot["count_tops"])
            else:
                # جزء من اللوط: لوط فرعي عند الجهة الجديدة، والباقي مكانه
                n = repo.sublot_count(cur, lot["id"]) + 1
                new_no = f"{lot['lot_no']}#{n}"
                new_id = repo.insert_sublot(
                    cur, new_no, lot["product_id"], lot["color_id"], lot["stage"],
                    lot["supplier_id"], to_dh, lot["warehouse_id"], want, want_c,
                    lot["cost_per_kg"], lot["received"], lot["id"],
                    lot.get("sale_price"))
                # مخزون الخام عند المصبغة بيتقاس بالكيلو والأتواب على اللوط نفسه
                # (مش رصيد مخزن)، فما ينفعش ننقّص kilos_available هنا — كانت
                # بتنزل تحت الصفر مع أول تحويل جزئي.
                cur.execute("UPDATE lots SET kilos = kilos - %s, "
                            "count_tops = count_tops - %s WHERE id = %s",
                            (want, want_c, lot["id"]))
                repo.insert_dye_transfer_line(cur, doc_id, new_id, want, want_c,
                                             parent_lot_id=lot["id"])
        audit.record(cur, "create", "dye_transfers", doc_id, f"{sys_no}/{serial}",
                     f"{len(lines)} سطر")
    return {"sys_no": sys_no, "doc_id": doc_id}


def transfer_docs(limit=200):
    return perm.hide_money(repo.docs(limit))


def transfer_lines(doc_id):
    return perm.hide_money(repo.lines(doc_id))


def dye_transfer_docs(limit=200):
    return perm.hide_money(repo.dye_docs(limit))


def dye_transfer_lines(doc_id):
    return perm.hide_money(repo.dye_lines(doc_id))


def dye_transfers_for(dyehouse_id):
    return repo.dye_transfers_for(dyehouse_id)
