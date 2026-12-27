"""التقارير الإضافية (§11): أرباح العملاء، التصنيع للمصابغ، الهالك، طرق الدفع،
متابعة الطلبات، تسويات المخازن، كارت الخامة، وحجم المبيعات.

كل تقرير بيرجع {"headers": [...], "rows": [[...]], "totals": [...]}.
فلتر التاريخ إجباري، وأي عمود تكلفة أو ربح بيتشال لغير صاحب صلاحية الأسعار.
"""

from datetime import date

from app import db
from app.errors import BusinessError
from app.money import D, money, qty
from app.services import perm


def _check(start, end):
    if not start or not end:
        raise BusinessError("فلتر التاريخ إجباري — من تاريخ وإلى تاريخ.")
    if start > end:
        raise BusinessError("تاريخ البداية بعد تاريخ النهاية.")


def _totals(rows, cols):
    """مجموع الأعمدة الرقمية اللي في cols (بترتيب الأعمدة)."""
    out = [""] * len(rows[0]) if rows else []
    for i, name in cols:
        total = D(0)
        for r in rows:
            total += D(r[i])
        out[i] = total
    return out


# ============ 1) أرباح كل عميل ============
def customer_profits(start, end, customer_id=None):
    _check(start, end)
    args = [start, end]
    where = ""
    if customer_id:
        # الفلتر على جدول العملاء في الاستعلام الخارجي (i جوّه الاستعلامات الفرعية)
        where = " AND c.id = %s"
    rows = db.query(
        "SELECT c.name AS customer, "
        "COALESCE(s.k, 0) - COALESCE(r.k, 0) AS kilos, "
        "COALESCE(s.v, 0) - COALESCE(r.v, 0) AS value, "
        "COALESCE(sc.c, 0) - COALESCE(rc.c, 0) AS cost, "
        "COALESCE(d.v, 0) AS discount "
        "FROM customers c "
        "LEFT JOIN (SELECT x.customer_id, sum(x.k) k, sum(x.v) v FROM ("
        "    SELECT i.customer_id, i.id, sum(l.kilos) k, "
        "           sum(l.kilos * l.price) - COALESCE(max(i.discount), 0) v "
        "    FROM sales_invoice_lines l JOIN sales_invoices i ON i.id = l.doc_id "
        "    WHERE i.status = 'posted' AND i.doc_date BETWEEN %s AND %s "
        "    GROUP BY i.customer_id, i.id) x GROUP BY 1) s ON s.customer_id = c.id "
        "LEFT JOIN (SELECT i.customer_id, sum(i.discount) v FROM sales_invoices i "
        "  WHERE i.status = 'posted' AND i.doc_date BETWEEN %s AND %s "
        "  GROUP BY 1) d ON d.customer_id = c.id "
        "LEFT JOIN (SELECT r.customer_id, sum(l.kilos) k, sum(l.kilos * l.price) v "
        "  FROM return_customer_lines l JOIN returns_customer r ON r.id = l.doc_id "
        "  WHERE r.status = 'posted' AND r.doc_date BETWEEN %s AND %s "
        "  GROUP BY 1) r ON r.customer_id = c.id "
        "LEFT JOIN (SELECT i.customer_id, "
        "  sum(l.kilos * COALESCE(l.cost_per_kg, lt.cost_per_kg)) c "
        "  FROM sales_invoice_lines l JOIN sales_invoices i ON i.id = l.doc_id "
        "  JOIN lots lt ON lt.id = l.lot_id "
        "  WHERE i.status = 'posted' AND i.doc_date BETWEEN %s AND %s "
        "  GROUP BY 1) sc ON sc.customer_id = c.id "
        "LEFT JOIN (SELECT r.customer_id, "
        "  sum(l.kilos * COALESCE(l.cost_per_kg, lt.cost_per_kg)) c "
        "  FROM return_customer_lines l JOIN returns_customer r ON r.id = l.doc_id "
        "  JOIN lots lt ON lt.id = l.lot_id "
        "  WHERE r.status = 'posted' AND r.doc_date BETWEEN %s AND %s "
        "  GROUP BY 1) rc ON rc.customer_id = c.id "
        # القوسين حوالين الشرط الأول ضروريين: من غيرهم الـ AND بتاع فلتر
        # العميل بيتعلّق على الجزء التاني بس (OR)، فالفلتر بيعدّي كل العملاء
        # اللي ليهم كيلو.
        "WHERE (COALESCE(s.k, 0) <> 0 OR COALESCE(s.v, 0) <> 0)" + where + " "
        "ORDER BY value DESC",
        (start, end, start, end, start, end, start, end, start, end) +
        ((customer_id,) if customer_id else ()))
    see = perm.can_see_prices()
    headers = ["العميل", "كيلو", "قيمة البيع (بعد الخصم)"]
    if see:
        headers += ["التكلفة", "الربح", "نسبة الربح %", "خصم على الفواتير"]
    out = []
    for r in rows:
        k, v, c = D(r["kilos"]), money(r["value"]), money(r["cost"])
        line = [r["customer"], qty(k), money(v)]
        if see:
            profit = money(D(v) - D(c))
            margin = (money(D(profit) * 100 / D(v)) if D(v) else money(0))
            line += [money(c), money(profit), margin, money(r["discount"])]
        out.append(line)
    cols = [(1,), (2,)][0]
    totals = ["الإجمالي", qty(sum((D(r[1]) for r in out), D(0))),
              money(sum((D(r[2]) for r in out), D(0)))]
    if see:
        totals += [money(sum((D(r[3]) for r in out), D(0))),
                   money(sum((D(r[4]) for r in out), D(0))), "",
                   money(sum((D(r[6]) for r in out), D(0)))]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 2) التصنيع لكل مصبغة ============
