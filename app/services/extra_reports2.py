"""التقارير اللي كانت ناقصة من البرنامج القديم (الوارد، البيع بالعميل، المرتجع، النقل).

كل تقرير بيرجع {"headers", "rows", "totals"} زي باقي تقارير الشاشة، والقيمة
بتظهر للي معاه صلاحية الأسعار بس.
"""

from app import db
from app.money import D, qty
from app.services import perm


def _value_cols(see, label="القيمة"):
    return [label] if see else []


# ============ 1) الوارد مفصل (بالقيمة) ============
def incoming_detail(start, end):
    rows = db.query(
        "SELECT p.doc_date, p.sys_no, p.serial, s.name AS supplier, "
        "COALESCE(w.name, 'مصبغة: ' || d.name, '—') AS dest, "
        "pr.name AS product, COALESCE(c.name, '—') AS color, "
        "l.kilos, l.count_tops, l.price, "
        "(l.kilos * COALESCE(l.price, 0)) AS value, p.kind "
        "FROM purchases p JOIN purchase_lines l ON l.doc_id = p.id "
        "JOIN suppliers s ON s.id = p.supplier_id "
        "LEFT JOIN warehouses w ON w.id = p.warehouse_id "
        "LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
        "JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE p.status = 'posted' AND p.doc_date BETWEEN %s AND %s "
        "ORDER BY p.doc_date, p.id, l.id", (start, end))
    see = perm.can_see_prices()
    headers = ["التاريخ", "الرقم", "رقم المورد", "المورد", "الجهة",
               "الصنف", "اللون", "كيلو", "عدد"] + _value_cols(see, "سعر الكيلو")
    if see:
        headers.append("القيمة")
    out = []
    tk = D(0)
    tc = 0
    tv = D(0)
    for r in rows:
        line = [r["doc_date"], r["sys_no"], r["serial"] or "—", r["supplier"],
                r["dest"], r["product"], r["color"], qty(r["kilos"]),
                r["count_tops"]]
        if see:
            line += [qty(r["price"]), qty(r["value"])]
        out.append(line)
        tk += D(r["kilos"])
        tc += int(r["count_tops"] or 0)
        tv += D(r["value"] or 0)
    totals = ["الإجمالي", "", "", "", "", "", "", qty(tk), tc]
    if see:
        totals += ["", qty(tv)]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 2) الوارد مجمع - مورد / مخزن ============
