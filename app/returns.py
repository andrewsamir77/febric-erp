"""المرتجعات والتحويلات (شاشات 12 إلى 16).

القرارات المحاسبية المكتوبة في الكود:
• المرتجع للمورد بيتقيّم بتكلفة اللوط نفسها (مش بسعر بيع)، وما ينفعش يزيد عن
  المتاح: الجاهز عن المتاح في المخزن، والخام عن المتبقي عند المصبغة.
• مرتجع العميل بيرجع لنفس اللوط وبنفس تكلفته (نفس القماش ونفس درجة اللون)،
  والكمية ما تزيدش عن اللي اتباع من اللوط للعميل ده ناقص اللي اترجع قبل كده.
• التحويل بين المخازن بيحافظ على التكلفة: لو اللوط كله بيتنقل بياخد نفس رقمه،
  ولو جزء بس بيتنقل بيعمل لوط فرعي برقم أصله + #، بنفس اللون والتكلفة.
• التحويل بين المصابغ قبل الاستلام بس، واللوط كله مرة واحدة، والتكلفة ما بتتغيرش.
"""

from decimal import Decimal

from app import db
from app.erp import (BusinessError, D, _next_sys_no, add_stock, stock_row,
                     take_stock, warehouses_of_lot)


def _q(cur, sql, params=None):
    cur.execute(sql, params)
    return cur.fetchone()


# ================= 12 و 13: مرتجع للمورد =================
def dyehouses_with_lots(supplier_id):
    """المصابغ اللي عندها خام للمورد ده لسه ما اتستلمش وفيه كمية ترجع."""
    if not supplier_id:
        return []
    return db.query(
        "SELECT DISTINCT d.id, d.name FROM lots l "
        "JOIN dyehouses d ON d.id = l.dyehouse_id "
        "LEFT JOIN (SELECT lot_id, SUM(kilos) AS k FROM return_supplier_lines "
        "           GROUP BY lot_id) r ON r.lot_id = l.id "
        "WHERE l.supplier_id = %s AND l.stage = 'raw' AND l.received = FALSE "
        "AND l.kilos - COALESCE(r.k, 0) > 0 ORDER BY d.name", (supplier_id,))


def lots_for_supplier_return(kind, supplier_id, place_id=None):
    """place_id = المخزن للمرتجع الجاهز، أو المصبغة للمرتجع الخام."""
    if not supplier_id:
        return []
    if kind == "ready":
        sql = ("SELECT l.id, l.lot_no, l.stage, s.warehouse_id, p.name AS product, "
               "c.name AS color, s.kilos AS kilos_available, "
               "s.count_tops AS count_available, l.kilos_available AS lot_total, "
               "l.cost_per_kg "
               "FROM lots l JOIN lot_stock s ON s.lot_id = l.id "
               "JOIN products p ON p.id = l.product_id "
               "LEFT JOIN colors c ON c.id = l.color_id "
               "WHERE l.supplier_id = %s AND l.stage = 'ready' "
               "AND (s.kilos > 0 OR s.count_tops > 0)")
        params = [supplier_id]
        if place_id:
            sql += " AND s.warehouse_id = %s"
            params.append(place_id)
        return db.query(sql + " ORDER BY l.id", tuple(params))
    sql = ("SELECT l.id, l.lot_no, l.stage, l.dyehouse_id, p.name AS product, "
           "c.name AS color, l.kilos - COALESCE(r.k, 0) AS sent_kilos, "
           "l.count_tops - COALESCE(r.c, 0) AS sent_count, l.cost_per_kg "
           "FROM lots l JOIN products p ON p.id = l.product_id "
           "LEFT JOIN colors c ON c.id = l.color_id "
           "LEFT JOIN (SELECT lot_id, SUM(kilos) AS k, SUM(count_tops) AS c "
           "           FROM return_supplier_lines GROUP BY lot_id) r ON r.lot_id = l.id "
           "WHERE l.supplier_id = %s AND l.stage = 'raw' AND l.received = FALSE "
           "AND l.kilos - COALESCE(r.k, 0) > 0")
    params = [supplier_id]
    if place_id:
        sql += " AND l.dyehouse_id = %s"
        params.append(place_id)
    return db.query(sql + " ORDER BY l.id", tuple(params))


