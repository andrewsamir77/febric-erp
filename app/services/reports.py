"""الكشوف: الموردين والمصابغ والعملاء والمناديب والمخازن."""

from decimal import Decimal

from app import db
from app.money import D, money
from app.repos import codes, reports as repo, stock
from app.services import perm

# نوع المستند ← (جدول الرأس، وصف الحركة)
_DOCS = {
    "purchases": ("SELECT id, sys_no, serial FROM purchases WHERE id = ANY(%s)", "شراء"),
    "sales_invoices": ("SELECT id, sys_no, serial FROM sales_invoices WHERE id = ANY(%s)",
                       "فاتورة بيع"),
    "returns_supplier": ("SELECT id, sys_no, serial FROM returns_supplier "
                         "WHERE id = ANY(%s)", "مرتجع للمورد"),
    "returns_customer": ("SELECT id, sys_no, serial FROM returns_customer "
                         "WHERE id = ANY(%s)", "مرتجع من عميل"),
    "receipts": ("SELECT id, sys_no, serial FROM receipts WHERE id = ANY(%s)", "سند قبض"),
    "payments": ("SELECT id, sys_no, serial FROM payments WHERE id = ANY(%s)", "سند صرف"),
    "cheques": ("SELECT id, sys_no, serial FROM cheques WHERE id = ANY(%s)", "شيك"),
    "opening": ("SELECT id, sys_no, '' AS serial FROM opening_docs WHERE id = ANY(%s)",
                "رصيد افتتاحي"),
    "cost_corrections": ("SELECT id, sys_no, '' AS serial FROM cost_corrections "
                         "WHERE id = ANY(%s)", "تصحيح تكلفة"),
    "expenses": ("SELECT id, sys_no, serial FROM expenses WHERE id = ANY(%s)", "مصروف"),
    "partner_withdrawals": ("SELECT id, sys_no, serial FROM partner_withdrawals "
                            "WHERE id = ANY(%s)", "سحب شريك"),
    "samples": ("SELECT id, sys_no, serial FROM samples WHERE id = ANY(%s)", "عينة"),
}

_LINES_SQL = {
    "purchases": "SELECT doc_id, COALESCE(SUM(kilos), 0) AS k, "
                 "COALESCE(SUM(count_tops), 0) AS c FROM purchase_lines "
                 "WHERE doc_id = ANY(%s) GROUP BY doc_id",
    "sales_invoices": "SELECT doc_id, COALESCE(SUM(kilos), 0) AS k, "
                      "COALESCE(SUM(count_tops), 0) AS c FROM sales_invoice_lines "
                      "WHERE doc_id = ANY(%s) GROUP BY doc_id",
    "returns_supplier": "SELECT doc_id, COALESCE(SUM(kilos), 0) AS k, "
                        "COALESCE(SUM(count_tops), 0) AS c FROM return_supplier_lines "
                        "WHERE doc_id = ANY(%s) GROUP BY doc_id",
    "returns_customer": "SELECT doc_id, COALESCE(SUM(kilos), 0) AS k, "
                        "COALESCE(SUM(count_tops), 0) AS c FROM return_customer_lines "
                        "WHERE doc_id = ANY(%s) GROUP BY doc_id",
}

# المستند الملغي ما بيظهرش في الكشف (الأصل وعكسه بيتشالوا مع بعض)
_STATUS_SQL = {
    "cost_corrections": "SELECT id FROM cost_corrections WHERE id = ANY(%s) "
                        "AND status = 'cancelled'",
    "purchases": "SELECT id FROM purchases WHERE status = 'cancelled' AND id = ANY(%s)",
    "sales_invoices": "SELECT id FROM sales_invoices WHERE status = 'cancelled' "
                      "AND id = ANY(%s)",
    "returns_supplier": "SELECT id FROM returns_supplier WHERE status = 'cancelled' "
                        "AND id = ANY(%s)",
    "returns_customer": "SELECT id FROM returns_customer WHERE status = 'cancelled' "
                        "AND id = ANY(%s)",
}

_REP_SQL = {
    "sales_invoices": "SELECT d.id, COALESCE(r.name, '—') AS rep FROM sales_invoices d "
                      "LEFT JOIN sales_reps r ON r.id = d.sales_rep_id "
                      "WHERE d.id = ANY(%s)",
    "returns_customer": "SELECT d.id, COALESCE(r.name, '—') AS rep "
                        "FROM returns_customer d "
                        "LEFT JOIN sales_reps r ON r.id = d.sales_rep_id "
                        "WHERE d.id = ANY(%s)",
}