def incoming_summary(start, end, by="supplier"):
    """الوارد مجمع: مرة بالمورد ومرة بالمخزن/المصبغة."""
    if by == "supplier":
        col, label = "s.name", "المورد"
        group = "s.name"
    else:
        col, label = "COALESCE(w.name, 'مصبغة: ' || d.name, '—')", "الجهة"
        group = "COALESCE(w.name, 'مصبغة: ' || d.name, '—')"
    sql = ("SELECT " + col + " AS party, count(DISTINCT p.id) AS docs, "
           "COALESCE(sum(l.kilos), 0) AS kilos, "
           "COALESCE(sum(l.count_tops), 0) AS tops, "
           "COALESCE(sum(l.kilos * COALESCE(l.price, 0)), 0) AS value "
           "FROM purchases p JOIN purchase_lines l ON l.doc_id = p.id "
           "JOIN suppliers s ON s.id = p.supplier_id "
           "LEFT JOIN warehouses w ON w.id = p.warehouse_id "
           "LEFT JOIN dyehouses d ON d.id = p.dyehouse_id "
           "WHERE p.status = 'posted' AND p.doc_date BETWEEN %s AND %s "
           "GROUP BY " + group + " ORDER BY value DESC")
    rows = db.query(sql, (start, end))
    see = perm.can_see_prices()
    headers = [label, "عدد المستندات", "كيلو", "عدد"] + _value_cols(see)
    out = []
    tk = D(0)
    tt = 0
    tv = D(0)
    for r in rows:
        line = [r["party"] or "—", r["docs"], qty(r["kilos"]), int(r["tops"] or 0)]
        if see:
            line.append(qty(r["value"]))
        out.append(line)
        tk += D(r["kilos"])
        tt += int(r["tops"] or 0)
        tv += D(r["value"] or 0)
    totals = ["الإجمالي", sum(r[1] for r in out), qty(tk), tt]
    if see:
        totals.append(qty(tv))
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 3) البيع مفصل - عميل ============
def sales_detail_by_customer(start, end):
    rows = db.query(
        "SELECT i.doc_date, i.sys_no, i.serial, cu.name AS customer, "
        "COALESCE(r.name, '—') AS rep, pr.name AS product, "
        "COALESCE(CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END, '—') AS color, l.lot_no, sl.kilos, sl.count_tops, "
        "sl.price, (sl.kilos * sl.price) AS total "
        "FROM sales_invoices i JOIN sales_invoice_lines sl ON sl.doc_id = i.id "
        "JOIN customers cu ON cu.id = i.customer_id "
        "LEFT JOIN sales_reps r ON r.id = i.sales_rep_id "
        "JOIN lots l ON l.id = sl.lot_id "
        "JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE i.status = 'posted' AND i.doc_date BETWEEN %s AND %s "
        "ORDER BY i.doc_date, i.id, sl.id", (start, end))
    see = perm.can_see_prices()
    headers = ["التاريخ", "الفاتورة", "رقم الفاتورة", "العميل", "المندوب", "الصنف",
               "اللون", "اللوط", "كيلو", "عدد"] + _value_cols(see, "سعر الكيلو")
    if see:
        headers.append("الإجمالي")
    out = []
    tk, tc, tv = D(0), 0, D(0)
    for r in rows:
        line = [r["doc_date"], r["sys_no"], r["serial"] or "—", r["customer"],
                r["rep"], r["product"], r["color"], r["lot_no"], qty(r["kilos"]),
                r["count_tops"]]
        if see:
            line += [qty(r["price"]), qty(r["total"])]
        out.append(line)
        tk += D(r["kilos"])
        tc += int(r["count_tops"] or 0)
        tv += D(r["total"] or 0)
    totals = ["الإجمالي", "", "", "", "", "", "", "", qty(tk), tc]
    if see:
        totals += ["", qty(tv)]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 4) البيع مجمع - عميل (وصافي بعد المرتجع) ============
def sales_summary_by_customer(start, end, net=True):
    rows = db.query(
        "SELECT cu.name AS customer, "
        "  (SELECT count(*) FROM sales_invoices i2 WHERE i2.customer_id = cu.id "
        "     AND i2.status = 'posted' AND i2.doc_date BETWEEN %s AND %s) AS docs, "
        "  COALESCE((SELECT sum(sl.kilos) FROM sales_invoice_lines sl "
        "     JOIN sales_invoices i3 ON i3.id = sl.doc_id "
        "     WHERE i3.customer_id = cu.id AND i3.status = 'posted' "
        "     AND i3.doc_date BETWEEN %s AND %s), 0) AS kilos, "
        "  COALESCE((SELECT sum(sl.count_tops) FROM sales_invoice_lines sl "
        "     JOIN sales_invoices i4 ON i4.id = sl.doc_id "
        "     WHERE i4.customer_id = cu.id AND i4.status = 'posted' "
        "     AND i4.doc_date BETWEEN %s AND %s), 0) AS tops, "
        "  COALESCE((SELECT sum(sl.kilos * sl.price) FROM sales_invoice_lines sl "
        "     JOIN sales_invoices i5 ON i5.id = sl.doc_id "
        "     WHERE i5.customer_id = cu.id AND i5.status = 'posted' "
        "     AND i5.doc_date BETWEEN %s AND %s), 0) AS sales_value, "
        "  COALESCE((SELECT sum(rl.kilos) FROM return_customer_lines rl "
        "     JOIN returns_customer rc ON rc.id = rl.doc_id "
        "     WHERE rc.customer_id = cu.id AND rc.doc_date BETWEEN %s AND %s), 0) "
        "     AS ret_kilos, "
        "  COALESCE((SELECT sum(rl.total) FROM return_customer_lines rl "
        "     JOIN returns_customer rc2 ON rc2.id = rl.doc_id "
        "     WHERE rc2.customer_id = cu.id AND rc2.doc_date BETWEEN %s AND %s), 0) "
        "     AS ret_value "
        "FROM customers cu "
        "WHERE EXISTS (SELECT 1 FROM sales_invoices i WHERE i.customer_id = cu.id "
        "   AND i.status = 'posted' AND i.doc_date BETWEEN %s AND %s) "
        "   OR EXISTS (SELECT 1 FROM returns_customer rc3 "
        "   WHERE rc3.customer_id = cu.id AND rc3.doc_date BETWEEN %s AND %s) "
        "ORDER BY sales_value DESC",
        (start, end) * 8)
    see = perm.can_see_prices()
    headers = ["العميل", "عدد الفواتير", "كيلو مباع", "عدد", "كيلو مرتجع"]
    if see:
        headers += ["قيمة البيع", "قيمة المرتجع"]
        if net:
            headers.append("الصافي")
    out = []
    for r in rows:
        line = [r["customer"], r["docs"], qty(r["kilos"]), int(r["tops"] or 0),
                qty(r["ret_kilos"])]
        if see:
            line += [qty(r["sales_value"]), qty(r["ret_value"])]
            if net:
                line.append(qty(D(r["sales_value"]) - D(r["ret_value"])))
        out.append(line)
    return {"headers": headers, "rows": out, "totals": None}


