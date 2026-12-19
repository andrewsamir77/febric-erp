"""البيع بالعملات ومرتجعه (شاشتين 32 و33) وجدول أسعار الصرف.

• الفاتورة بالعملة بتتسجل في نفس جدول فواتير البيع، ومعاها العملة وسعر الصرف،
  والإجمالي بالجنيه = (كيلو × سعر الكيلو بالعملة) × سعر الصرف.
• القيد بالجنيه بسعر الفاتورة — مفيش أي قيد بعملة أجنبية.
• سعر الصرف بيتجاب من جدول الأسعار بتاريخ الفاتورة (آخر سعر في نفس اليوم أو قبله)،
  وممكن يتعدل في الفاتورة بصلاحية.
• المرتجع بيرجع بسعر صرف **الفاتورة الأصلية**، والكمية المرتجعة ما تزيدش عن اللي
  اتباع في الفاتورة دي.
"""

from decimal import Decimal

from app import db
from app.errors import BusinessError, NotAllowed
from app.money import D, money, price as price_of, qty
from app.repos import docs
from app.services import audit, entries, lock, perm, stock
from app.services.purchases import CASH, CREDIT, OVERSELL_KG

RATE_PLACES = Decimal("0.000001")


# ================= العملات وأسعار الصرف =================
def currencies(active_only=True):
    sql = "SELECT id, code, name, symbol, active FROM currencies"
    if active_only:
        sql += " WHERE active"
    return db.query(sql + " ORDER BY code")


def save_currency(code, name, symbol="", active=True, currency_id=None):
    perm.require("currencies", "edit")
    code = (code or "").strip().upper()
    name = (name or "").strip()
    if not code:
        raise BusinessError("اكتب كود العملة (زي USD).")
    if not name:
        raise BusinessError("اكتب اسم العملة.")
    with db.transaction() as cur:
        if currency_id:
            cur.execute("UPDATE currencies SET code = %s, name = %s, symbol = %s, "
                        "active = %s WHERE id = %s",
                        (code, name, symbol or "", bool(active), currency_id))
        else:
            cur.execute("INSERT INTO currencies(code, name, symbol, active) "
                        "VALUES (%s,%s,%s,%s) ON CONFLICT (code) DO UPDATE "
                        "SET name = EXCLUDED.name, symbol = EXCLUDED.symbol, "
                        "active = EXCLUDED.active RETURNING id",
                        (code, name, symbol or "", bool(active)))
            currency_id = cur.fetchone()["id"]
        audit.record(cur, "save", "currencies", currency_id, code, name)
    return currency_id


def rates(currency_id=None, limit=200):
    sql = ("SELECT r.id, r.rate_date, r.rate, c.code, c.name AS currency "
           "FROM fx_rates r JOIN currencies c ON c.id = r.currency_id")
    args = []
    if currency_id:
        sql += " WHERE r.currency_id = %s"
        args.append(currency_id)
    sql += " ORDER BY r.rate_date DESC, c.code LIMIT %s"
    args.append(limit)
    return db.query(sql, tuple(args))


def set_rate(rate_date, currency_id, rate):
    perm.require("currencies", "edit")
    if not currency_id:
        raise BusinessError("اختار العملة.")
    value = D(rate)
    if value <= 0:
        raise BusinessError("سعر الصرف لازم يكون أكبر من صفر.")
    with db.transaction() as cur:
        cur.execute(
            "INSERT INTO fx_rates(currency_id, rate_date, rate) VALUES (%s,%s,%s) "
            "ON CONFLICT (currency_id, rate_date) DO UPDATE SET rate = EXCLUDED.rate",
            (currency_id, rate_date, value))
        cur.execute("SELECT code FROM currencies WHERE id = %s", (currency_id,))
        code = cur.fetchone()["code"]
        audit.record(cur, "save", "fx_rates", currency_id, code,
                     f"{rate_date} — {value}")
    return value