def dyehouse_manufacturing(start, end, dyehouse_id=None):
    _check(start, end)
    where, args = "", [start, end]
    if dyehouse_id:
        where = " AND r.dyehouse_id = %s"
        args.append(dyehouse_id)
    rows = db.query(
        "SELECT d.name AS dyehouse, count(DISTINCT r.id) AS docs, "
        "COALESCE(sum(l.raw_kilos), 0) AS in_k, COALESCE(sum(l.finished_kilos), 0) AS out_k, "
        "COALESCE(sum(l.raw_kilos - l.finished_kilos), 0) AS waste, "
        "COALESCE(sum(l.raw_kilos * COALESCE(l.dye_price, 0) "
        "  + l.count_tops * COALESCE(l.pack_price, 0)), 0) AS fees, "
        "COALESCE(sum(l.total_cost), 0) AS total "
        "FROM dye_receipts r JOIN dyehouses d ON d.id = r.dyehouse_id "
        "LEFT JOIN dye_receipt_lines l ON l.doc_id = r.id "
        "WHERE r.priced AND r.status = 'posted' AND r.doc_date BETWEEN %s AND %s" + where +
        " GROUP BY d.name ORDER BY out_k DESC", tuple(args))
    see = perm.can_see_prices()
    headers = ["المصبغة", "عدد الأذون", "كيلو داخل", "كيلو ناتج", "الهالك كيلو"]
    if see:
        headers += ["الأجرة", "إجمالي التكلفة", "متوسط تكلفة الكيلو"]
    out = []
    for r in rows:
        line = [r["dyehouse"], r["docs"], qty(r["in_k"]), qty(r["out_k"]),
                qty(D(r["waste"]))]
        if see:
            avg = (money(D(r["total"]) / D(r["out_k"])) if D(r["out_k"]) else money(0))
            line += [money(r["fees"]), money(r["total"]), avg]
        out.append(line)
    totals = ["الإجمالي", sum(r[1] for r in out),
              qty(sum((D(r[2]) for r in out), D(0))),
              qty(sum((D(r[3]) for r in out), D(0))),
              qty(sum((D(r[4]) for r in out), D(0)))]
    if see:
        totals += [money(sum((D(r[5]) for r in out), D(0))),
                   money(sum((D(r[6]) for r in out), D(0))), ""]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 3) الهالك ============
