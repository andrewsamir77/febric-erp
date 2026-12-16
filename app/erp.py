"""منطق الحركة: أوامر الشراء، الاستلام من المصبغة، البيع، والكشوف.

كل الحركات بتتسجل في نفس المعاملة: يا المستند كله يتحفظ يا ولا حاجة.
المخزون كله بيتحسب من اللوطات (lots). اللوط بيفضل هو هو (نفس الرقم والصنف
واللون والتكلفة)، والكمية بتتسجل في المخزن اللي هي فيه فعلاً في جدول lot_stock،
وعمود lots.kilos_available هو إجمالي اللوط على كل المخازن.
"""

from decimal import Decimal

from app import db

OVERSELL_KG = Decimal("10")   # مسموح بالبيع لحد 10 كيلو زيادة عن المتاح
CASH = "cash"
CREDIT = "credit"


class BusinessError(Exception):
    """خطأ في البيانات المدخلة، بيتعرض للمستخدم زي ما هو."""


def D(v):
    return Decimal(str(v if v is not None else 0))


def _next_sys_no(cur, table):
    cur.execute(f"SELECT COALESCE(MAX(sys_no), 0) + 1 AS n FROM {table}")
    return cur.fetchone()["n"]


def stock_row(cur, lot_id, warehouse_id):
    """رصيد اللوط في المخزن ده، أو None لو اللوط مش في المخزن."""
    cur.execute("SELECT kilos, count_tops FROM lot_stock "
                "WHERE lot_id = %s AND warehouse_id = %s FOR UPDATE",
                (lot_id, warehouse_id))
    return cur.fetchone()


def warehouses_of_lot(cur, lot_id):
    """المخازن اللي فيها رصيد للوط ده."""
    cur.execute("SELECT warehouse_id FROM lot_stock WHERE lot_id = %s "
                "ORDER BY warehouse_id", (lot_id,))
    return [r["warehouse_id"] for r in cur.fetchall()]


def add_stock(cur, lot_id, warehouse_id, kilos, count):
    """بيزود رصيد اللوط في المخزن ده، وبيعمل سطر جديد لو اللوط ما كانش فيه."""
    cur.execute(
        "INSERT INTO lot_stock(lot_id, warehouse_id, kilos, count_tops) "
        "VALUES (%s,%s,%s,%s) ON CONFLICT (lot_id, warehouse_id) DO UPDATE "
        "SET kilos = lot_stock.kilos + EXCLUDED.kilos, "
        "count_tops = lot_stock.count_tops + EXCLUDED.count_tops",
        (lot_id, warehouse_id, kilos, count))
    cur.execute("UPDATE lots SET kilos_available = kilos_available + %s, "
                "count_available = count_available + %s WHERE id = %s",
                (kilos, count, lot_id))


def take_stock(cur, lot_id, warehouse_id, kilos, count):
    """بيخصم من رصيد اللوط في المخزن ده، ومن إجمالي اللوط."""
    cur.execute(
        "INSERT INTO lot_stock(lot_id, warehouse_id, kilos, count_tops) "
        "VALUES (%s,%s,%s,%s) ON CONFLICT (lot_id, warehouse_id) DO UPDATE "
        "SET kilos = lot_stock.kilos + EXCLUDED.kilos, "
        "count_tops = lot_stock.count_tops + EXCLUDED.count_tops",
        (lot_id, warehouse_id, -D(kilos), -int(count)))
    cur.execute("UPDATE lots SET kilos_available = kilos_available - %s, "
                "count_available = count_available - %s WHERE id = %s",
                (kilos, count, lot_id))


def _check_line(i, kilos, count, price, need_count=True):
    if D(kilos) <= 0:
        raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
    if need_count and int(count) <= 0:
        raise BusinessError(f"سطر {i}: العدد لازم يكون أكبر من صفر")
    if D(price) < 0:
        raise BusinessError(f"سطر {i}: السعر ما ينفعش يكون سالب")


