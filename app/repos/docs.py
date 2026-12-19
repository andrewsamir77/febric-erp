"""أرقام المستندات الآلية وحالة المستند وإصداراته.

أسماء الجداول من قايمة مسموحة، وبتتحط في الاستعلام كـ Identifier (مفيش تجميع SQL).
"""

from psycopg2 import sql
from psycopg2.extras import Json

from app import db
from app.errors import NotFound

DOC_TABLES = {
    "purchases": "seq_purchases",
    "dye_receipts": "seq_dye_receipts",
    "sales_invoices": "seq_sales_invoices",
    "returns_supplier": "seq_returns_supplier",
    "returns_customer": "seq_returns_customer",
    "transfers": "seq_transfers",
    "dye_transfers": "seq_dye_transfers",
    "samples": "seq_samples",
    "receipts": "seq_receipts",
    "payments": "seq_payments",
    "cheques": "seq_cheques",
    "expenses": "seq_expenses",
    "partner_withdrawals": "seq_partner_withdrawals",
    "opening": "seq_opening",
    "yarn_purchases": "seq_yarn_purchases",
    "yarn_moves": "seq_yarn_moves",
    "mfg_orders": "seq_mfg_orders",
    "mfg_receipts": "seq_mfg_receipts",
    "mfg_returns": "seq_mfg_returns",
    "plan_orders": "seq_plan_orders",
    "shaping_sends": "seq_shaping_sends",
    "shaping_receipts": "seq_shaping_receipts",
    "adjustments": "seq_adjustments",
    "revaluations": "seq_revaluations",
    "dye_updates": "seq_dye_updates",
}

LINE_TABLES = {
    "purchases": "purchase_lines",
    "dye_receipts": "dye_receipt_lines",
    "sales_invoices": "sales_invoice_lines",
    "returns_supplier": "return_supplier_lines",
    "returns_customer": "return_customer_lines",
    "transfers": "transfer_lines",
    "dye_transfers": "dye_transfer_lines",
    "samples": "sample_lines",
    "mfg_orders": "manufacturing_order_lines",
    "mfg_receipts": "mfg_receipt_lines",
    "mfg_returns": "mfg_return_lines",
    "plan_orders": "plan_order_lines",
    "shaping_sends": "shaping_send_lines",
    "shaping_receipts": "shaping_receipt_lines",
    "adjustments": "adjustment_lines",
    "revaluations": "revaluation_lines",
    "dye_updates": "dye_update_items",
}

DOC_LABELS = {
    "purchases": "أمر الشراء",
    "dye_receipts": "إذن الاستلام من المصبغة",
    "sales_invoices": "فاتورة البيع",
    "returns_supplier": "مرتجع المورد",
    "returns_customer": "مرتجع العميل",
    "transfers": "التحويل بين المخازن",
    "dye_transfers": "التحويل بين المصابغ",
    "samples": "إذن عينة",
    "receipts": "سند قبض",
    "payments": "سند صرف",
    "cheques": "شيك",
    "expenses": "مصروف",
    "partner_withdrawals": "سحب شريك",
    "opening": "رصيد افتتاحي",
    "adjustments": "تسوية مخزون",
    "revaluations": "إعادة تقييم مخزون",
    "dye_updates": "تحديث إضافات وتجهيز",
}


def _check(table):
    if table not in DOC_TABLES:
        raise NotFound("نوع المستند غير معروف.")
    return table


def label(table):
    return DOC_LABELS.get(table, table)


def next_sys_no(cur, table):
    """الرقم الآلي من تسلسل قاعدة البيانات: ما يتكررش مع مستخدمين في نفس اللحظة."""
    _check(table)
    cur.execute("SELECT nextval(%s) AS n", (DOC_TABLES[table],))
    return cur.fetchone()["n"]


def header(cur, table, doc_id):
    _check(table)
    cur.execute(sql.SQL("SELECT * FROM {} WHERE id = %s").format(sql.Identifier(table)),
                (doc_id,))
    row = cur.fetchone()
    if row is None:
        raise NotFound(f"{DOC_LABELS[table]} رقم {doc_id} مش موجود.")
    return row


def lines(cur, table, doc_id):
    _check(table)
    cur.execute(sql.SQL("SELECT * FROM {} WHERE doc_id = %s ORDER BY id")
                .format(sql.Identifier(LINE_TABLES[table])), (doc_id,))
    return cur.fetchall()


def set_status(cur, table, doc_id, status, reason="", user_id=None):
    _check(table)
    cur.execute(
        sql.SQL("UPDATE {} SET status = %s, cancel_reason = %s, "
                "cancelled_at = CASE WHEN %s = 'cancelled' THEN now() ELSE cancelled_at END, "
                "cancelled_by = CASE WHEN %s = 'cancelled' THEN %s ELSE cancelled_by END, "
                "updated_at = now() WHERE id = %s")
        .format(sql.Identifier(table)),
        (status, reason or "", status, status, user_id, doc_id))


def bump_version(cur, table, doc_id):
    _check(table)
    cur.execute(sql.SQL("UPDATE {} SET version = version + 1, updated_at = now() "
                        "WHERE id = %s RETURNING version").format(sql.Identifier(table)),
                (doc_id,))
    return cur.fetchone()["version"]


def snapshot(cur, table, doc_id):
    """صورة كاملة من المستند وسطوره (للاحتفاظ بالنسخة القديمة عند التعديل)."""
    _check(table)
    cur.execute(sql.SQL("SELECT row_to_json(t) AS doc FROM {} t WHERE id = %s")
                .format(sql.Identifier(table)), (doc_id,))
    head = cur.fetchone()
    cur.execute(sql.SQL("SELECT json_agg(row_to_json(l)) AS lines FROM {} l WHERE doc_id = %s")
                .format(sql.Identifier(LINE_TABLES[table])), (doc_id,))
    body = cur.fetchone()
    return {"doc": head["doc"] if head else None,
            "lines": body["lines"] if body else None}


def save_version(cur, entity, entity_id, version, data, user_id=None):
    cur.execute(
        "INSERT INTO doc_versions(entity, entity_id, version, snapshot, user_id) "
        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (entity, entity_id, version) DO NOTHING",
        (entity, entity_id, version, Json(data), user_id))


def versions(entity, entity_id):
    return db.query(
        "SELECT version, created_at, user_id FROM doc_versions "
        "WHERE entity = %s AND entity_id = %s ORDER BY version", (entity, entity_id))