def waste(start, end):
    _check(start, end)
    rows = db.query(
        "SELECT d.name AS party, 'مصبغة' AS kind, count(DISTINCT r.id) AS docs, "
        "COALESCE(sum(l.raw_kilos), 0) AS in_k, COALESCE(sum(l.finished_kilos), 0) AS out_k, "
        "COALESCE(sum(l.raw_kilos - l.finished_kilos), 0) AS waste, "
        "COALESCE(sum((l.raw_kilos - l.finished_kilos) * lt.cost_per_kg), 0) AS waste_value "
        "FROM dye_receipts r JOIN dyehouses d ON d.id = r.dyehouse_id "
        "JOIN dye_receipt_lines l ON l.doc_id = r.id JOIN lots lt ON lt.id = l.lot_id "
        "WHERE r.priced AND r.status = 'posted' "
        "AND r.doc_date BETWEEN %s AND %s GROUP BY d.name "
        "ORDER BY waste DESC", (start, end))
    see = perm.can_see_prices()
    headers = ["الجهة", "النوع", "عدد المستندات", "الداخل", "الناتج", "الهالك كيلو",
               "نسبة الهالك %"]
    if see:
        headers.append("قيمة الهالك")
    out = []
    for r in rows:
        inn, outk = D(r["in_k"]), D(r["out_k"])
        pct = (money(D(r["waste"]) * 100 / inn) if inn else money(0))
        line = [r["party"], r["kind"], r["docs"], qty(inn), qty(outk),
                qty(D(r["waste"])), pct]
        if see:
            line.append(money(r["waste_value"]))
        out.append(line)
    return {"headers": headers, "rows": out,
            "totals": ["الإجمالي", "", sum(r[2] for r in out),
                       qty(sum((D(r[3]) for r in out), D(0))),
                       qty(sum((D(r[4]) for r in out), D(0))),
                       qty(sum((D(r[5]) for r in out), D(0))), "",
                       money(sum((D(r[7]) for r in out), D(0))) if see else None][:len(headers)]}


# ============ 4) طرق الدفع ============
def payment_methods(start, end):
    _check(start, end)
    rows = db.query(
        "SELECT 'فاتورة بيع' AS doc, i.payment AS method, count(*) AS docs, "
        "sum(i.total) AS value FROM sales_invoices i "
        "WHERE i.status = 'posted' AND i.doc_date BETWEEN %s AND %s "
        "GROUP BY i.payment "
        "UNION ALL "
        "SELECT 'سند قبض', rc.method, count(*), sum(rc.amount) FROM receipts rc "
        "WHERE rc.status = 'posted' AND rc.doc_date BETWEEN %s AND %s "
        "GROUP BY rc.method "
        "ORDER BY doc, method", (start, end, start, end))
    labels = {"cash": "نقدي", "credit": "آجل", "cheque": "شيك", "transfer": "تحويل"}
    out = [[r["doc"], labels.get(r["method"], r["method"]), r["docs"], money(r["value"])]
           for r in rows]
    return {"headers": ["المستند", "طريقة الدفع", "عدد المستندات", "القيمة"],
            "rows": out,
            "totals": ["الإجمالي", "", sum(r[2] for r in out),
                       money(sum((D(r[3]) for r in out), D(0)))]}


# ============ 6) متابعة الطلبات ============
def order_tracking(start, end, status=None):
    _check(start, end)
    where, args = "", [start, end]
    if status:
        where = " AND o.status = %s"
        args.append(status)
    rows = db.query(
        "SELECT o.sys_no, c.name AS customer, o.doc_date, o.due_date, o.status, "
        "COALESCE(sum(l.kilos), 0) AS requested "
        "FROM plan_orders o LEFT JOIN customers c ON c.id = o.customer_id "
        "LEFT JOIN plan_order_lines l ON l.doc_id = o.id "
        "WHERE o.doc_date BETWEEN %s AND %s" + where +
        " GROUP BY o.id, c.name ORDER BY o.id DESC", tuple(args))
    labels = {"open": "مفتوح", "done": "منفَّذ", "cancelled": "ملغي"}
    out = []
    for r in rows:
        # «المنفَّذ» كان بيتقاس من أوامر التصنيع؛ بعد ما التصنيع اتشال مبقاش فيه
        # قياس حقيقي، فبنعرض المطلوب والحالة بس بدل ما نحط رقم من عندنا.
        out.append([r["sys_no"], r["customer"] or "—", r["doc_date"],
                    r["due_date"] or "—", labels.get(r["status"], r["status"]),
                    qty(D(r["requested"]))])
    return {"headers": ["رقم الطلب", "العميل", "تاريخ الطلب", "تاريخ التسليم", "الحالة",
                        "الكيلو المطلوب"],
            "rows": out, "totals": None}