# ============ 5) المرتجع مفصل - عميل ============
def customer_returns(start, end):
    rows = db.query(
        "SELECT rc.doc_date, rc.sys_no, rc.serial, cu.name AS customer, "
        "w.name AS warehouse, pr.name AS product, COALESCE(CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END, '—') AS color, "
        "l.lot_no, rl.kilos, rl.count_tops, rl.price, rl.total "
        "FROM returns_customer rc JOIN return_customer_lines rl ON rl.doc_id = rc.id "
        "JOIN customers cu ON cu.id = rc.customer_id "
        "LEFT JOIN warehouses w ON w.id = rc.warehouse_id "
        "JOIN lots l ON l.id = rl.lot_id "
        "JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE rc.doc_date BETWEEN %s AND %s "
        "ORDER BY rc.doc_date, rc.id, rl.id", (start, end))
    see = perm.can_see_prices()
    headers = ["التاريخ", "الرقم", "رقم الإذن", "العميل", "المخزن", "الصنف",
               "اللون", "اللوط", "كيلو", "عدد"] + _value_cols(see, "سعر الكيلو")
    if see:
        headers.append("الإجمالي")
    out = []
    tk, tc, tv = D(0), 0, D(0)
    for r in rows:
        line = [r["doc_date"], r["sys_no"], r["serial"] or "—", r["customer"],
                r["warehouse"] or "—", r["product"], r["color"], r["lot_no"],
                qty(r["kilos"]), r["count_tops"]]
        if see:
            line += [qty(r["price"]), qty(r["total"])]
        out.append(line)
        tk += D(r["kilos"])
        tc += int(r["count_tops"] or 0)
        tv += D(r["total"] or 0)
    totals = ["الإجمالي", "", "", "", "", "", "", "", qty(tk), tc]
    if see:
        totals += ["", qty(tv)]
    return {"headers": headers, "rows": out, "totals": totals}


# ============ 6) النقل بين المخازن ============
def warehouse_transfers(start, end):
    rows = db.query(
        "SELECT t.doc_date, t.sys_no, t.serial, wf.name AS src, wt.name AS dst, "
        "l.lot_no, l2.lot_no AS new_lot_no, tl.kilos, tl.count_tops "
        "FROM transfers t JOIN transfer_lines tl ON tl.doc_id = t.id "
        "JOIN warehouses wf ON wf.id = t.from_warehouse_id "
        "JOIN warehouses wt ON wt.id = t.to_warehouse_id "
        "JOIN lots l ON l.id = tl.lot_id "
        "LEFT JOIN lots l2 ON l2.id = tl.new_lot_id "
        "WHERE t.doc_date BETWEEN %s AND %s "
        "ORDER BY t.doc_date, t.id, tl.id", (start, end))
    headers = ["التاريخ", "الرقم", "رقم الإذن", "من مخزن", "إلى مخزن", "اللوط",
               "اللوط الجديد", "كيلو", "عدد"]
    out = []
    tk, tc = D(0), 0
    for r in rows:
        out.append([r["doc_date"], r["sys_no"], r["serial"] or "—", r["src"],
                    r["dst"], r["lot_no"], r["new_lot_no"] or "—",
                    qty(r["kilos"]), r["count_tops"]])
        tk += D(r["kilos"])
        tc += int(r["count_tops"] or 0)
    return {"headers": headers, "rows": out,
            "totals": ["الإجمالي", "", "", "", "", "", "", qty(tk), tc]}


