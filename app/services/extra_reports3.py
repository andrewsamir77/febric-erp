"""تقارير مطابقة قوايم البرنامج القديم — الدفعة التالتة.

الوارد مفصل - مورد/مخزن، المرتجع مجمع - عميل، البيع مفصل - طرق دفع،
التسوية مجمع - مخزن، التصنيع والتجهيز مفصل - مصبغة، والرصيد الافتتاحي مفصل/مجمع - مخزن.

كل تقرير بيرجع {"headers", "rows", "totals"} زي باقي تقارير الشاشة، وأي عمود
قيمة أو تكلفة بيظهر للي معاه صلاحية الأسعار بس. مفيش أي تعريف جديد هنا:
كل الأعمدة قيم متسجلة فعلًا في المستندات، والتجميع بس.
"""

from app import db
from app.money import D, money, qty
from app.services import perm
from app.services.extra_reports import _check
from app.services.extra_reports2 import _value_cols


# ============ 1) الوارد مفصل - مورد / الوارد مفصل - مخزن ============
def incoming_detail_grouped(start, end, by="supplier"):
    """نفس سطور «الوارد مفصل» بس مرتبة بالمورد أو بالجهة، ومجموع فرعي لكل طرف."""
    _check(start, end)
    if by == "supplier":
        group_expr, label = "s.name", "المورد"
    else:
        group_expr, label = "COALESCE(w.name, 'مصبغة: ' || d.name, '—')", "الجهة"
    rows = db.query(
        "SELECT " + group_expr + " AS grp, p.doc_date, p.sys_no, p.serial, "
        "s.name AS supplier, COALESCE(w.name, 'مصبغة: ' || d.name, '—') AS dest, "
        "pr.name AS product, COALESCE(c.name, '—') AS color, "
        "l.kilos, l.count_tops, l.price, (l.kilos * COALESCE(l.price, 0)) AS value "
        "FROM purchases p JOIN purchase_lines l ON l.doc_id = p.id "
        "JOIN suppliers s ON s.id = p.supplier_id "
        "LEFT JOIN warehouses w ON w.id = p.warehouse_id "
        "LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
        "JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE p.status = 'posted' AND p.doc_date BETWEEN %s AND %s "
        "ORDER BY " + group_expr + ", p.doc_date, p.id, l.id", (start, end))
    see = perm.can_see_prices()
    headers = ["التاريخ", "الرقم", "رقم المورد", "المورد", "الجهة", "الصنف", "اللون",
               "كيلو", "عدد"] + _value_cols(see, "سعر الكيلو")
    if see:
        headers.append("القيمة")
    out = []
    tk = D(0)
    tc = 0
    tv = D(0)
    cur = None
    gk = D(0)
    gc = 0
    gv = D(0)

    def subtotal():
        line = ["إجمالي: " + str(cur), "", "", "", "", "", "",
                qty(gk), gc]
        if see:
            line += ["", qty(gv)]
        return line

    for r in rows:
        if cur is not None and r["grp"] != cur:
            out.append(subtotal())
            gk, gc, gv = D(0), 0, D(0)
        cur = r["grp"]
        line = [r["doc_date"], r["sys_no"], r["serial"] or "—", r["supplier"],
                r["dest"], r["product"], r["color"], qty(r["kilos"]),
                int(r["count_tops"] or 0)]
        if see:
            line += [qty(r["price"]), qty(r["value"])]
        out.append(line)
        k = D(r["kilos"])
        v = D(r["value"] or 0)
        tk += k
        tc += int(r["count_tops"] or 0)
        tv += v
        gk += k
        gc += int(r["count_tops"] or 0)
        gv += v
    if cur is not None:
        out.append(subtotal())
    totals = ["الإجمالي", "", "", "", "", "", "", qty(tk), tc]
    if see:
        totals += ["", qty(tv)]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 2) المرتجع مجمع - عميل ============
