"""وحدة التصنيع (شاشات 23 → 26): أمر تصنيع، استلام قماش، تسعير، مرتجع للمصنع.

• أمر التصنيع: الخام أو الخيوط بتخرج من المخزن لعهدة مصنع النسيج **بقيد تحويل**
  مدين 1330 خيوط وخام تحت التصنيع / دائن 1310 خام عند المصابغ + 1320 مخزون الخيوط.
• الاستلام: اللوط الجديد بيتولد هنا (لوط لكل لون)، والهالك = المدخل − الناتج
  وبيتحمل على تكلفة الناتج:
  تكلفة الكيلو = (قيمة المدخل + أجرة التصنيع × أساس الأجرة) ÷ كيلو الناتج
  والقيد: مدين 1300 مخزون جاهز / دائن 1330 (قيمة المدخل) + دائن 2130 (أجرة التصنيع).
• الاستلام غير المسعّر ما بيدخلش المخزن، وبيظهر بس في شاشة تسعير التصنيع.
• الإقفال الناقص أو الإلغاء بيرجّع العهدة الباقية للمخزن ويعكس قيد التحويل بالكامل.
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError, NotAllowed, StockError
from app.money import D, money, qty
from app.repos import docs
from app.services import accounting as acc
from app.services import audit, context, lock, perm, stock

ACCT_UNDER_MFG = "1330"     # خيوط وخام تحت التصنيع
ACCT_YARN = "1320"          # مخزون الخيوط
ACCT_RAW = "1310"           # خام عند المصابغ
ACCT_FACTORY = "2130"       # جهات التصنيع (مستحقات)


# ================= مساعدات =================
def _factory(cur, factory_id):
    cur.execute("SELECT id, name, kind, active FROM factories WHERE id = %s",
                (factory_id,))
    row = cur.fetchone()
    if row is None:
        raise BusinessError("جهة التصنيع مش موجودة.")
    if not row["active"]:
        raise BusinessError(f"جهة التصنيع {row['name']} موقوفة — مش ينفع في مستند جديد.")
    return row


def _yarn_cost(yarn_id):
    """متوسط تكلفة كيلو الخيط من الوارد المسعّر."""
    rows = db.query(
        "SELECT COALESCE(SUM(kilos * price), 0) AS value, COALESCE(SUM(kilos), 0) AS kilos "
        "FROM yarn_purchase_lines WHERE yarn_id = %s AND price IS NOT NULL", (yarn_id,))
    kilos = D(rows[0]["kilos"])
    if not kilos:
        return None
    return (D(rows[0]["value"]) / kilos).quantize(Decimal("0.0001"))


def _yarn_balance(cur, yarn_id, place_type, place_id):
    cur.execute(
        "INSERT INTO yarn_balances(yarn_id, place_type, place_id, kilos, cones) "
        "VALUES (%s,%s,%s,0,0) ON CONFLICT (yarn_id, place_type, place_id) DO NOTHING",
        (yarn_id, place_type, place_id))
    cur.execute(
        "SELECT kilos, cones FROM yarn_balances WHERE yarn_id = %s AND place_type = %s "
        "AND place_id = %s FOR UPDATE", (yarn_id, place_type, place_id))
    return cur.fetchone()


def _yarn_move(cur, yarn_id, place_type, place_id, kilos, cones):
    cur.execute(
        "INSERT INTO yarn_balances(yarn_id, place_type, place_id, kilos, cones) "
        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (yarn_id, place_type, place_id) DO UPDATE "
        "SET kilos = yarn_balances.kilos + EXCLUDED.kilos, "
        "cones = yarn_balances.cones + EXCLUDED.cones",
        (yarn_id, place_type, place_id, kilos, cones))


def _check_single_factory(cur, yarn_id, factory_id, name):
    cur.execute(
        "SELECT f.name, b.kilos FROM yarn_balances b JOIN factories f ON f.id = b.place_id "
        "WHERE b.place_type = 'factory' AND b.yarn_id = %s AND b.place_id <> %s "
        "AND b.kilos > 0 LIMIT 1", (yarn_id, factory_id))
    row = cur.fetchone()
    if row:
        raise BusinessError(
            f"الخيط {name} مصروف بالفعل لجهة التصنيع {row['name']} ({row['kilos']} كيلو) "
            "— لازم يرجع المخزن الأول.")


def _yarn_name(cur, yarn_id):
    cur.execute("SELECT name, active FROM yarns WHERE id = %s", (yarn_id,))
    row = cur.fetchone()
    if row is None:
        raise BusinessError("الخيط مش موجود.")
    if not row["active"]:
        raise BusinessError(f"الخيط {row['name']} موقوف — مش ينفع في مستند جديد.")
    return row["name"]


def input_cost(input_type, ref_id):
    """تكلفة كيلو المدخل قبل الحفظ (للعرض في الشاشة لصاحب صلاحية الأسعار)."""
    if not ref_id:
        return None
    if input_type == "raw":
        rows = db.query("SELECT cost_per_kg FROM lots WHERE id = %s", (ref_id,))
        return D(rows[0]["cost_per_kg"]) if rows else None
    return _yarn_cost(ref_id)


def weaving_factories():
    """مصانع النسيج الفعّالة (اللي ينفع يتبعت لها أمر تصنيع)."""
    return db.query("SELECT id, name FROM factories WHERE active AND kind = 'weaving' "
                    "ORDER BY name")


def lots_in_warehouse(warehouse_id):
    """اللوطات اللي ليها رصيد في المخزن — مدخلات أمر التصنيع والمرتجع."""
    if not warehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, p.name AS product, sb.kilos, sb.count_tops "
        "FROM lots l JOIN stock_balances sb ON sb.lot_id = l.id "
        "JOIN products p ON p.id = l.product_id "
        "WHERE sb.warehouse_id = %s AND sb.kilos > 0 ORDER BY l.lot_no",
        (warehouse_id,))


def open_orders(factory_id=None):
    """أوامر التصنيع المفتوحة اللي لسه عليها عهدة عند المصنع."""
    sql = ("SELECT o.id, o.sys_no, f.name AS factory, "
           "COALESCE((SELECT sum(c.kilos) FROM mfg_custody c WHERE c.order_id = o.id), 0)"
           " AS custody FROM manufacturing_orders o "
           "JOIN factories f ON f.id = o.factory_id WHERE o.status = 'posted'")
    args = []
    if factory_id:
        sql += " AND o.factory_id = %s"
        args.append(factory_id)
    sql += " ORDER BY o.id DESC"
    return [r for r in db.query(sql, tuple(args)) if D(r["custody"]) > 0]


# ================= أمر تصنيع (شاشة 23) =================
def create_order(doc_date, factory_id, warehouse_id, notes, lines):
    perm.require("mfg_order", "add")
    lock.check(doc_date)
    if not factory_id:
        raise BusinessError("اختار مصنع النسيج.")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي هتخرج منه.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")

    with db.transaction() as cur:
        factory = _factory(cur, factory_id)
        if factory["kind"] != "weaving":
            raise BusinessError(
                f"{factory['name']} مش مصنع نسيج (نوعه {factory['kind']}).")
        sys_no = docs.next_sys_no(cur, "mfg_orders")
        cur.execute(
            "INSERT INTO manufacturing_orders(sys_no, doc_date, factory_id, warehouse_id, "
            "notes) VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, factory_id, warehouse_id, notes or ""))
        order_id = cur.fetchone()["id"]
        raw_value = D(0)
        yarn_value = D(0)

        for i, ln in enumerate(lines, 1):
            kilos = D(ln.get("kilos") or 0)
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
            if ln.get("input_type") == "raw":
                cur.execute("SELECT * FROM lots WHERE id = %s", (ln.get("lot_id"),))
                lot = cur.fetchone()
                if lot is None:
                    raise BusinessError(f"سطر {i}: اللوط مش موجود.")
                if lot["stage"] == "raw" and lot["dyehouse_id"]:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} عند مصبغة — لازم يكون في مخزن.")
                count = int(ln.get("count_tops") or 0)
                stock.check_available(cur, lot["id"], warehouse_id, kilos, count,
                                      lot["lot_no"])
                cost = D(lot["cost_per_kg"])
                if cost <= 0:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} تكلفته لسه صفر — سعّره الأول.")
                value = money(kilos * cost)
                cur.execute(
                    "INSERT INTO manufacturing_order_lines(doc_id, input_type, lot_id, "
                    "kilos, count_tops, cost_per_kg, value) "
                    "VALUES (%s,'raw',%s,%s,%s,%s,%s) RETURNING id",
                    (order_id, lot["id"], kilos, count, cost, value))
                line_id = cur.fetchone()["id"]
                stock.post(cur, "mfg_order", order_id, lot["id"], warehouse_id, -kilos,
                           -count, doc_line_id=line_id, note=f"أمر تصنيع {sys_no}")
                cur.execute(
                    "INSERT INTO mfg_custody(order_id, line_id, factory_id, input_type, "
                    "lot_id, kilos, count_tops, cost_per_kg) "
                    "VALUES (%s,%s,%s,'raw',%s,%s,%s,%s)",
                    (order_id, line_id, factory_id, lot["id"], kilos, count, cost))
                raw_value += value
            elif ln.get("input_type") == "yarn":
                name = _yarn_name(cur, ln.get("yarn_id"))
                bal = _yarn_balance(cur, ln["yarn_id"], "warehouse", warehouse_id)
                cones = int(ln.get("cones") or 0)
                if kilos > D(bal["kilos"]):
                    raise BusinessError(
                        f"سطر {i}: الكمية المطلوبة أكبر من المتاح من الخيط {name} "
                        f"(المتاح {qty(bal['kilos'])} كيلو).")
                if cones > int(bal["cones"]):
                    raise BusinessError(
                        f"سطر {i}: عدد الكونات المطلوب أكبر من المتاح من الخيط {name} "
                        f"(المتاح {bal['cones']}).")
                _check_single_factory(cur, ln["yarn_id"], factory_id, name)
                cost = _yarn_cost(ln["yarn_id"])
                if cost is None:
                    raise BusinessError(
                        f"سطر {i}: الخيط {name} لسه ما اتسعرش — سعّره الأول.")
                value = money(kilos * cost)
                cur.execute(
                    "INSERT INTO manufacturing_order_lines(doc_id, input_type, yarn_id, "
                    "kilos, cones, cost_per_kg, value) "
                    "VALUES (%s,'yarn',%s,%s,%s,%s,%s) RETURNING id",
                    (order_id, ln["yarn_id"], kilos, cones, cost, value))
                line_id = cur.fetchone()["id"]
                _yarn_move(cur, ln["yarn_id"], "warehouse", warehouse_id, -kilos, -cones)
                _yarn_move(cur, ln["yarn_id"], "factory", factory_id, kilos, cones)
                cur.execute(
                    "INSERT INTO mfg_custody(order_id, line_id, factory_id, input_type, "
                    "yarn_id, kilos, cones, cost_per_kg) "
                    "VALUES (%s,%s,%s,'yarn',%s,%s,%s,%s)",
                    (order_id, line_id, factory_id, ln["yarn_id"], kilos, cones, cost))
                yarn_value += value
            else:
                raise BusinessError(f"سطر {i}: نوع المدخل لازم يكون خام أو خيوط.")

        # قيد التحويل: 1330 ← 1310 + 1320
        if raw_value + yarn_value > 0:
            lines_entry = [(acc.account(ACCT_UNDER_MFG)["id"], raw_value + yarn_value, 0,
                            "مدخلات تحت التصنيع")]
            if raw_value:
                lines_entry.append((acc.account(ACCT_RAW)["id"], 0, raw_value,
                                    "خام خارج للتصنيع"))
            if yarn_value:
                lines_entry.append((acc.account(ACCT_YARN)["id"], 0, yarn_value,
                                    "خيوط خارج للتصنيع"))
            acc.post_entry(cur, doc_date, f"أمر تصنيع {sys_no} — {factory['name']}",
                           lines_entry, source_type="mfg_orders", source_id=order_id)
        audit.record(cur, "create", "mfg_orders", order_id, str(sys_no),
                     f"{len(lines)} سطر — {factory['name']}")
    return {"sys_no": sys_no, "doc_id": order_id,
            "value": raw_value + yarn_value}


def orders(limit=200):
    return perm.hide_money(db.query(
        "SELECT o.id, o.sys_no, o.doc_date, f.name AS factory, w.name AS warehouse, "
        "o.status, COALESCE(sum(l.kilos), 0) AS kilos, "
        "COALESCE(sum(l.value), 0) AS value, "
        "COALESCE((SELECT sum(c.kilos) FROM mfg_custody c WHERE c.order_id = o.id), 0) "
        "AS custody_kilos "
        "FROM manufacturing_orders o JOIN factories f ON f.id = o.factory_id "
        "JOIN warehouses w ON w.id = o.warehouse_id "
        "LEFT JOIN manufacturing_order_lines l ON l.doc_id = o.id "
        "GROUP BY o.id, o.sys_no, o.doc_date, f.name, w.name, o.status "
        "ORDER BY o.id DESC LIMIT %s", (limit,)))


def order_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, l.input_type, COALESCE(lt.lot_no, y.name) AS input, "
        "l.kilos, l.cones, l.count_tops, l.cost_per_kg, l.value "
        "FROM manufacturing_order_lines l LEFT JOIN lots lt ON lt.id = l.lot_id "
        "LEFT JOIN yarns y ON y.id = l.yarn_id WHERE l.doc_id = %s ORDER BY l.id",
        (doc_id,)))


def order_custody(doc_id):
    return db.query(
        "SELECT c.id, c.input_type, COALESCE(lt.lot_no, y.name) AS input, c.kilos, "
        "c.cones, c.count_tops FROM mfg_custody c LEFT JOIN lots lt ON lt.id = c.lot_id "
        "LEFT JOIN yarns y ON y.id = c.yarn_id WHERE c.order_id = %s AND c.kilos > 0 "
        "ORDER BY c.id", (doc_id,))


def _return_custody(cur, order, reason):
    """ترجيع العهدة الباقية للمخزن + عكس قيد التحويل الباقي. بترجع القيمة المرجّعة."""
    cur.execute(
        "SELECT c.* FROM mfg_custody c WHERE c.order_id = %s AND c.kilos > 0 "
        "FOR UPDATE", (order["id"],))
    rows = cur.fetchall()
    raw_value = D(0)
    yarn_value = D(0)
    for r in rows:
        value = money(D(r["kilos"]) * D(r["cost_per_kg"]))
        if r["input_type"] == "raw":
            stock.post(cur, "mfg_order_return", order["id"], r["lot_id"],
                       order["warehouse_id"], D(r["kilos"]), int(r["count_tops"]),
                       doc_line_id=r["id"], note=reason)
            raw_value += value
        else:
            _yarn_move(cur, r["yarn_id"], "factory", r["factory_id"], -D(r["kilos"]),
                       -int(r["cones"]))
            _yarn_move(cur, r["yarn_id"], "warehouse", order["warehouse_id"],
                       D(r["kilos"]), int(r["cones"]))
            yarn_value += value
        cur.execute("UPDATE mfg_custody SET kilos = 0, cones = 0, count_tops = 0 "
                    "WHERE id = %s", (r["id"],))
    total = raw_value + yarn_value
    if total > 0:
        entry = [(acc.account(ACCT_RAW)["id"], raw_value, 0, "خام رجع من التصنيع"),
                 (acc.account(ACCT_YARN)["id"], yarn_value, 0, "خيوط رجعت من التصنيع"),
                 (acc.account(ACCT_UNDER_MFG)["id"], 0, total, "إقفال مدخلات التصنيع")]
        acc.post_entry(cur, order["doc_date"], f"إقفال أمر تصنيع {order['sys_no']}",
                       [e for e in entry if e[1] or e[2]],
                       source_type="mfg_orders_close", source_id=order["id"])
    return total


def close_order(order_id, cancel=False):
    """إقفال أمر ناقص أو إلغاؤه: العهدة الباقية ترجع للمخزن وقيد التحويل يتعكس."""
    perm.require("mfg_order", "edit")
    with db.transaction() as cur:
        cur.execute("SELECT * FROM manufacturing_orders WHERE id = %s FOR UPDATE",
                    (order_id,))
        order = cur.fetchone()
        if order is None:
            raise BusinessError("أمر التصنيع مش موجود.")
        if order["status"] != "posted":
            raise BusinessError("الأمر مقفول أو ملغي خلاص.")
        returned = _return_custody(cur, order, "إلغاء أمر تصنيع" if cancel else
                                   "إقفال أمر تصنيع")
        status = "cancelled" if cancel else "closed"
        cur.execute("UPDATE manufacturing_orders SET status = %s WHERE id = %s",
                    (status, order_id))
        audit.record(cur, "cancel" if cancel else "close", "mfg_orders", order_id,
                     str(order["sys_no"]), f"رجّع {money(returned)} من العهدة")
    return {"returned_value": returned, "status": status}


# ================= استلام قماش من المصنع (شاشة 24) =================
def create_receipt(doc_date, factory_id, order_id, warehouse_id, serial, notes, lines,
                   fee_basis="input"):
    perm.require("mfg_receipt", "add")
    lock.check(doc_date)
    if not factory_id:
        raise BusinessError("اختار المصنع.")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي القماش هيدخل فيه.")
    if not order_id:
        raise BusinessError("اختار أمر التصنيع اللي القماش جاي منه.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")
    if fee_basis not in ("input", "output"):
        raise BusinessError("أساس أجرة التصنيع غير معروف.")

    with db.transaction() as cur:
        factory = _factory(cur, factory_id)
        cur.execute("SELECT * FROM manufacturing_orders WHERE id = %s FOR UPDATE",
                    (order_id,))
        order = cur.fetchone()
        if order is None:
            raise BusinessError("أمر التصنيع مش موجود.")
        if order["factory_id"] != factory_id:
            raise BusinessError("الأمر ده لمصنع تاني.")
        if order["status"] != "posted":
            raise BusinessError("الأمر مقفول أو ملغي — مش ينفع استلام عليه.")
        cur.execute("SELECT * FROM mfg_custody WHERE order_id = %s AND kilos > 0",
                    (order_id,))
        custody = cur.fetchall()
        if not custody:
            raise BusinessError("مفيش عهدة متبقية على الأمر ده (اتستلم خلاص).")
        input_kilos = sum((D(c["kilos"]) for c in custody), D(0))
        input_raw = money(sum((D(c["kilos"]) * D(c["cost_per_kg"]) for c in custody
                              if c["input_type"] == "raw"), D(0)))
        input_yarn = money(sum((D(c["kilos"]) * D(c["cost_per_kg"]) for c in custody
                               if c["input_type"] == "yarn"), D(0)))

        out_kilos = D(0)
        for i, ln in enumerate(lines, 1):
            k = D(ln.get("kilos") or 0)
            if k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو الناتج لازم يكون أكبر من صفر.")
            if int(ln.get("count_tops") or 0) < 0:
                raise BusinessError(f"سطر {i}: العدد ما ينفعش يكون سالب.")
            if not ln.get("product_id"):
                raise BusinessError(f"سطر {i}: اختار الصنف.")
            out_kilos += k
        if out_kilos > input_kilos:
            raise BusinessError(
                f"الكيلو الناتج ({qty(out_kilos)}) أكبر من المدخل ({qty(input_kilos)}). "
                "الزيادة في التصنيع مش مسموحة.")

        priced = all(ln.get("mfg_price") not in (None, "") for ln in lines)
        sys_no = docs.next_sys_no(cur, "mfg_receipts")
        cur.execute(
            "INSERT INTO mfg_receipts(sys_no, serial, doc_date, factory_id, order_id, "
            "warehouse_id, notes, priced, fee_basis, input_kilos, input_raw, input_yarn) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, factory_id, order_id, warehouse_id,
             notes or "", priced, fee_basis, input_kilos, input_raw, input_yarn))
        doc_id = cur.fetchone()["id"]

        for i, ln in enumerate(lines, 1):
            k = D(ln["kilos"])
            count = int(ln.get("count_tops") or 0)
            price = (None if ln.get("mfg_price") in (None, "")
                     else D(ln["mfg_price"]))
            lot_no = f"M{sys_no:04d}/{i}"
            cur.execute(
                "INSERT INTO lots(lot_no, product_id, color_id, stage, warehouse_id, "
                "kilos, count_tops, kilos_available, count_available, cost_per_kg) "
                "VALUES (%s,%s,%s,'ready',%s,%s,%s,0,0,0) RETURNING id",
                (lot_no, ln["product_id"], ln.get("color_id"), warehouse_id, k, count))
            lot_id = cur.fetchone()["id"]
            cur.execute(
                "INSERT INTO mfg_receipt_lines(doc_id, product_id, color_id, kilos, "
                "count_tops, mfg_price, lot_id, posted) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,FALSE)",
                (doc_id, ln["product_id"], ln.get("color_id"), k, count, price, lot_id))

        # العهدة بتتستهلك بالاستلام (القيمة بتفضل على 1330 لحد التسعير)
        cur.execute("UPDATE mfg_custody SET kilos = 0, cones = 0, count_tops = 0 "
                    "WHERE order_id = %s", (order_id,))

        if priced:
            _post_receipt(cur, doc_id)
        audit.record(cur, "create", "mfg_receipts", doc_id, str(sys_no),
                     f"{len(lines)} سطر — {factory['name']}")
    return {"sys_no": sys_no, "doc_id": doc_id, "priced": priced}


def _fee_total(cur, doc, lines_rows):
    """أجرة التصنيع: سعر الكيلو × أساس الأجرة (كيلو المدخل أو كيلو الناتج).

    الأساس بيتوزع على السطور بنسبة كيلو كل سطر، فلو السطور بسعر واحد النتيجة
    هي السعر × الأساس بالظبط.
    """
    out_kilos = sum((D(r["kilos"]) for r in lines_rows), D(0))
    base = D(doc["input_kilos"]) if doc["fee_basis"] == "input" else out_kilos
    fee = D(0)
    for r in lines_rows:
        share = base * (D(r["kilos"]) / out_kilos)
        fee += money(share * D(r["mfg_price"] or 0))
    return money(fee)


def _post_receipt(cur, doc_id):
    """يرحّل الاستلام: تكلفة اللوط + دخول المخزن + القيد (1300 ← 1330 + 2130)."""
    cur.execute("SELECT * FROM mfg_receipts WHERE id = %s FOR UPDATE", (doc_id,))
    doc = cur.fetchone()
    cur.execute("SELECT * FROM mfg_receipt_lines WHERE doc_id = %s ORDER BY id", (doc_id,))
    rows = cur.fetchall()
    out_kilos = sum((D(r["kilos"]) for r in rows), D(0))
    if out_kilos <= 0:
        raise BusinessError("الاستلام من غير كيلو ناتج.")
    input_value = money(D(doc["input_raw"]) + D(doc["input_yarn"]))
    fee = _fee_total(cur, doc, rows)
    total = money(input_value + fee)
    total_cost_per_kg = (D(total) / out_kilos).quantize(Decimal("0.0001"))

    posted_value = D(0)
    for idx, r in enumerate(rows):
        share = money(total * (D(r["kilos"]) / out_kilos))
        if idx == len(rows) - 1:
            share = money(total - posted_value)   # آخر سطر بياخد فرق التقريب
        posted_value += share
        cur.execute(
            "UPDATE mfg_receipt_lines SET total_cost = %s, cost_per_kg = %s, "
            "posted = TRUE WHERE id = %s",
            (share, (D(share) / D(r["kilos"])).quantize(Decimal("0.0001")), r["id"]))
        cur.execute("UPDATE lots SET cost_per_kg = %s WHERE id = %s",
                    ((D(share) / D(r["kilos"])).quantize(Decimal("0.0001")), r["lot_id"]))
        stock.post(cur, "mfg_receipt", doc_id, r["lot_id"], doc["warehouse_id"],
                   D(r["kilos"]), int(r["count_tops"]), doc_line_id=r["id"],
                   note=f"استلام تصنيع {doc['sys_no']}")

    entry = [(acc.account(acc.INVENTORY)["id"], total, 0, "قماش مستلم من التصنيع"),
             (acc.account(ACCT_UNDER_MFG)["id"], 0, input_value, "إقفال مدخلات التصنيع")]
    if fee:
        factory_acc = acc.party_account(cur, "factory", doc["factory_id"])
        entry.append((factory_acc, 0, fee, "أجرة التصنيع"))
    acc.post_entry(cur, doc["doc_date"], f"استلام قماش من التصنيع {doc['sys_no']}", entry,
                   source_type="mfg_receipts", source_id=doc_id)
    cur.execute("UPDATE mfg_receipts SET priced = TRUE WHERE id = %s", (doc_id,))
    cur.execute("UPDATE manufacturing_orders SET status = 'closed' WHERE id = %s",
                (doc["order_id"],))
    return total


def set_prices(doc_id, prices, fee_basis=None):
    """تسعير استلام التصنيع (شاشة 25): أجرة الكيلو لكل سطر، وبعدها القيد والمخزن."""
    perm.require("mfg_pricing", "add")
    if not perm.can_see_prices():
        raise NotAllowed("تسعير التصنيع محتاج صلاحية «يشوف الأسعار».")
    if not prices:
        raise BusinessError("مفيش أسعار اتكتبت.")
    with db.transaction() as cur:
        cur.execute("SELECT * FROM mfg_receipts WHERE id = %s FOR UPDATE", (doc_id,))
        doc = cur.fetchone()
        if doc is None:
            raise BusinessError("إذن الاستلام مش موجود.")
        if doc["priced"]:
            raise BusinessError("الإذن ده اتسعّر قبل كده — التصحيح بقيد عكسي.")
        for line_id, value in prices.items():
            if value in (None, ""):
                continue
            cur.execute("UPDATE mfg_receipt_lines SET mfg_price = %s WHERE id = %s "
                        "AND doc_id = %s", (D(value), line_id, doc_id))
        if fee_basis in ("input", "output"):
            cur.execute("UPDATE mfg_receipts SET fee_basis = %s WHERE id = %s",
                        (fee_basis, doc_id))
        left = db.query("SELECT count(*) AS n FROM mfg_receipt_lines WHERE doc_id = %s "
                        "AND mfg_price IS NULL", (doc_id,))[0]["n"]
        total = D(0)
        if left == 0:
            total = _post_receipt(cur, doc_id)
        audit.record(cur, "price", "mfg_receipts", doc_id, str(doc["sys_no"]),
                     f"تسعير — فاضل {left} سطر")
    return {"doc_id": doc_id, "unpriced": left, "total": total}


def unpriced_receipts(limit=200):
    return perm.hide_money(db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, f.name AS factory, "
        "count(l.id) FILTER (WHERE l.mfg_price IS NULL) AS unpriced_lines, "
        "count(l.id) AS lines, COALESCE(sum(l.kilos), 0) AS kilos "
        "FROM mfg_receipts r JOIN factories f ON f.id = r.factory_id "
        "JOIN mfg_receipt_lines l ON l.doc_id = r.id "
        "WHERE r.priced = FALSE GROUP BY r.id, r.sys_no, r.serial, r.doc_date, f.name "
        "ORDER BY r.id DESC LIMIT %s", (limit,)))


def receipts(limit=200):
    return perm.hide_money(db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, f.name AS factory, "
        "w.name AS warehouse, o.sys_no AS order_no, r.priced, r.input_kilos, "
        "COALESCE(sum(l.kilos), 0) AS kilos, COALESCE(sum(l.total_cost), 0) AS value "
        "FROM mfg_receipts r JOIN factories f ON f.id = r.factory_id "
        "JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN manufacturing_orders o ON o.id = r.order_id "
        "LEFT JOIN mfg_receipt_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, r.sys_no, r.serial, r.doc_date, f.name, w.name, o.sys_no, "
        "r.priced, r.input_kilos ORDER BY r.id DESC LIMIT %s", (limit,)))


def receipt_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, p.name AS product, c.name AS color, lt.lot_no, l.kilos, "
        "l.count_tops, l.mfg_price, l.total_cost, l.cost_per_kg "
        "FROM mfg_receipt_lines l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id LEFT JOIN lots lt ON lt.id = l.lot_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,)))


# ================= مرتجع لمصنع النسيج (شاشة 26) =================
def create_return(doc_date, factory_id, warehouse_id, reason, notes, lines):
    perm.require("mfg_return", "add")
    lock.check(doc_date)
    if not factory_id:
        raise BusinessError("اختار المصنع.")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي هيرجع منه.")
    if not (reason or "").strip():
        raise BusinessError("سبب المرتجع إجباري.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")
    with db.transaction() as cur:
        factory = _factory(cur, factory_id)
        sys_no = docs.next_sys_no(cur, "mfg_returns")
        cur.execute(
            "INSERT INTO mfg_returns(sys_no, doc_date, factory_id, warehouse_id, reason, "
            "notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, doc_date, factory_id, warehouse_id, reason.strip(), notes or ""))
        doc_id = cur.fetchone()["id"]
        total = D(0)
        for i, ln in enumerate(lines, 1):
            k = D(ln.get("kilos") or 0)
            count = int(ln.get("count_tops") or 0)
            if k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
            cur.execute("SELECT * FROM lots WHERE id = %s", (ln.get("lot_id"),))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            stock.check_available(cur, lot["id"], warehouse_id, k, count, lot["lot_no"])
            cost = D(lot["cost_per_kg"])
            value = money(k * cost)
            total += value
            cur.execute(
                "INSERT INTO mfg_return_lines(doc_id, lot_id, kilos, count_tops, "
                "cost_per_kg, value) VALUES (%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], k, count, cost, value))
            stock.post(cur, "mfg_return", doc_id, lot["id"], warehouse_id, -k, -count,
                       doc_line_id=doc_id, note=f"مرتجع تصنيع {sys_no}")
        if total > 0:
            factory_acc = acc.party_account(cur, "factory", factory_id)
            acc.post_entry(cur, doc_date, f"مرتجع لمصنع النسيج {sys_no} — {factory['name']}",
                           [(factory_acc, total, 0, "مرتجع على المصنع"),
                            (acc.account(acc.INVENTORY)["id"], 0, total,
                             "قماش خارج من المخزن")],
                           source_type="mfg_returns", source_id=doc_id)
        audit.record(cur, "create", "mfg_returns", doc_id, str(sys_no),
                     f"{len(lines)} سطر — {factory['name']}")
    return {"sys_no": sys_no, "doc_id": doc_id, "total": total}


def returns(limit=200):
    return perm.hide_money(db.query(
        "SELECT r.id, r.sys_no, r.doc_date, f.name AS factory, w.name AS warehouse, "
        "r.reason, COALESCE(sum(l.kilos), 0) AS kilos, COALESCE(sum(l.value), 0) AS value "
        "FROM mfg_returns r JOIN factories f ON f.id = r.factory_id "
        "JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN mfg_return_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, r.sys_no, r.doc_date, f.name, w.name, r.reason "
        "ORDER BY r.id DESC LIMIT %s", (limit,)))


def return_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT lt.lot_no, p.name AS product, l.kilos, l.count_tops, l.value "
        "FROM mfg_return_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id WHERE l.doc_id = %s ORDER BY l.id",
        (doc_id,)))