# ================= أوامر الشراء (8 و 9) =================
def create_purchase(kind, doc_date, supplier_id, dest_id, serial, notes, lines):
    """kind = ready (منتج جاهز يدخل مخزن) أو raw (خام يروح مصبغة).
    lines: [{'product_id','color_id','kilos','count_tops','price'}]"""
    if kind not in ("ready", "raw"):
        raise BusinessError("نوع أمر الشراء غير معروف")
    if not supplier_id:
        raise BusinessError("اختار المورد")
    if not dest_id:
        raise BusinessError("اختار المخزن" if kind == "ready" else "اختار المصبغة")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")
    for i, ln in enumerate(lines, 1):
        if not ln.get("product_id"):
            raise BusinessError(f"سطر {i}: اختار الصنف")
        _check_line(i, ln["kilos"], ln["count_tops"], ln["price"])

    with db.transaction() as cur:
        sys_no = _next_sys_no(cur, "purchases")
        cur.execute(
            "INSERT INTO purchases(sys_no, serial, doc_date, kind, supplier_id, "
            "warehouse_id, dyehouse_id, notes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
            "RETURNING id",
            (sys_no, serial or "", doc_date, kind, supplier_id,
             dest_id if kind == "ready" else None,
             dest_id if kind == "raw" else None, notes or ""))
        doc_id = cur.fetchone()["id"]
        prefix = "P" if kind == "ready" else "R"
        for i, ln in enumerate(lines, 1):
            lot_no = f"{prefix}{sys_no:04d}/{i}"
            kilos, count, price = D(ln["kilos"]), int(ln["count_tops"]), D(ln["price"])
            if kind == "ready":
                cur.execute(
                    "INSERT INTO lots(lot_no, product_id, color_id, stage, supplier_id, "
                    "warehouse_id, kilos, count_tops, kilos_available, count_available, "
                    "cost_per_kg) VALUES (%s,%s,%s,'ready',%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (lot_no, ln["product_id"], ln.get("color_id"), supplier_id, dest_id,
                     kilos, count, kilos, count, price))
            else:
                cur.execute(
                    "INSERT INTO lots(lot_no, product_id, color_id, stage, supplier_id, "
                    "dyehouse_id, kilos, count_tops, kilos_available, count_available, "
                    "cost_per_kg) VALUES (%s,%s,%s,'raw',%s,%s,%s,%s,0,0,%s) RETURNING id",
                    (lot_no, ln["product_id"], ln.get("color_id"), supplier_id, dest_id,
                     kilos, count, price))
            lot_id = cur.fetchone()["id"]
            if kind == "ready":
                # الجاهز بيدخل المخزن على طول: رصيد اللوط في المخزن ده
                cur.execute(
                    "INSERT INTO lot_stock(lot_id, warehouse_id, kilos, count_tops) "
                    "VALUES (%s,%s,%s,%s) ON CONFLICT (lot_id, warehouse_id) DO UPDATE "
                    "SET kilos = EXCLUDED.kilos, count_tops = EXCLUDED.count_tops",
                    (lot_id, dest_id, kilos, count))
            cur.execute(
                "INSERT INTO purchase_lines(doc_id, product_id, color_id, kilos, "
                "count_tops, price, lot_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, ln["product_id"], ln.get("color_id"), kilos, count, price, lot_id))
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= الاستلام من المصبغة (10) =================
def raw_lots_for_dyehouse(dyehouse_id):
    return db.query(
        "SELECT l.id, l.lot_no, l.kilos, l.count_tops, l.cost_per_kg, "
        "p.name AS product, c.name AS color "
        "FROM lots l JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE l.stage = 'raw' AND l.received = FALSE AND l.dyehouse_id = %s "
        "ORDER BY l.id", (dyehouse_id,))


def create_dye_receipt(doc_date, dyehouse_id, warehouse_id, serial, notes, lines):
    """lines: [{'lot_id','raw_kilos','finished_kilos','count_tops','dye_price','pack_price'}]"""
    if not dyehouse_id:
        raise BusinessError("اختار المصبغة")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي الشغل هيدخل فيه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = _next_sys_no(cur, "dye_receipts")
        cur.execute(
            "INSERT INTO dye_receipts(sys_no, serial, doc_date, dyehouse_id, warehouse_id, notes) "
            "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, dyehouse_id, warehouse_id, notes or ""))
        doc_id = cur.fetchone()["id"]

        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] != "raw":
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش خام")
            if lot["dyehouse_id"] != dyehouse_id:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} اتبعت لمصبغة تانية")
            if lot["received"]:
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} اتستلم قبل كده")

            raw_k = D(ln["raw_kilos"])
            fin_k = D(ln["finished_kilos"])
            count = int(ln["count_tops"])
            dye_p = D(ln["dye_price"])
            pack_p = D(ln["pack_price"])
            if raw_k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو الخام لازم يكون أكبر من صفر")

            # اللي رجع للمورد من اللوط ده ما ينفعش يتستلم من المصبغة
            cur.execute("SELECT COALESCE(SUM(kilos), 0) AS k, "
                        "COALESCE(SUM(count_tops), 0) AS c "
                        "FROM return_supplier_lines WHERE lot_id = %s", (lot["id"],))
            back = cur.fetchone()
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

            # تكلفة اللوط بعد الهدر: تكلفة الخام المتبقي + الصباغة + التعبئة،
            # على الكيلو النهائي (اللي رجع للمورد اتخصم من تكلفة الخام)
            raw_cost = base_k * D(lot["cost_per_kg"])
            dye_cost = raw_k * dye_p
            pack_cost = D(count) * pack_p
            total = raw_cost + dye_cost + pack_cost
            cost_per_kg = (total / fin_k).quantize(Decimal("0.0001"))

            cur.execute(
                "INSERT INTO dye_receipt_lines(doc_id, lot_id, raw_kilos, finished_kilos, "
                "count_tops, dye_price, pack_price, total_cost, cost_per_kg) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], raw_k, fin_k, count, dye_p, pack_p,
                 total.quantize(Decimal("0.01")), cost_per_kg))
            # اللون بيتحدد وقت الاستلام: الخام بيتشرى من غير لون وبيتصبغ هنا
            cur.execute(
                "UPDATE lots SET stage = 'dyed', received = TRUE, warehouse_id = %s, "
                "kilos_available = %s, count_available = %s, cost_per_kg = %s, "
                "color_id = COALESCE(%s, color_id) WHERE id = %s",
                (warehouse_id, fin_k, count, cost_per_kg, ln.get("color_id"),
                 lot["id"]))
            # الشغل النهائي بيدخل المخزن اللي اتختار في الإذن
            cur.execute(
                "INSERT INTO lot_stock(lot_id, warehouse_id, kilos, count_tops) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (lot_id, warehouse_id) DO UPDATE "
                "SET kilos = EXCLUDED.kilos, count_tops = EXCLUDED.count_tops",
                (lot["id"], warehouse_id, fin_k, count))
    return {"sys_no": sys_no, "doc_id": doc_id}