def _doc_info(rows):
    """أرقام المستندات والكميات والمناديب للسطور اللي جاية من القيود."""
    by_type = {}
    for r in rows:
        if r["source_id"] is None or r["source_type"] not in _DOCS:
            continue
        by_type.setdefault(r["source_type"], set()).add(r["source_id"])
    info, qty, reps, pays, cancelled = {}, {}, {}, {}, set()
    for source_type, ids in by_type.items():
        sql = _DOCS[source_type][0]
        for row in db.query(sql, (list(ids),)):
            info[(source_type, row["id"])] = (row["sys_no"], row["serial"] or "")
        sql = _LINES_SQL.get(source_type)
        if sql:
            for row in db.query(sql, (list(ids),)):
                qty[(source_type, row["doc_id"])] = (row["k"], row["c"])
        sql = _REP_SQL.get(source_type)
        if sql:
            for row in db.query(sql, (list(ids),)):
                reps[(source_type, row["id"])] = row["rep"]
        if source_type == "sales_invoices":
            for row in db.query("SELECT id, payment FROM sales_invoices "
                                "WHERE id = ANY(%s)", (list(ids),)):
                pays[(source_type, row["id"])] = row["payment"]
        elif source_type == "returns_customer":
            for doc_id in ids:
                pays[(source_type, doc_id)] = "return"
        sql = _STATUS_SQL.get(source_type)
        if sql:
            for row in db.query(sql, (list(ids),)):
                cancelled.add((source_type, row["id"]))
    return info, qty, reps, pays, cancelled


def party_ledger(party_type, party_id):
    """كشف حساب الطرف من القيود، برصيد جاري يطابق دليل الحسابات.

    للعميل: الرصيد = مدين − دائن (اللي عليه). للمورد والمصبغة: دائن − مدين
    (اللي ليهم).
    """
    rows = repo.party_ledger(party_type, party_id)
    info, qty, reps, pays, cancelled = _doc_info(rows)
    out = []
    balance = Decimal("0")
    for r in rows:
        if (r["source_type"], r["source_id"]) in cancelled:
            continue
        debit, credit = D(r["debit"]), D(r["credit"])
        amount = (debit - credit) if party_type == "customer" else (credit - debit)
        balance += amount
        sys_no, serial = info.get((r["source_type"], r["source_id"]), ("—", ""))
        k, c = qty.get((r["source_type"], r["source_id"]), ("", ""))
        kind = _DOCS.get(r["source_type"], (None, r["source_type"] or "قيد"))[1]
        if r["reverses_id"]:
            kind = "عكس قيد"
        if r["source_type"] == "opening":
            kind = "رصيد افتتاحي"
        out.append({
            "doc_date": r["entry_date"], "sys_no": sys_no, "serial": serial,
            "kind": kind, "dest": r["description"] or "—",
            "payment": pays.get((r["source_type"], r["source_id"]), ""),
            "kilos": k, "count_tops": c,
            "rep": reps.get((r["source_type"], r["source_id"]), "—"),
            "amount": money(amount), "total": money(amount),
            "debit": money(debit), "credit": money(credit),
            "balance": money(balance),
            "entry_id": r["entry_id"], "reverses_id": r["reverses_id"],
        })
    return out


def suppliers_list():
    return codes.suppliers()


def dyehouses_list():
    return codes.dyehouses()


def customers_list():
    return codes.customers()


def reps_list():
    return codes.reps()


def warehouses_list():
    return codes.warehouses()


def supplier_statement(supplier_id):
    return perm.hide_money(party_ledger("supplier", supplier_id))


def dyehouse_statement(dyehouse_id):
    return perm.hide_money(repo.dyehouse_statement(dyehouse_id))


def dyehouse_account(dyehouse_id):
    """كشف حساب المصبغة من القيود (الاستلام والمصاريف والسداد)."""
    return perm.hide_money(party_ledger("dyehouse", dyehouse_id))


def customer_statement(customer_id):
    return perm.hide_money(party_ledger("customer", customer_id))


def rep_statement(rep_id):
    return perm.hide_money(repo.rep_statement(rep_id))


def warehouse_movements(warehouse_id):
    return perm.hide_money(repo.warehouse_movements(warehouse_id))


def warehouse_stock(warehouse_id):
    return stock.warehouse_stock(warehouse_id)


def products_list():
    from app.services import codes
    return codes.active("products")


def colors_list():
    from app.services import codes
    return codes.active("colors")


def treasuries_list():
    """الخزائن المتاحة للاختيار في الفاتورة."""
    return codes.list_rows("treasuries")