def customer_returns_summary(start, end):
    _check(start, end)
    rows = db.query(
        "SELECT c.name AS customer, count(DISTINCT r.id) AS docs, "
        "COALESCE(sum(l.kilos), 0) AS kilos, "
        "COALESCE(sum(l.count_tops), 0) AS tops, "
        "COALESCE(sum(l.kilos * l.price), 0) AS value, "
        "COALESCE(sum(l.kilos * lt.cost_per_kg), 0) AS cost "
        "FROM returns_customer r JOIN customers c ON c.id = r.customer_id "
        "JOIN return_customer_lines l ON l.doc_id = r.id "
        "JOIN lots lt ON lt.id = l.lot_id "
        "WHERE r.status = 'posted' AND r.doc_date BETWEEN %s AND %s "
        "GROUP BY c.name ORDER BY value DESC", (start, end))
    see = perm.can_see_prices()
    headers = ["العميل", "عدد المستندات", "كيلو", "عدد"] + _value_cols(see)
    if see:
        headers.append("التكلفة")
    out = []
    for r in rows:
        line = [r["customer"], r["docs"], qty(r["kilos"]), int(r["tops"] or 0)]
        if see:
            line += [qty(r["value"]), money(r["cost"])]
        out.append(line)
    totals = ["الإجمالي", sum(r[1] for r in out),
              qty(sum((D(r[2]) for r in out), D(0))),
              sum(r[3] for r in out)]
    if see:
        totals += [qty(sum((D(r[4]) for r in out), D(0))),
                   money(sum((D(r[5]) for r in out), D(0)))]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 3) البيع مفصل - طرق دفع ============
def sales_detail_payment(start, end):
    """فواتير البيع مفصلة ومرتبة بطريقة الدفع، ومجموع لكل طريقة."""
    _check(start, end)
    rows = db.query(
        "SELECT i.payment AS method, i.doc_date, i.sys_no, c.name AS customer, "
        "i.total, i.status FROM sales_invoices i "
        "LEFT JOIN customers c ON c.id = i.customer_id "
        "WHERE i.status = 'posted' AND i.doc_date BETWEEN %s AND %s "
        "ORDER BY i.payment, i.doc_date, i.id", (start, end))
    labels = {"cash": "نقدي", "credit": "آجل", "cheque": "شيك", "transfer": "تحويل"}
    see = perm.can_see_prices()
    headers = ["التاريخ", "الرقم", "العميل", "طريقة الدفع"] + _value_cols(see, "القيمة")
    out = []
    cur = None
    gt = D(0)
    tt = D(0)
    cnt = 0

    def subtotal():
        line = ["إجمالي: " + labels.get(cur, cur), "", "", ""]
        if see:
            line.append(money(gt))
        return line

    for r in rows:
        if cur is not None and r["method"] != cur:
            out.append(subtotal())
            gt = D(0)
        cur = r["method"]
        line = [r["doc_date"], r["sys_no"], r["customer"] or "—",
                labels.get(r["method"], r["method"])]
        if see:
            line.append(money(r["total"]))
        out.append(line)
        gt += D(r["total"] or 0)
        tt += D(r["total"] or 0)
        cnt += 1
    if cur is not None:
        out.append(subtotal())
    totals = ["الإجمالي", f"{cnt} فاتورة", "", ""]
    if see:
        totals.append(money(tt))
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 4) التسوية مجمع - مخزن ============
def adjustments_summary(start, end):
    _check(start, end)
    rows = db.query(
        "SELECT w.name AS warehouse, count(DISTINCT a.id) AS docs, "
        "COALESCE(sum(CASE WHEN a.kind = 'increase' THEN l.kilos ELSE 0 END), 0) AS plus_k, "
        "COALESCE(sum(CASE WHEN a.kind = 'decrease' THEN l.kilos ELSE 0 END), 0) AS minus_k, "
        "COALESCE(sum(CASE WHEN a.kind = 'increase' THEN l.value ELSE -l.value END), 0) AS net_v "
        "FROM adjustments a JOIN warehouses w ON w.id = a.warehouse_id "
        "JOIN adjustment_lines l ON l.doc_id = a.id "
        "WHERE a.doc_date BETWEEN %s AND %s "
        "GROUP BY w.name ORDER BY docs DESC", (start, end))
    see = perm.can_see_prices()
    headers = ["المخزن", "عدد المستندات", "كيلو زيادة", "كيلو نقص", "صافي الكيلو"]
    if see:
        headers.append("صافي القيمة")
    out = []
    for r in rows:
        net = D(r["plus_k"]) - D(r["minus_k"])
        line = [r["warehouse"], r["docs"], qty(r["plus_k"]), qty(r["minus_k"]),
                qty(net)]
        if see:
            line.append(money(r["net_v"]))
        out.append(line)
    totals = ["الإجمالي", sum(r[1] for r in out),
              qty(sum((D(r[2]) for r in out), D(0))),
              qty(sum((D(r[3]) for r in out), D(0))),
              qty(sum((D(r[4]) for r in out), D(0)))]
    if see:
        totals.append(money(sum((D(r[5]) for r in out), D(0))))
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 5) التصنيع والتجهيز مفصل - مصبغة ============
def dye_detail(start, end):
    """كل إذن صباغة بسطوره: داخل، ناتج، هالك، أجرة، تكلفة."""
    _check(start, end)
    rows = db.query(
        "SELECT r.doc_date, r.sys_no, d.name AS dyehouse, lt.lot_no, "
        "pr.name AS product, COALESCE(CASE WHEN lt.stage = 'raw' THEN NULL ELSE c.name END, '—') AS color, "
        "l.raw_kilos, l.finished_kilos, l.dye_price, l.pack_price, l.count_tops, "
        "l.total_cost "
        "FROM dye_receipts r JOIN dyehouses d ON d.id = r.dyehouse_id "
        "JOIN dye_receipt_lines l ON l.doc_id = r.id "
        "JOIN lots lt ON lt.id = l.lot_id "
        "JOIN products pr ON pr.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = lt.color_id "
        "WHERE r.priced AND r.status = 'posted' "
        "AND r.doc_date BETWEEN %s AND %s "
        "ORDER BY d.name, r.doc_date, r.id, l.id", (start, end))
    see = perm.can_see_prices()
    headers = ["التاريخ", "الإذن", "المصبغة", "اللوط", "الصنف", "اللون",
               "كيلو داخل", "كيلو ناتج", "الهالك كيلو"]
    if see:
        headers += ["سعر الصباغة", "إجمالي التكلفة"]
    out = []
    tk = D(0)
    to = D(0)
    tw = D(0)
    tcost = D(0)
    for r in rows:
        waste = D(r["raw_kilos"]) - D(r["finished_kilos"])
        line = [r["doc_date"], r["sys_no"], r["dyehouse"], r["lot_no"],
                r["product"], r["color"], qty(r["raw_kilos"]),
                qty(r["finished_kilos"]), qty(waste)]
        if see:
            line += [money(r["dye_price"]), money(r["total_cost"])]
        out.append(line)
        tk += D(r["raw_kilos"])
        to += D(r["finished_kilos"])
        tw += waste
        tcost += D(r["total_cost"] or 0)
    totals = ["الإجمالي", "", "", "", "", "", qty(tk), qty(to), qty(tw)]
    if see:
        totals += ["", money(tcost)]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 6) الرصيد الافتتاحي مفصل - مخزن ============