# ============ 6ب) متابعة الطلبات مجمع - عميل ============
def order_tracking_summary(start, end, status=None):
    """الطلبات مجمعة بالعميل: عدد الطلبات والكيلو المطلوب بس.

    مفيش عمود «منفَّذ» ولا أي قياس تنفيذ — الطلب ملوش علاقة بالمخزون بعد ما
    وحدة التصنيع اتشالت، فبنعرض اللي متسجل فعلًا: عدد الطلبات والكيلو المطلوب.
    """
    _check(start, end)
    where, args = "", [start, end]
    if status:
        where = " AND o.status = %s"
        args.append(status)
    rows = db.query(
        "SELECT COALESCE(c.name, '—') AS customer, count(DISTINCT o.id) AS orders, "
        "COALESCE(sum(l.kilos), 0) AS requested, "
        "COALESCE(sum(l.count_tops), 0) AS tops "
        "FROM plan_orders o LEFT JOIN customers c ON c.id = o.customer_id "
        "LEFT JOIN plan_order_lines l ON l.doc_id = o.id "
        "WHERE o.doc_date BETWEEN %s AND %s" + where +
        " GROUP BY 1 ORDER BY requested DESC", tuple(args))
    out = [[r["customer"], r["orders"], qty(D(r["requested"])),
            int(r["tops"] or 0)] for r in rows]
    return {"headers": ["العميل", "عدد الطلبات", "الكيلو المطلوب", "العدد"],
            "rows": out,
            "totals": ["الإجمالي", sum(r[1] for r in out),
                       qty(sum((D(r[2]) for r in out), D(0))),
                       sum(r[3] for r in out)]}


# ============ 7) تسويات المخازن ============
def stock_adjustments(start, end, warehouse_id=None):
    _check(start, end)
    where, args = "", [start, end]
    if warehouse_id:
        where = " AND a.warehouse_id = %s"
        args.append(warehouse_id)
    rows = db.query(
        "SELECT a.sys_no, a.doc_date, w.name AS warehouse, lt.lot_no, a.kind, "
        "l.kilos, l.value, a.reason_code, a.reason_text, "
        "COALESCE((SELECT al.username FROM audit_log al WHERE al.entity = 'adjustments' "
        "          AND al.entity_id = a.id ORDER BY al.id LIMIT 1), '') AS username "
        "FROM adjustments a JOIN warehouses w ON w.id = a.warehouse_id "
        "JOIN adjustment_lines l ON l.doc_id = a.id "
        "JOIN lots lt ON lt.id = l.lot_id "
        "WHERE a.doc_date BETWEEN %s AND %s" + where +
        " ORDER BY a.id DESC, l.id", tuple(args))
    from app.services.adjustment import KIND_LABEL, reason_label
    see = perm.can_see_prices()
    headers = ["الرقم", "التاريخ", "المخزن", "اللوط", "النوع", "كيلو", "السبب"]
    if see:
        headers.append("القيمة")
    headers.append("المستخدم")
    out = []
    for r in rows:
        line = [r["sys_no"], r["doc_date"], r["warehouse"], r["lot_no"],
                KIND_LABEL.get(r["kind"], r["kind"]), qty(r["kilos"]),
                reason_label(r["reason_code"])]
        if see:
            line.append(money(r["value"]))
        line.append(r["username"] or "—")
        out.append(line)
    return {"headers": headers, "rows": out, "totals": None}


# ============ 8) كارت الخامة ============
def material_card(product_id, start, end):
    _check(start, end)
    if not product_id:
        raise BusinessError("اختار الصنف.")
    lots = db.query(
        "SELECT l.id, l.lot_no, l.stage, l.status, l.kilos_available, l.cost_per_kg "
        "FROM lots l WHERE l.product_id = %s AND l.created_at::date BETWEEN %s AND %s "
        "ORDER BY l.lot_no", (product_id, start, end))
    out = []
    for lot in lots:
        moves = db.query(
            "SELECT doc_type, doc_id, kilos, count_tops, warehouse_id "
            "FROM stock_ledger WHERE lot_id = %s ORDER BY id", (lot["id"],))
        total = D(0)
        for m in moves:
            total += D(m["kilos"])
            out.append([lot["lot_no"], lot["stage"], m["doc_type"], m["warehouse_id"],
                        qty(m["kilos"]), m["count_tops"], qty(total)])
        if not moves:
            out.append([lot["lot_no"], lot["stage"], "—", "—", qty(0), 0,
                        qty(lot["kilos_available"])])
    see = perm.can_see_prices()
    headers = ["اللوط", "المرحلة", "نوع الحركة", "المخزن", "كيلو", "عدد", "الرصيد"]
    if see:
        headers.append("تكلفة الكيلو")
    if see:
        for i, row in enumerate(out):
            lot_no = row[0]
            cost = next((l["cost_per_kg"] for l in lots if l["lot_no"] == lot_no), 0)
            row.append(money(cost))
    return {"headers": headers, "rows": out, "totals": None}