def create_supplier_return(kind, doc_date, supplier_id, serial, notes, lines,
                           dyehouse_id=None, warehouse_id=None):
    if kind not in ("ready", "raw"):
        raise BusinessError("نوع المرتجع غير معروف")
    if not supplier_id:
        raise BusinessError("اختار المورد")
    if kind == "raw" and not dyehouse_id:
        raise BusinessError("اختار المصبغة اللي الخام راجع منها")
    if kind == "ready" and not warehouse_id:
        raise BusinessError("اختار المخزن اللي البضاعة هتخرج منه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = _next_sys_no(cur, "returns_supplier")
        cur.execute(
            "INSERT INTO returns_supplier(sys_no, serial, doc_date, kind, supplier_id, "
            "dyehouse_id, warehouse_id, notes, total) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,0) RETURNING id",
            (sys_no, serial or "", doc_date, kind, supplier_id,
             dyehouse_id if kind == "raw" else None,
             warehouse_id if kind == "ready" else None, notes or ""))
        doc_id = cur.fetchone()["id"]
        total = Decimal("0")

        for i, ln in enumerate(lines, 1):
            lot = _q(cur, "SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["supplier_id"] != supplier_id:
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} لمورد تاني")
            if kind == "raw" and lot["dyehouse_id"] != dyehouse_id:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} مش عند المصبغة اللي اخترتها")
            kilos = D(ln["kilos"])
            count = int(ln["count_tops"])
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            if count < 0:
                raise BusinessError(f"سطر {i}: العدد ما ينفعش يكون سالب")
            price = D(lot["cost_per_kg"])

            if kind == "ready":
                if lot["stage"] != "ready":
                    raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش منتج جاهز")
                # الخصم من رصيد اللوط في المخزن المختار بس
                row = stock_row(cur, lot["id"], warehouse_id)
                if row is None:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} مش في المخزن اللي اخترته")
                avail_k = D(row["kilos"])
                avail_c = int(row["count_tops"])
                if kilos > avail_k:
                    raise BusinessError(
                        f"سطر {i}: المتاح في اللوط {lot['lot_no']} في المخزن ده "
                        f"{avail_k} كيلو بس")
                if count > avail_c:
                    raise BusinessError(
                        f"سطر {i}: المتاح في اللوط {lot['lot_no']} في المخزن ده "
                        f"{avail_c} توب بس")
                take_stock(cur, lot["id"], warehouse_id, kilos, count)
            else:
                if lot["stage"] != "raw" or lot["received"]:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} مش خام مستني عند المصبغة")
                done = _q(cur, "SELECT COALESCE(SUM(kilos),0) AS k, "
                               "COALESCE(SUM(count_tops),0) AS c "
                               "FROM return_supplier_lines WHERE lot_id = %s", (lot["id"],))
                left_k = D(lot["kilos"]) - D(done["k"])
                left_c = int(lot["count_tops"]) - int(done["c"])
                if kilos > left_k:
                    raise BusinessError(
                        f"سطر {i}: المتبقي من اللوط {lot['lot_no']} عند المصبغة "
                        f"{left_k} كيلو بس")
                if count > left_c:
                    raise BusinessError(
                        f"سطر {i}: المتبقي من اللوط {lot['lot_no']} عند المصبغة "
                        f"{left_c} توب بس")
                warehouse_id = None

            line_total = (kilos * price).quantize(Decimal("0.01"))
            total += line_total
            cur.execute(
                "INSERT INTO return_supplier_lines(doc_id, lot_id, warehouse_id, kilos, "
                "count_tops, price, total) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], warehouse_id, kilos, count, price, line_total))

        cur.execute("UPDATE returns_supplier SET total = %s WHERE id = %s", (total, doc_id))
    return {"sys_no": sys_no, "doc_id": doc_id, "total": total}


# ================= 14: مرتجع من العميل =================
def _sold_and_returned(cur, lot_id, customer_id):
    sold = _q(cur, "SELECT COALESCE(SUM(l.kilos),0) AS k, "
                   "COALESCE(SUM(l.count_tops),0) AS c "
                   "FROM sales_invoice_lines l JOIN sales_invoices i ON i.id = l.doc_id "
                   "WHERE l.lot_id = %s AND i.customer_id = %s", (lot_id, customer_id))
    back = _q(cur, "SELECT COALESCE(SUM(l.kilos),0) AS k, "
                   "COALESCE(SUM(l.count_tops),0) AS c "
                   "FROM return_customer_lines l JOIN returns_customer r ON r.id = l.doc_id "
                   "WHERE l.lot_id = %s AND r.customer_id = %s", (lot_id, customer_id))
    return (D(sold["k"]) - D(back["k"]), int(sold["c"]) - int(back["c"]))


def lots_for_customer_return(customer_id):
    """اللوطات اللي اتباعت للعميل ده واللي لسه ينفع يترجع منها.
    المخزن ما بيقصرش القايمة: العميل ممكن يرجع البضاعة في أي مخزن، وهي بترجع
    لنفس اللوط وبتتحسب في المخزن اللي يتختار."""
    if not customer_id:
        return []
    rows = db.query(
        "SELECT l.id, l.lot_no, l.stage, p.name AS product, c.name AS color, "
        "l.cost_per_kg, w.name AS warehouse, "
        "SUM(sl.kilos) AS sold_kilos, SUM(sl.count_tops) AS sold_count, "
        "COALESCE((SELECT SUM(rl.kilos) FROM return_customer_lines rl "
        "          JOIN returns_customer rc ON rc.id = rl.doc_id "
        "          WHERE rl.lot_id = l.id AND rc.customer_id = %s), 0) AS back_kilos, "
        "COALESCE((SELECT SUM(rl.count_tops) FROM return_customer_lines rl "
        "          JOIN returns_customer rc ON rc.id = rl.doc_id "
        "          WHERE rl.lot_id = l.id AND rc.customer_id = %s), 0) AS back_count "
        "FROM sales_invoice_lines sl JOIN sales_invoices i ON i.id = sl.doc_id "
        "JOIN lots l ON l.id = sl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN warehouses w ON w.id = l.warehouse_id "
        "WHERE i.customer_id = %s "
        "GROUP BY l.id, p.name, c.name, w.name ORDER BY l.id",
        (customer_id, customer_id, customer_id))
    out = []
    for r in rows:
        left_k = D(r["sold_kilos"]) - D(r["back_kilos"])
        left_c = int(r["sold_count"]) - int(r["back_count"])
        if left_k > 0 or left_c > 0:
            r = dict(r)
            r["left_kilos"] = left_k
            r["left_count"] = left_c
            out.append(r)
    return out


def create_customer_return(doc_date, customer_id, sales_rep_id, serial, notes, lines,
                           warehouse_id=None):
    if not customer_id:
        raise BusinessError("اختار العميل")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي البضاعة هترجع فيه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = _next_sys_no(cur, "returns_customer")
        cur.execute(
            "INSERT INTO returns_customer(sys_no, serial, doc_date, customer_id, "
            "sales_rep_id, warehouse_id, notes, total) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,0) RETURNING id",
            (sys_no, serial or "", doc_date, customer_id, sales_rep_id,
             warehouse_id, notes or ""))
        doc_id = cur.fetchone()["id"]
        total = Decimal("0")

        for i, ln in enumerate(lines, 1):
            lot = _q(cur, "SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] not in ("ready", "dyed"):
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش منتج جاهز")
            kilos = D(ln["kilos"])
            count = int(ln["count_tops"])
            price = D(ln["price"])
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            if count < 0 or price < 0:
                raise BusinessError(f"سطر {i}: الأرقام ما ينفعش تكون سالبة")

            left_k, left_c = _sold_and_returned(cur, lot["id"], customer_id)
            if kilos > left_k:
                raise BusinessError(
                    f"سطر {i}: اللي اتباع من اللوط {lot['lot_no']} للعميل ده "
                    f"والباقي للرجوع {left_k} كيلو بس")
            if count > left_c:
                raise BusinessError(
                    f"سطر {i}: الباقي للرجوع من اللوط {lot['lot_no']} "
                    f"{left_c} توب بس")

            # بيرجع لنفس اللوط بنفس تكلفته، والكمية بتتحسب في المخزن اللي اتختار
            # (حتى لو غير المخزن اللي اللوط خرج منه) — سطر جديد لو مش موجود
            add_stock(cur, lot["id"], warehouse_id, kilos, count)
            line_total = (kilos * price).quantize(Decimal("0.01"))
            total += line_total
            cur.execute(
                "INSERT INTO return_customer_lines(doc_id, lot_id, warehouse_id, kilos, "
                "count_tops, price, total) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], warehouse_id, kilos, count, price, line_total))

        cur.execute("UPDATE returns_customer SET total = %s WHERE id = %s", (total, doc_id))
    return {"sys_no": sys_no, "doc_id": doc_id, "total": total}


# ================= 15: تحويل بين المخازن =================
def lots_in_warehouse(warehouse_id):
    if not warehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, l.stage, p.name AS product, c.name AS color, "
        "s.kilos AS kilos_available, s.count_tops AS count_available, l.cost_per_kg "
        "FROM lot_stock s JOIN lots l ON l.id = s.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE s.warehouse_id = %s AND l.stage IN ('ready', 'dyed') "
        "AND (s.kilos > 0 OR s.count_tops > 0) ORDER BY l.id",
        (warehouse_id,))


def create_warehouse_transfer(doc_date, from_wh, to_wh, serial, notes, lines):
    if not from_wh or not to_wh:
        raise BusinessError("اختار المخزن اللي منه واللي إليه")
    if from_wh == to_wh:
        raise BusinessError("المخزن اللي منه واللي إليه واحد")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = _next_sys_no(cur, "transfers")
        cur.execute(
            "INSERT INTO transfers(sys_no, serial, doc_date, from_warehouse_id, "
            "to_warehouse_id, notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, from_wh, to_wh, notes or ""))
        doc_id = cur.fetchone()["id"]

        for i, ln in enumerate(lines, 1):
            lot = _q(cur, "SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] not in ("ready", "dyed"):
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش منتج جاهز")
            kilos = D(ln["kilos"])
            count = int(ln["count_tops"])
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            # النقل من رصيد اللوط في المخزن اللي منه
            row = stock_row(cur, lot["id"], from_wh)
            if row is None:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} مش في المخزن اللي منه")
            avail_k = D(row["kilos"])
            avail_c = int(row["count_tops"])
            if kilos > avail_k:
                raise BusinessError(
                    f"سطر {i}: المتاح في اللوط {lot['lot_no']} في المخزن ده "
                    f"{avail_k} كيلو بس")
            if count > avail_c:
                raise BusinessError(
                    f"سطر {i}: المتاح في اللوط {lot['lot_no']} في المخزن ده "
                    f"{avail_c} توب بس")

            elsewhere = [w for w in warehouses_of_lot(cur, lot["id"]) if w != from_wh]
            if kilos == avail_k and count == avail_c and not elsewhere:
                # اللوط كله في المخزن ده بيتنقل بنفس رقمه وتكلفته
                cur.execute("UPDATE lots SET warehouse_id = %s WHERE id = %s",
                            (to_wh, lot["id"]))
                cur.execute("UPDATE lot_stock SET warehouse_id = %s "
                            "WHERE lot_id = %s AND warehouse_id = %s",
                            (to_wh, lot["id"], from_wh))
                new_lot_id = lot["id"]
            else:
                # جزء من اللوط: لوط فرعي بنفس اللون والتكلفة
                n = _q(cur, "SELECT count(*) AS n FROM lots WHERE parent_lot_id = %s",
                       (lot["id"],))["n"] + 1
                new_no = f"{lot['lot_no']}#{n}"
                cur.execute(
                    "INSERT INTO lots(lot_no, product_id, color_id, stage, supplier_id, "
                    "dyehouse_id, warehouse_id, kilos, count_tops, kilos_available, "
                    "count_available, cost_per_kg, received, parent_lot_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (new_no, lot["product_id"], lot["color_id"], lot["stage"],
                     lot["supplier_id"], lot["dyehouse_id"], to_wh, kilos, count,
                     kilos, count, lot["cost_per_kg"], lot["received"], lot["id"]))
                new_lot_id = cur.fetchone()["id"]
                cur.execute(
                    "INSERT INTO lot_stock(lot_id, warehouse_id, kilos, count_tops) "
                    "VALUES (%s,%s,%s,%s) ON CONFLICT (lot_id, warehouse_id) DO UPDATE "
                    "SET kilos = EXCLUDED.kilos, count_tops = EXCLUDED.count_tops",
                    (new_lot_id, to_wh, kilos, count))
                take_stock(cur, lot["id"], from_wh, kilos, count)

            cur.execute(
                "INSERT INTO transfer_lines(doc_id, lot_id, new_lot_id, kilos, count_tops) "
                "VALUES (%s,%s,%s,%s,%s)", (doc_id, lot["id"], new_lot_id, kilos, count))
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= 16: تحويل بين المصابغ =================
def raw_lots_at_dyehouse(dyehouse_id):
    if not dyehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, p.name AS product, c.name AS color, "
        "l.kilos, l.count_tops, l.cost_per_kg "
        "FROM lots l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE l.stage = 'raw' AND l.received = FALSE AND l.dyehouse_id = %s "
        "ORDER BY l.id", (dyehouse_id,))


def create_dye_transfer(doc_date, from_dh, to_dh, serial, notes, lines):
    if not from_dh or not to_dh:
        raise BusinessError("اختار المصبغة اللي منها واللي إليها")
    if from_dh == to_dh:
        raise BusinessError("المصبغة اللي منها واللي إليها واحدة")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = _next_sys_no(cur, "dye_transfers")
        cur.execute(
            "INSERT INTO dye_transfers(sys_no, serial, doc_date, from_dyehouse_id, "
            "to_dyehouse_id, notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, from_dh, to_dh, notes or ""))
        doc_id = cur.fetchone()["id"]

        for i, ln in enumerate(lines, 1):
            lot = _q(cur, "SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] != "raw" or lot["received"]:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} اتصبغ واتستلم، مينفعش يتحول")
            if lot["dyehouse_id"] != from_dh:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} مش عند المصبغة اللي منها")
            # اللوط كله بيتحول، والتكلفة والحالة زي ما هما
            cur.execute("UPDATE lots SET dyehouse_id = %s WHERE id = %s", (to_dh, lot["id"]))
            cur.execute(
                "INSERT INTO dye_transfer_lines(doc_id, lot_id, kilos, count_tops) "
                "VALUES (%s,%s,%s,%s)",
                (doc_id, lot["id"], lot["kilos"], lot["count_tops"]))
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= قوايم المستندات السابقة =================
def supplier_return_docs(kind, limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, s.name AS party, "
        "COALESCE(d.name, '—') AS dyehouse, COALESCE(w.name, '—') AS warehouse, "
        "COALESCE(SUM(l.kilos), 0) AS kilos, COALESCE(SUM(l.count_tops), 0) AS count_tops, "
        "r.total FROM returns_supplier r JOIN suppliers s ON s.id = r.supplier_id "
        "LEFT JOIN dyehouses d ON d.id = r.dyehouse_id "
        "LEFT JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN return_supplier_lines l ON l.doc_id = r.id "
        "WHERE r.kind = %s GROUP BY r.id, s.name, d.name, w.name "
        "ORDER BY r.sys_no DESC LIMIT %s", (kind, limit))


def supplier_return_lines(doc_id):
    return db.query(
        "SELECT l.lot_no, p.name AS product, c.name AS color, rl.kilos, rl.count_tops, "
        "rl.price, rl.total FROM return_supplier_lines rl "
        "JOIN lots l ON l.id = rl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id WHERE rl.doc_id = %s ORDER BY rl.id",
        (doc_id,))


def customer_return_docs(limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, cu.name AS party, "
        "COALESCE(rp.name, '—') AS rep, COALESCE(w.name, '—') AS warehouse, "
        "COALESCE(SUM(l.kilos), 0) AS kilos, "
        "COALESCE(SUM(l.count_tops), 0) AS count_tops, r.total "
        "FROM returns_customer r JOIN customers cu ON cu.id = r.customer_id "
        "LEFT JOIN sales_reps rp ON rp.id = r.sales_rep_id "
        "LEFT JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN return_customer_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, cu.name, rp.name, w.name "
        "ORDER BY r.sys_no DESC LIMIT %s", (limit,))


def customer_return_lines(doc_id):
    return db.query(
        "SELECT l.lot_no, p.name AS product, c.name AS color, rl.kilos, rl.count_tops, "
        "rl.price, rl.total FROM return_customer_lines rl "
        "JOIN lots l ON l.id = rl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id WHERE rl.doc_id = %s ORDER BY rl.id",
        (doc_id,))


def transfer_docs(limit=200):
    return db.query(
        "SELECT t.id, t.sys_no, t.serial, t.doc_date, wf.name AS party, wt.name AS dest, "
        "COALESCE(SUM(l.kilos), 0) AS kilos, COALESCE(SUM(l.count_tops), 0) AS count_tops "
        "FROM transfers t JOIN warehouses wf ON wf.id = t.from_warehouse_id "
        "JOIN warehouses wt ON wt.id = t.to_warehouse_id "
        "LEFT JOIN transfer_lines l ON l.doc_id = t.id "
        "GROUP BY t.id, wf.name, wt.name ORDER BY t.sys_no DESC LIMIT %s", (limit,))


def transfer_lines(doc_id):
    return db.query(
        "SELECT sl.lot_no AS lot_from, nl.lot_no AS lot_to, p.name AS product, "
        "c.name AS color, tl.kilos, tl.count_tops, nl.cost_per_kg "
        "FROM transfer_lines tl JOIN lots sl ON sl.id = tl.lot_id "
        "JOIN lots nl ON nl.id = tl.new_lot_id JOIN products p ON p.id = sl.product_id "
        "LEFT JOIN colors c ON c.id = sl.color_id WHERE tl.doc_id = %s ORDER BY tl.id",
        (doc_id,))


def dye_transfer_docs(limit=200):
    return db.query(
        "SELECT t.id, t.sys_no, t.serial, t.doc_date, df.name AS party, dt.name AS dest, "
        "COALESCE(SUM(l.kilos), 0) AS kilos, COALESCE(SUM(l.count_tops), 0) AS count_tops "
        "FROM dye_transfers t JOIN dyehouses df ON df.id = t.from_dyehouse_id "
        "JOIN dyehouses dt ON dt.id = t.to_dyehouse_id "
        "LEFT JOIN dye_transfer_lines l ON l.doc_id = t.id "
        "GROUP BY t.id, df.name, dt.name ORDER BY t.sys_no DESC LIMIT %s", (limit,))


def dye_transfer_lines(doc_id):
    return db.query(
        "SELECT l.lot_no, p.name AS product, c.name AS color, tl.kilos, tl.count_tops "
        "FROM dye_transfer_lines tl JOIN lots l ON l.id = tl.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id WHERE tl.doc_id = %s ORDER BY tl.id",
        (doc_id,))


def dye_transfers_for(dyehouse_id):
    """تحويلات دخلت أو خرجت من المصبغة دي."""
    return db.query(
        "SELECT t.doc_date, t.sys_no, t.serial, df.name AS from_dh, dt.name AS to_dh, "
        "l.lot_no, p.name AS product, c.name AS color, tl.kilos, tl.count_tops "
        "FROM dye_transfers t JOIN dye_transfer_lines tl ON tl.doc_id = t.id "
        "JOIN dyehouses df ON df.id = t.from_dyehouse_id "
        "JOIN dyehouses dt ON dt.id = t.to_dyehouse_id "
        "JOIN lots l ON l.id = tl.lot_id JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE t.from_dyehouse_id = %s OR t.to_dyehouse_id = %s "
        "ORDER BY t.doc_date, t.sys_no", (dyehouse_id, dyehouse_id))