def opening_detail(start, end, stage=None):
    """الافتتاحي بلوطه: المخزن، المرحلة، الصنف، اللون، الكيلو، العدد، التكلفة."""
    _check(start, end)
    where, args = "", [start, end]
    if stage:
        where = " AND lt.stage = %s"
        args.append(stage)
    rows = db.query(
        "SELECT d.doc_date, d.kind, COALESCE(w.name, '—') AS warehouse, lt.lot_no, "
        "lt.stage, pr.name AS product, COALESCE(CASE WHEN lt.stage = 'raw' THEN NULL ELSE c.name END, '—') AS color, "
        "l.kilos, l.count_tops, l.cost_per_kg, "
        "(COALESCE(l.kilos, 0) * COALESCE(l.cost_per_kg, 0)) AS value "
        "FROM opening_docs d JOIN opening_lines l ON l.doc_id = d.id "
        "JOIN lots lt ON lt.id = l.lot_id "
        "LEFT JOIN warehouses w ON w.id = lt.warehouse_id "
        "JOIN products pr ON pr.id = lt.product_id "
        "LEFT JOIN colors c ON c.id = lt.color_id "
        "WHERE d.doc_date BETWEEN %s AND %s" + where +
        " ORDER BY warehouse, pr.name, lt.lot_no", tuple(args))
    see = perm.can_see_prices()
    headers = ["التاريخ", "المخزن", "المرحلة", "الصنف", "اللون", "اللوط",
               "كيلو", "عدد"]
    if see:
        headers += ["تكلفة الكيلو", "القيمة"]
    out = []
    tk = D(0)
    tc = 0
    tv = D(0)
    for r in rows:
        line = [r["doc_date"], r["warehouse"],
                "جاهز" if r["stage"] == "ready" else "خام",
                r["product"], r["color"], r["lot_no"], qty(r["kilos"]),
                int(r["count_tops"] or 0)]
        if see:
            line += [money(r["cost_per_kg"]), money(r["value"])]
        out.append(line)
        tk += D(r["kilos"] or 0)
        tc += int(r["count_tops"] or 0)
        tv += D(r["value"] or 0)
    totals = ["الإجمالي", "", "", "", "", "", qty(tk), tc]
    if see:
        totals += ["", money(tv)]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 7) الرصيد الافتتاحي مجمع - مخزن ============