# ============ 9) حجم المبيعات ============
def sales_volume(start, end, group="customer", customer_id=None, rep_id=None,
                 product_id=None):
    _check(start, end)
    where, args = "", [start, end]
    if customer_id:
        where += " AND i.customer_id = %s"
        args.append(customer_id)
    if rep_id:
        where += " AND i.sales_rep_id = %s"
        args.append(rep_id)
    if product_id:
        where += " AND lt.product_id = %s"
        args.append(product_id)
    groups = {
        "customer": ("c.name", "العميل"),
        "product": ("p.name", "الصنف"),
        "rep": ("COALESCE(sr.name, '—')", "المندوب"),
    }
    expr, label = groups.get(group, groups["customer"])
    rows = db.query(
        "SELECT " + expr + " AS name, sum(l.kilos) AS kilos, sum(l.count_tops) AS tops, "
        "sum(l.kilos * l.price) AS value, count(DISTINCT i.id) AS docs "
        "FROM sales_invoice_lines l JOIN sales_invoices i ON i.id = l.doc_id "
        "JOIN lots lt ON lt.id = l.lot_id JOIN products p ON p.id = lt.product_id "
        "LEFT JOIN customers c ON c.id = i.customer_id "
        "LEFT JOIN sales_reps sr ON sr.id = i.sales_rep_id "
        "WHERE i.status = 'posted' AND i.doc_date BETWEEN %s AND %s" + where +
        " GROUP BY 1 ORDER BY kilos DESC", tuple(args))
    out = [[r["name"] or "—", qty(r["kilos"]), r["tops"], money(r["value"]), r["docs"]]
           for r in rows]
    return {"headers": [label, "الكيلو", "العدد", "القيمة", "عدد الفواتير"],
            "rows": out,
            "totals": ["الإجمالي", qty(sum((D(r[1]) for r in out), D(0))),
                       sum(r[2] for r in out),
                       money(sum((D(r[3]) for r in out), D(0))),
                       sum(r[4] for r in out)]}


# ============ 10) قيمة النواقص ============
def shortages(min_kilos):
    """الأصناف اللي رصيدها المتاح أقل من الرقم اللي المستخدم بيكتبه (مفيش حد أدنى محفوظ)."""
    k = D(min_kilos)
    if k <= 0:
        raise BusinessError("اكتب رقم كيلو أكبر من صفر في خانة «أقل من».")
    rows = db.query(
        "SELECT p.name AS product, c.name AS color, "
        "COALESCE(sum(sb.kilos), 0) AS kilos, "
        "COALESCE(sum(sb.kilos * COALESCE(l.cost_per_kg, 0)), 0) AS value "
        "FROM products p LEFT JOIN lots l ON l.product_id = p.id AND l.status = 'active' "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "LEFT JOIN stock_balances sb ON sb.lot_id = l.id "
        "GROUP BY p.name, c.name ORDER BY kilos")
    see = perm.can_see_prices()
    headers = ["الصنف", "اللون", "الرصيد المتاح", "أقل من", "النقص كيلو"]
    if see:
        headers.append("قيمة النقص")
    out = []
    for r in rows:
        have = D(r["kilos"])
        if have >= k:
            continue
        short = k - have
        avg = (D(r["value"]) / have) if have else D(0)
        line = [r["product"], r["color"] or "—", qty(have), qty(k), qty(short)]
        if see:
            line.append(money(short * avg))
        out.append(line)
    return {"headers": headers, "rows": out, "totals": None}


REPORTS = [
    ("customer_profits", "أرباح كل عميل", customer_profits),
    ("dyehouse_manufacturing", "الصباغة والتجهيز مجمع - مصبغة",
     dyehouse_manufacturing),
    ("waste", "الهالك", waste),
    ("payment_methods", "طرق الدفع", payment_methods),
    ("order_tracking", "متابعة الطلبات مفصل", order_tracking),
    ("order_tracking_summary", "متابعة الطلبات مجمع - عميل",
     order_tracking_summary),
    ("stock_adjustments", "تسويات المخازن", stock_adjustments),
    ("material_card", "كارت الخامة", material_card),
    ("sales_volume", "حجم المبيعات", sales_volume),
    ("shortages", "قيمة النواقص", shortages),
]