def rate_on(currency_id, doc_date):
    """آخر سعر صرف للعملة في تاريخ الفاتورة أو قبله."""
    rows = db.query(
        "SELECT rate FROM fx_rates WHERE currency_id = %s AND rate_date <= %s "
        "ORDER BY rate_date DESC LIMIT 1", (currency_id, doc_date))
    return D(rows[0]["rate"]) if rows else None


# ================= فاتورة البيع بالعملة (شاشة 32) =================
def create_invoice(doc_date, customer_id, sales_rep_id, warehouse_id, payment, serial,
                   notes, currency_id, fx_rate, lines):
    perm.require("currency_sale", "add")
    lock.check(doc_date)
    if not customer_id:
        raise BusinessError("اختار العميل.")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي البضاعة هتخرج منه.")
    if payment not in (CASH, CREDIT):
        raise BusinessError("اختار نقدي ولا آجل.")
    if not currency_id:
        raise BusinessError("اختار العملة.")
    rate = D(fx_rate)
    if rate <= 0:
        raise BusinessError("سعر الصرف لازم يكون أكبر من صفر.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "sales_invoices")
        cur.execute(
            "INSERT INTO sales_invoices(sys_no, serial, doc_date, customer_id, "
            "sales_rep_id, warehouse_id, payment, notes, total, currency_id, fx_rate) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,0,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, customer_id, sales_rep_id, warehouse_id,
             payment, notes or "", currency_id, rate))
        doc_id = cur.fetchone()["id"]
        total_cur = Decimal("0")
        total_egp = Decimal("0")
        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            if lot["stage"] not in ("ready", "dyed"):
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش منتج جاهز.")
            if lot["status"] != "active":
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} ملغي.")
            if lot["cost_per_kg"] is None:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} لسه ما اتسعرش في المخزن.")
            kilos = D(ln.get("kilos") or 0)
            count = int(ln.get("count_tops") or 0)
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
            if count < 0:
                raise BusinessError(f"سطر {i}: العدد ما ينفعش يكون سالب.")
            price_cur = price_of(ln.get("price"))
            if price_cur <= 0:
                raise BusinessError(f"سطر {i}: سعر الكيلو لازم يكون أكبر من صفر.")
            price_egp = (price_cur * rate).quantize(Decimal("0.0001"))
            line_cur = money(kilos * price_cur)
            line_egp = money(kilos * price_egp)
            stock.check_available(cur, lot["id"], warehouse_id, kilos, count,
                                  lot["lot_no"], allow_kilos=OVERSELL_KG)
            cur.execute(
                "INSERT INTO sales_invoice_lines(doc_id, lot_id, warehouse_id, kilos, "
                "count_tops, price, price_currency) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], warehouse_id, kilos, count, price_egp, price_cur))
            stock.post(cur, "sale", doc_id, lot["id"], warehouse_id, -kilos, -count)
            total_cur += line_cur
            total_egp += line_egp
        cur.execute("UPDATE sales_invoices SET total = %s, total_currency = %s, "
                    "updated_at = now() WHERE id = %s",
                    (money(total_egp), money(total_cur), doc_id))
        cur.execute(
            "SELECT COALESCE(SUM(l.kilos * lt.cost_per_kg), 0) AS c "
            "FROM sales_invoice_lines l JOIN lots lt ON lt.id = l.lot_id "
            "WHERE l.doc_id = %s", (doc_id,))
        cost = D(cur.fetchone()["c"])
        label = f"{sys_no}/{serial}" if serial else str(sys_no)
        entries.sale(cur, doc_id, doc_date, payment, customer_id, total_egp, cost, label)
        audit.record(cur, "create", "sales_invoices", doc_id, label,
                     f"بيع بالعملة — {len(lines)} سطر — {money(total_cur)} "
                     f"× {rate} = {money(total_egp)}")
    return {"sys_no": sys_no, "doc_id": doc_id, "total_egp": money(total_egp),
            "total_currency": money(total_cur), "rate": rate}


def invoices(limit=200):
    return perm.hide_money(db.query(
        "SELECT i.id, i.sys_no, i.serial, i.doc_date, c.name AS customer, "
        "w.name AS warehouse, i.payment, cu.code AS currency, i.fx_rate, "
        "i.total_currency, i.total AS total_egp, "
        "COALESCE(sum(l.kilos), 0) AS kilos, COALESCE(sum(l.count_tops), 0) AS count_tops "
        "FROM sales_invoices i JOIN customers c ON c.id = i.customer_id "
        "JOIN warehouses w ON w.id = i.warehouse_id "
        "JOIN currencies cu ON cu.id = i.currency_id "
        "LEFT JOIN sales_invoice_lines l ON l.doc_id = i.id "
        "WHERE i.currency_id IS NOT NULL AND i.status = 'posted' "
        "GROUP BY i.id, c.name, w.name, cu.code ORDER BY i.id DESC LIMIT %s", (limit,)))


def invoice_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, l.lot_id, lt.lot_no, p.name AS product, c.name AS color, l.kilos, "
        "l.count_tops, l.price_currency, l.price, (l.kilos * l.price) AS total "
        "FROM sales_invoice_lines l JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = lt.color_id WHERE l.doc_id = %s ORDER BY l.id",
        (doc_id,)))