# ================= البيع (11) =================
def lots_for_sale(warehouse_id=None):
    """اللوطات اللي ينفع تتباع من المخزن ده — كل لوط برصيده في المخزن نفسه.
    اللوط اللي مش في المخزن المختار ما بيظهرش خالص."""
    if not warehouse_id:
        return []
    return db.query(
        "SELECT l.id, l.lot_no, s.kilos AS kilos_available, "
        "s.count_tops AS count_available, l.kilos_available AS lot_total, "
        "l.cost_per_kg, l.stage, s.warehouse_id, p.name AS product, "
        "c.name AS color, w.name AS warehouse "
        "FROM lot_stock s JOIN lots l ON l.id = s.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "JOIN warehouses w ON w.id = s.warehouse_id "
        "WHERE l.stage IN ('ready', 'dyed') AND s.warehouse_id = %s "
        "ORDER BY l.id", (warehouse_id,))


def create_sale(doc_date, customer_id, sales_rep_id, payment, serial, notes, lines,
                warehouse_id=None):
    """lines: [{'lot_id','kilos','count_tops','price'}] — كل سطر لوط واحد.
    warehouse_id: المخزن اللي البضاعة خرجت منه؛ لو موجود لازم كل سطر يكون من نفس المخزن."""
    if not customer_id:
        raise BusinessError("اختار العميل")
    if payment not in (CASH, CREDIT):
        raise BusinessError("اختار نقدي ولا آجل")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = _next_sys_no(cur, "sales_invoices")
        cur.execute(
            "INSERT INTO sales_invoices(sys_no, serial, doc_date, customer_id, "
            "sales_rep_id, warehouse_id, payment, notes, total) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,0) RETURNING id",
            (sys_no, serial or "", doc_date, customer_id, sales_rep_id,
             warehouse_id, payment, notes or ""))
        doc_id = cur.fetchone()["id"]
        total = Decimal("0")

        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] not in ("ready", "dyed"):
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} خام ولسه ما اتصبغش، البيع للمنتج الجاهز بس")
            # البيع من المخزن المختار بس: اللوط لازم يكون ليه رصيد في المخزن ده
            wh = warehouse_id
            if not wh:
                have = warehouses_of_lot(cur, lot["id"])
                if len(have) == 1:
                    wh = have[0]
                else:
                    raise BusinessError("اختار المخزن اللي البضاعة هتخرج منه")
            row = stock_row(cur, lot["id"], wh)
            if row is None:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} مش في المخزن اللي اخترته")
            kilos = D(ln["kilos"])
            count = int(ln["count_tops"])
            price = D(ln["price"])
            _check_line(i, kilos, count, price)

            available_k = D(row["kilos"])
            available_c = int(row["count_tops"])
            if kilos > available_k + OVERSELL_KG:
                raise BusinessError(
                    f"سطر {i}: أقصى كيلو ينفع تبيعه من اللوط {lot['lot_no']} دلوقتي "
                    f"هو {available_k + OVERSELL_KG} كيلو (المتاح {available_k}، "
                    f"والمسموح زيادة {OVERSELL_KG} كيلو)")
            if count > available_c:
                raise BusinessError(
                    f"سطر {i}: المتاح في اللوط {lot['lot_no']} هو {available_c} توب بس")

            cur.execute(
                "INSERT INTO sales_invoice_lines(doc_id, lot_id, warehouse_id, kilos, "
                "count_tops, price) VALUES (%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], wh, kilos, count, price))
            take_stock(cur, lot["id"], wh, kilos, count)
            total += kilos * price

        total = total.quantize(Decimal("0.01"))
        cur.execute("UPDATE sales_invoices SET total = %s WHERE id = %s", (total, doc_id))
    return {"sys_no": sys_no, "doc_id": doc_id, "total": total}


# ================= المستندات السابقة =================
def purchase_docs(kind, limit=200):
    return db.query(
        "SELECT p.id, p.sys_no, p.serial, p.doc_date, s.name AS party, "
        "COALESCE(w.name, d.name) AS dest, "
        "COALESCE(SUM(pl.kilos), 0) AS kilos, COALESCE(SUM(pl.count_tops), 0) AS count_tops, "
        "COALESCE(SUM(pl.kilos * pl.price), 0) AS total "
        "FROM purchases p JOIN suppliers s ON s.id = p.supplier_id "
        "LEFT JOIN warehouses w ON w.id = p.warehouse_id "
        "LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
        "LEFT JOIN purchase_lines pl ON pl.doc_id = p.id "
        "WHERE p.kind = %s GROUP BY p.id, s.name, w.name, d.name "
        "ORDER BY p.sys_no DESC LIMIT %s", (kind, limit))


def purchase_lines(doc_id):
    return db.query(
        "SELECT pl.kilos, pl.count_tops, pl.price, pl.kilos * pl.price AS total, "
        "p.name AS product, c.name AS color, l.lot_no "
        "FROM purchase_lines pl JOIN products p ON p.id = pl.product_id "
        "LEFT JOIN colors c ON c.id = pl.color_id "
        "LEFT JOIN lots l ON l.id = pl.lot_id "
        "WHERE pl.doc_id = %s ORDER BY pl.id", (doc_id,))


def dye_docs(limit=200):
    return db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, d.name AS party, w.name AS dest, "
        "COALESCE(SUM(l.raw_kilos), 0) AS raw_kilos, "
        "COALESCE(SUM(l.finished_kilos), 0) AS finished_kilos, "
        "COALESCE(SUM(l.count_tops), 0) AS count_tops, "
        "COALESCE(SUM(l.total_cost), 0) AS total "
        "FROM dye_receipts r JOIN dyehouses d ON d.id = r.dyehouse_id "
        "JOIN warehouses w ON w.id = r.warehouse_id "
        "LEFT JOIN dye_receipt_lines l ON l.doc_id = r.id "
        "GROUP BY r.id, d.name, w.name ORDER BY r.sys_no DESC LIMIT %s", (limit,))