def opening_summary(start, end, stage=None):
    _check(start, end)
    where, args = "", [start, end]
    if stage:
        where = " AND lt.stage = %s"
        args.append(stage)
    rows = db.query(
        "SELECT COALESCE(w.name, '—') AS warehouse, "
        "CASE WHEN lt.stage = 'ready' THEN 'جاهز' ELSE 'خام' END AS stage_label, "
        "count(DISTINCT lt.id) AS lots, COALESCE(sum(l.kilos), 0) AS kilos, "
        "COALESCE(sum(l.count_tops), 0) AS tops, "
        "COALESCE(sum(COALESCE(l.kilos, 0) * COALESCE(l.cost_per_kg, 0)), 0) AS value "
        "FROM opening_docs d JOIN opening_lines l ON l.doc_id = d.id "
        "JOIN lots lt ON lt.id = l.lot_id "
        "LEFT JOIN warehouses w ON w.id = lt.warehouse_id "
        "WHERE d.doc_date BETWEEN %s AND %s" + where +
        " GROUP BY 1, 2 ORDER BY 1, 2", tuple(args))
    see = perm.can_see_prices()
    headers = ["المخزن", "المرحلة", "عدد اللوطات", "كيلو", "عدد"]
    if see:
        headers.append("القيمة")
    out = []
    for r in rows:
        line = [r["warehouse"], r["stage_label"], r["lots"], qty(r["kilos"]),
                int(r["tops"] or 0)]
        if see:
            line.append(money(r["value"]))
        out.append(line)
    totals = ["الإجمالي", "", sum(r[2] for r in out),
              qty(sum((D(r[3]) for r in out), D(0))),
              sum(r[4] for r in out)]
    if see:
        totals.append(money(sum((D(r[5]) for r in out), D(0))))
    return {"headers": headers, "rows": out, "totals": totals}


REPORTS3 = [
    ("incoming_detail_supplier", "الوارد مفصل - مورد",
     lambda s, e, _v=None: incoming_detail_grouped(s, e, "supplier")),
    ("incoming_detail_warehouse", "الوارد مفصل - مخزن",
     lambda s, e, _v=None: incoming_detail_grouped(s, e, "warehouse")),
    ("customer_returns_summary", "المرتجع مجمع - عميل",
     lambda s, e, _v=None: customer_returns_summary(s, e)),
    ("sales_detail_payment", "البيع مفصل - طرق دفع",
     lambda s, e, _v=None: sales_detail_payment(s, e)),
    ("adjustments_summary", "التسوية مجمع - مخزن",
     lambda s, e, _v=None: adjustments_summary(s, e)),
    ("dye_detail", "الصباغة والتجهيز مفصل - مصبغة",
     lambda s, e, _v=None: dye_detail(s, e)),
    ("opening_detail", "الرصيد الافتتاحي مفصل - مخزن",
     lambda s, e, _v=None: opening_detail(s, e)),
    ("opening_summary", "الرصيد الافتتاحي مجمع - مخزن",
     lambda s, e, _v=None: opening_summary(s, e)),
    ("opening_detail_ready", "الرصيد الافتتاحي للجاهز مفصل - مخزن",
     lambda s, e, _v=None: opening_detail(s, e, "ready")),
]