def open_invoices(customer_id=None):
    """فواتير العملة اللي ممكن يترجع منها (بيع بس، مش مرتجع)."""
    sql = ("SELECT i.id, i.sys_no, i.serial, i.doc_date, c.name AS customer, "
           "cu.code AS currency, i.fx_rate, i.total_currency "
           "FROM sales_invoices i JOIN customers c ON c.id = i.customer_id "
           "JOIN currencies cu ON cu.id = i.currency_id WHERE i.status = 'posted'")
    args = []
    if customer_id:
        sql += " AND i.customer_id = %s"
        args.append(customer_id)
    sql += " ORDER BY i.id DESC"
    return db.query(sql, tuple(args))


# ================= مرتجع البيع بالعملات (شاشة 33) =================
def create_return(doc_date, customer_id, invoice_id, warehouse_id, serial, notes, lines):
    perm.require("currency_return", "add")
    lock.check(doc_date)
    if not invoice_id:
        raise BusinessError("اختار الفاتورة اللي البضاعة هترجع منها.")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي البضاعة هترجع فيه.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")

    with db.transaction() as cur:
        cur.execute("SELECT * FROM sales_invoices WHERE id = %s", (invoice_id,))
        inv = cur.fetchone()
        if inv is None or inv["currency_id"] is None:
            raise BusinessError("الفاتورة دي مش فاتورة بيع بالعملة.")
        if customer_id and inv["customer_id"] != customer_id:
            raise BusinessError("الفاتورة دي لعميل تاني.")
        customer_id = inv["customer_id"]
        rate = D(inv["fx_rate"])
        sys_no = docs.next_sys_no(cur, "returns_customer")
        cur.execute(
            "INSERT INTO returns_customer(sys_no, serial, doc_date, customer_id, "
            "sales_rep_id, warehouse_id, notes, total, currency_id, fx_rate, invoice_id) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,0,%s,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, customer_id, inv["sales_rep_id"],
             warehouse_id, notes or "", inv["currency_id"], rate, invoice_id))
        doc_id = cur.fetchone()["id"]
        total_cur = Decimal("0")
        total_egp = Decimal("0")
        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود.")
            kilos = D(ln.get("kilos") or 0)
            count = int(ln.get("count_tops") or 0)
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
            price_cur = price_of(ln.get("price"))
            if price_cur < 0:
                raise BusinessError(f"سطر {i}: السعر ما ينفعش يكون سالب.")
            cur.execute(
                "SELECT COALESCE(SUM(l.kilos), 0) AS k, "
                "COALESCE(SUM(l.count_tops), 0) AS c FROM sales_invoice_lines l "
                "WHERE l.doc_id = %s AND l.lot_id = %s", (invoice_id, lot["id"]))
            sold = cur.fetchone()
            if D(sold["k"]) <= 0:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} مش في الفاتورة دي.")
            cur.execute(
                "SELECT COALESCE(SUM(l.kilos), 0) AS k, COALESCE(SUM(l.count_tops), 0) AS c "
                "FROM return_customer_lines l JOIN returns_customer r ON r.id = l.doc_id "
                "WHERE r.invoice_id = %s AND l.lot_id = %s AND r.status = 'posted'",
                (invoice_id, lot["id"]))
            back = cur.fetchone()
            left_k = D(sold["k"]) - D(back["k"])
            left_c = int(sold["c"]) - int(back["c"])
            if kilos > left_k:
                raise BusinessError(
                    f"سطر {i}: الباقي للرجوع من اللوط {lot['lot_no']} في الفاتورة دي "
                    f"{qty(left_k)} كيلو بس.")
            if count > left_c:
                raise BusinessError(
                    f"سطر {i}: الباقي للرجوع من اللوط {lot['lot_no']} {left_c} توب بس.")
            price_egp = (price_cur * rate).quantize(Decimal("0.0001"))
            line_cur = money(kilos * price_cur)
            line_egp = money(kilos * price_egp)
            stock.post(cur, "return_customer", doc_id, lot["id"], warehouse_id, kilos,
                       count, doc_line_id=lot["id"])
            cur.execute(
                "INSERT INTO return_customer_lines(doc_id, lot_id, warehouse_id, kilos, "
                "count_tops, price, price_currency, total) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (doc_id, lot["id"], warehouse_id, kilos, count, price_egp, price_cur,
                 line_egp))
            total_cur += line_cur
            total_egp += line_egp
        cur.execute("UPDATE returns_customer SET total = %s WHERE id = %s",
                    (money(total_egp), doc_id))
        cur.execute(
            "SELECT COALESCE(SUM(l.kilos * lt.cost_per_kg), 0) AS c "
            "FROM return_customer_lines l JOIN lots lt ON lt.id = l.lot_id "
            "WHERE l.doc_id = %s", (doc_id,))
        cost = D(cur.fetchone()["c"])
        label = f"{sys_no}/{serial}" if serial else str(sys_no)
        entries.customer_return(cur, doc_id, doc_date, customer_id, CREDIT,
                                money(total_egp), cost, label)
        audit.record(cur, "create", "returns_customer", doc_id, label,
                     f"مرتجع بيع بالعملة — {money(total_cur)} × {rate} = "
                     f"{money(total_egp)}")
    return {"sys_no": sys_no, "doc_id": doc_id, "total_egp": money(total_egp),
            "total_currency": money(total_cur), "rate": rate}


def returns_list(limit=200):
    return perm.hide_money(db.query(
        "SELECT r.id, r.sys_no, r.serial, r.doc_date, c.name AS customer, "
        "i.sys_no AS invoice_no, cu.code AS currency, r.fx_rate, "
        "r.total AS total_egp, COALESCE(sum(l.kilos), 0) AS kilos "
        "FROM returns_customer r JOIN customers c ON c.id = r.customer_id "
        "JOIN sales_invoices i ON i.id = r.invoice_id "
        "JOIN currencies cu ON cu.id = r.currency_id "
        "LEFT JOIN return_customer_lines l ON l.doc_id = r.id "
        "WHERE r.currency_id IS NOT NULL AND r.status = 'posted' "
        "GROUP BY r.id, c.name, i.sys_no, cu.code ORDER BY r.id DESC LIMIT %s",
        (limit,)))


def return_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, lt.lot_no, p.name AS product, l.kilos, l.count_tops, "
        "l.price_currency, l.price, l.total FROM return_customer_lines l "
        "JOIN lots lt ON lt.id = l.lot_id JOIN products p ON p.id = lt.product_id "
        "WHERE l.doc_id = %s ORDER BY l.id", (doc_id,)))