# ============ 7) مرتجع للمورد (وارد الخام / وارد الجاهز) ============
def supplier_returns(start, end, kind=None):
    """المرتجع للمورد: خام (راجع من عهدة المصبغة) أو جاهز (راجع من المخزن)."""
    where = ""
    args = [start, end]
    if kind in ("raw", "ready"):
        where = " AND rs.kind = %s"
        args.append(kind)
    rows = db.query(
        "SELECT rs.doc_date, rs.sys_no, rs.serial, rs.kind, s.name AS supplier, "
        "COALESCE(w.name, 'مصبغة: ' || d.name, '—') AS place, "
        "pr.name AS product, COALESCE(CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END, '—') AS color, l.lot_no, "
        "rl.kilos, rl.count_tops, rl.price, rl.total "
        "FROM returns_supplier rs "
        "JOIN return_supplier_lines rl ON rl.doc_id = rs.id "
        "JOIN suppliers s ON s.id = rs.supplier_id "
        "LEFT JOIN warehouses w ON w.id = rs.warehouse_id "
        "LEFT JOIN dyehouses d ON d.id = rs.dyehouse_id "
        "JOIN lots l ON l.id = rl.lot_id "
        "JOIN products pr ON pr.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE rs.doc_date BETWEEN %s AND %s" + where +
        " ORDER BY rs.doc_date, rs.id, rl.id", tuple(args))
    see = perm.can_see_prices()
    headers = ["التاريخ", "الرقم", "رقم الإذن", "النوع", "المورد", "الجهة", "الصنف",
               "اللون", "اللوط", "كيلو", "عدد"] + _value_cols(see, "سعر الكيلو")
    if see:
        headers.append("الإجمالي")
    out = []
    tk, tc, tv = D(0), 0, D(0)
    for r in rows:
        line = [r["doc_date"], r["sys_no"], r["serial"] or "—",
                "خام" if r["kind"] == "raw" else "جاهز", r["supplier"], r["place"],
                r["product"], r["color"], r["lot_no"], qty(r["kilos"]),
                r["count_tops"]]
        if see:
            line += [qty(r["price"]), qty(r["total"])]
        out.append(line)
        tk += D(r["kilos"])
        tc += int(r["count_tops"] or 0)
        tv += D(r["total"] or 0)
    totals = ["الإجمالي", "", "", "", "", "", "", "", "", qty(tk), tc]
    if see:
        totals += ["", qty(tv)]
    return {"headers": headers, "rows": out, "totals": totals}


# (المفتاح, العنوان, الدالة) — بتتضاف لقايمة التقارير في الشاشة
REPORTS2 = [
    ("incoming_detail", "الوارد مفصل (بالقيمة)",
     lambda s, e, _v=None: incoming_detail(s, e)),
    ("incoming_by_supplier", "الوارد مجمع - مورد",
     lambda s, e, _v=None: incoming_summary(s, e, "supplier")),
    ("incoming_by_warehouse", "الوارد مجمع - مخزن",
     lambda s, e, _v=None: incoming_summary(s, e, "warehouse")),
    ("sales_detail_customer", "البيع مفصل - عميل",
     lambda s, e, _v=None: sales_detail_by_customer(s, e)),
    ("sales_summary_customer", "البيع مجمع - عميل (صافي بعد المرتجع)",
     lambda s, e, _v=None: sales_summary_by_customer(s, e)),
    ("customer_returns", "المرتجع مفصل - عميل",
     lambda s, e, _v=None: customer_returns(s, e)),
    ("supplier_returns", "مرتجع للمورد (خام وجاهز)",
     lambda s, e, _v=None: supplier_returns(s, e)),
    ("warehouse_transfers", "النقل بين المخازن",
     lambda s, e, _v=None: warehouse_transfers(s, e)),
]