def dye_lines(doc_id):
    return db.query(
        "SELECT l.raw_kilos, l.finished_kilos, l.count_tops, l.dye_price, l.pack_price, "
        "l.total_cost, l.cost_per_kg, lt.lot_no, p.name AS product, c.name AS color "
        "FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = lt.color_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))


def sale_docs(limit=200):
    return db.query(
        "SELECT i.id, i.sys_no, i.serial, i.doc_date, c.name AS party, "
        "COALESCE(w.name, '—') AS warehouse, "
        "COALESCE(r.name, '—') AS rep, "
        "CASE i.payment WHEN 'cash' THEN 'نقدي' ELSE 'آجل' END AS payment, "
        "COALESCE(SUM(l.kilos), 0) AS kilos, COALESCE(SUM(l.count_tops), 0) AS count_tops, "
        "i.total "
        "FROM sales_invoices i JOIN customers c ON c.id = i.customer_id "
        "LEFT JOIN sales_reps r ON r.id = i.sales_rep_id "
        "LEFT JOIN warehouses w ON w.id = i.warehouse_id "
        "LEFT JOIN sales_invoice_lines l ON l.doc_id = i.id "
        "GROUP BY i.id, c.name, r.name, w.name "
        "ORDER BY i.sys_no DESC LIMIT %s", (limit,))


def sale_lines(doc_id):
    return db.query(
        "SELECT l.kilos, l.count_tops, l.price, l.kilos * l.price AS total, "
        "lt.lot_no, p.name AS product, c.name AS color "
        "FROM sales_invoice_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = lt.color_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))


# ================= الكشوف =================
def suppliers_list():
    return db.query("SELECT id, name FROM suppliers ORDER BY name")


def dyehouses_list():
    return db.query("SELECT id, name FROM dyehouses ORDER BY name")


def customers_list():
    return db.query("SELECT id, name FROM customers ORDER BY name")


def reps_list():
    return db.query("SELECT id, name FROM sales_reps ORDER BY name")


def warehouses_list():
    return db.query("SELECT id, name FROM warehouses ORDER BY name")


def supplier_statement(supplier_id):
    """المشتريات والمرتجعات مع رصيد تراكمي (المرتجع بالسالب)."""
    return db.query(
        "SELECT * FROM ("
        "  SELECT p.doc_date, p.sys_no, p.serial, "
        "         CASE p.kind WHEN 'ready' THEN 'شراء جاهز' ELSE 'شراء خام' END AS kind, "
        "         COALESCE(w.name, d.name) AS dest, "
        "         SUM(pl.kilos) AS kilos, SUM(pl.count_tops) AS count_tops, "
        "         SUM(pl.kilos * pl.price) AS amount, 1 AS ord "
        "  FROM purchases p LEFT JOIN purchase_lines pl ON pl.doc_id = p.id "
        "  LEFT JOIN warehouses w ON w.id = p.warehouse_id "
        "  LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
        "  WHERE p.supplier_id = %s GROUP BY p.id, w.name, d.name "
        "  UNION ALL "
        "  SELECT r.doc_date, r.sys_no, r.serial, "
        "         CASE r.kind WHEN 'ready' THEN 'مرتجع جاهز' ELSE 'مرتجع خام' END, "
        "         '—', -SUM(rl.kilos), -SUM(rl.count_tops), -SUM(rl.kilos * rl.price), 2 "
        "  FROM returns_supplier r JOIN return_supplier_lines rl ON rl.doc_id = r.id "
        "  WHERE r.supplier_id = %s GROUP BY r.id "
        ") t ORDER BY doc_date, ord, sys_no", (supplier_id, supplier_id))


def dyehouse_statement(dyehouse_id):
    """اللي اتبعت للمصبغة (شراء خام أو تحويل من مصبغة تانية) + اللي رجع
    منها ومصاريفه + اللوطات اللي لسه عندها خام ومستنية الاستلام."""
    sent = db.query(
        "SELECT * FROM ("
        "  SELECT p.doc_date, p.sys_no, p.serial, l.lot_no, pr.name AS product, "
        "         c.name AS color, l.kilos, l.count_tops, l.stage, l.received, "
        "         l.dyehouse_id AS cur_dh, 1 AS ord "
        "  FROM purchases p JOIN purchase_lines pl ON pl.doc_id = p.id "
        "  JOIN lots l ON l.id = pl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE p.kind = 'raw' AND p.dyehouse_id = %s "
        "  UNION ALL "
        "  SELECT t.doc_date, t.sys_no, t.serial, l.lot_no, pr.name, c.name, "
        "         l.kilos, l.count_tops, l.stage, l.received, l.dyehouse_id, 2 "
        "  FROM dye_transfers t JOIN dye_transfer_lines tl ON tl.doc_id = t.id "
        "  JOIN lots l ON l.id = tl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE t.to_dyehouse_id = %s"
        ") t ORDER BY doc_date, ord, sys_no, lot_no", (dyehouse_id, dyehouse_id))
    received = db.query(
        "SELECT r.doc_date, r.sys_no, r.serial, l.lot_no, pr.name AS product, "
        "c.name AS color, rl.raw_kilos, rl.finished_kilos, rl.count_tops, "
        "rl.dye_price, rl.pack_price, rl.total_cost, rl.cost_per_kg, w.name AS warehouse "
        "FROM dye_receipts r JOIN dye_receipt_lines rl ON rl.doc_id = r.id "
        "JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id JOIN warehouses w ON w.id = r.warehouse_id "
        "WHERE r.dyehouse_id = %s ORDER BY r.doc_date, r.sys_no, rl.id", (dyehouse_id,))
    pending = db.query(
        "SELECT l.lot_no, pr.name AS product, c.name AS color, l.kilos, l.count_tops "
        "FROM lots l JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE l.dyehouse_id = %s AND l.stage = 'raw' AND l.kilos > 0 "
        "ORDER BY l.lot_no", (dyehouse_id,))
    return sent, received, pending


def customer_statement(customer_id):
    """الفواتير والمرتجعات (المرتجع بالسالب)."""
    return db.query(
        "SELECT * FROM ("
        "  SELECT i.doc_date, i.sys_no, i.serial, i.payment, "
        "         COALESCE(r.name, '—') AS rep, "
        "         SUM(l.kilos) AS kilos, SUM(l.count_tops) AS count_tops, "
        "         i.total AS total, 1 AS ord "
        "  FROM sales_invoices i LEFT JOIN sales_invoice_lines l ON l.doc_id = i.id "
        "  LEFT JOIN sales_reps r ON r.id = i.sales_rep_id "
        "  WHERE i.customer_id = %s GROUP BY i.id, r.name "
        "  UNION ALL "
        "  SELECT rc.doc_date, rc.sys_no, rc.serial, 'return', "
        "         COALESCE(r2.name, '—'), -SUM(rl.kilos), -SUM(rl.count_tops), "
        "         -rc.total, 2 "
        "  FROM returns_customer rc JOIN return_customer_lines rl ON rl.doc_id = rc.id "
        "  LEFT JOIN sales_reps r2 ON r2.id = rc.sales_rep_id "
        "  WHERE rc.customer_id = %s GROUP BY rc.id, r2.name "
        ") t ORDER BY doc_date, ord, sys_no", (customer_id, customer_id))


def rep_statement(rep_id):
    """فواتير المندوب ومرتجعات عملاه (المرتجع بالسالب)."""
    return db.query(
        "SELECT * FROM ("
        "  SELECT i.doc_date, i.sys_no, c.name AS customer, i.payment, "
        "         SUM(l.kilos) AS kilos, SUM(l.count_tops) AS count_tops, "
        "         i.total AS total, 1 AS ord "
        "  FROM sales_invoices i JOIN customers c ON c.id = i.customer_id "
        "  LEFT JOIN sales_invoice_lines l ON l.doc_id = i.id "
        "  WHERE i.sales_rep_id = %s GROUP BY i.id, c.name "
        "  UNION ALL "
        "  SELECT rc.doc_date, rc.sys_no, c2.name, 'return', -SUM(rl.kilos), "
        "         -SUM(rl.count_tops), -rc.total, 2 "
        "  FROM returns_customer rc JOIN customers c2 ON c2.id = rc.customer_id "
        "  JOIN return_customer_lines rl ON rl.doc_id = rc.id "
        "  WHERE rc.sales_rep_id = %s GROUP BY rc.id, c2.name "
        ") t ORDER BY doc_date, ord, sys_no", (rep_id, rep_id))


def warehouse_movements(warehouse_id):
    """حركة المخزن بالترتيب: شراء داخل، استلام مصبغة داخل، بيع خارج،
    مرتجع للمورد خارج، مرتجع من عميل داخل، تحويل خارج، تحويل داخل."""
    return db.query(
        "SELECT * FROM ("
        "  SELECT p.doc_date AS doc_date, 'شراء جاهز' AS kind, p.sys_no AS sys_no, "
        "         l.lot_no, pr.name AS product, c.name AS color, "
        "         pl.kilos AS k_in, 0::numeric AS k_out, pl.count_tops AS t_in, "
        "         0 AS t_out, 1 AS ord "
        "  FROM purchases p JOIN purchase_lines pl ON pl.doc_id = p.id "
        "  JOIN lots l ON l.id = pl.lot_id JOIN products pr ON pr.id = pl.product_id "
        "  LEFT JOIN colors c ON c.id = pl.color_id "
        "  WHERE p.kind = 'ready' AND p.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT r.doc_date, 'استلام مصبغة', r.sys_no, l.lot_no, pr.name, c.name, "
        "         rl.finished_kilos, 0::numeric, rl.count_tops, 0, 2 "
        "  FROM dye_receipts r JOIN dye_receipt_lines rl ON rl.doc_id = r.id "
        "  JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE r.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT i.doc_date, 'بيع', i.sys_no, l.lot_no, pr.name, c.name, "
        "         0::numeric, sl.kilos, 0, sl.count_tops, 3 "
        "  FROM sales_invoices i JOIN sales_invoice_lines sl ON sl.doc_id = i.id "
        "  JOIN lots l ON l.id = sl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE sl.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT rs.doc_date, 'مرتجع مورد', rs.sys_no, l.lot_no, pr.name, c.name, "
        "         0::numeric, rl.kilos, 0, rl.count_tops, 4 "
        "  FROM returns_supplier rs JOIN return_supplier_lines rl ON rl.doc_id = rs.id "
        "  JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE rs.kind = 'ready' AND rl.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT rc.doc_date, 'مرتجع عميل', rc.sys_no, l.lot_no, pr.name, c.name, "
        "         rl.kilos, 0::numeric, rl.count_tops, 0, 5 "
        "  FROM returns_customer rc JOIN return_customer_lines rl ON rl.doc_id = rc.id "
        "  JOIN lots l ON l.id = rl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE rl.warehouse_id = %s "
        "  UNION ALL "
        "  SELECT t.doc_date, 'تحويل خارج', t.sys_no, l.lot_no, pr.name, c.name, "
        "         0::numeric, tl.kilos, 0, tl.count_tops, 6 "
        "  FROM transfers t JOIN transfer_lines tl ON tl.doc_id = t.id "
        "  JOIN lots l ON l.id = tl.lot_id JOIN products pr ON pr.id = l.product_id "
        "  LEFT JOIN colors c ON c.id = l.color_id "
        "  WHERE t.from_warehouse_id = %s "
        "  UNION ALL "
        "  SELECT t.doc_date, 'تحويل داخل', t.sys_no, nl.lot_no, pr.name, c.name, "
        "         tl.kilos, 0::numeric, tl.count_tops, 0, 7 "
        "  FROM transfers t JOIN transfer_lines tl ON tl.doc_id = t.id "
        "  JOIN lots nl ON nl.id = tl.new_lot_id JOIN products pr ON pr.id = nl.product_id "
        "  LEFT JOIN colors c ON c.id = nl.color_id "
        "  WHERE t.to_warehouse_id = %s "
        ") m ORDER BY doc_date, ord, sys_no",
        (warehouse_id, warehouse_id, warehouse_id, warehouse_id, warehouse_id,
         warehouse_id, warehouse_id))


def warehouse_stock(warehouse_id):
    """أرصدة المخزن: كل لوط برصيده في المخزن ده هو، مش إجمالي اللوط."""
    return db.query(
        "SELECT l.lot_no, p.name AS product, c.name AS color, l.stage, "
        "s.kilos AS kilos_available, s.count_tops AS count_available, l.cost_per_kg, "
        "s.kilos * l.cost_per_kg AS value "
        "FROM lot_stock s JOIN lots l ON l.id = s.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE s.warehouse_id = %s AND (s.kilos <> 0 OR s.count_tops <> 0) "
        "ORDER BY l.lot_no", (warehouse_id,))
