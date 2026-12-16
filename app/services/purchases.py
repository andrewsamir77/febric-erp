"""أوامر الشراء (شاشة 8 جاهز، وشاشة 9 خام)."""

from decimal import Decimal

from app import db
from app.errors import BusinessError
from app.money import D, money, price as price_of
from app.repos import docs, purchases as repo
from app.services import audit, perm, stock

OVERSELL_KG = Decimal("10")   # مسموح بالبيع لحد 10 كيلو زيادة عن المتاح
CASH = "cash"
CREDIT = "credit"


def _check_line(i, kilos, count, price, need_count=True):
    if D(kilos) <= 0:
        raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
    if need_count and int(count) <= 0:
        raise BusinessError(f"سطر {i}: العدد لازم يكون أكبر من صفر")
    if D(price) < 0:
        raise BusinessError(f"سطر {i}: السعر ما ينفعش يكون سالب")


def create_purchase(kind, doc_date, supplier_id, dest_id, serial, notes, lines):
    """kind = ready (منتج جاهز يدخل مخزن) أو raw (خام يروح مصبغة)."""
    if kind not in ("ready", "raw"):
        raise BusinessError("نوع أمر الشراء غير معروف")
    perm.require("po_ready" if kind == "ready" else "po_raw", "add")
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
        sys_no = docs.next_sys_no(cur, "purchases")
        doc_id = repo.insert(
            cur, sys_no, serial, doc_date, kind, supplier_id,
            dest_id if kind == "ready" else None,
            dest_id if kind == "raw" else None, notes)
        prefix = "P" if kind == "ready" else "R"
        for i, ln in enumerate(lines, 1):
            lot_no = f"{prefix}{sys_no:04d}/{i}"
            kilos, count, price = D(ln["kilos"]), int(ln["count_tops"]), price_of(ln["price"])
            lot_id = repo.insert_lot(
                cur, lot_no, ln["product_id"], ln.get("color_id"), kind, supplier_id,
                dest_id if kind == "ready" else None,
                dest_id if kind == "raw" else None,
                kilos, count,
                Decimal("0"), 0,
                price)
            if kind == "ready":
                # الجاهز بيدخل المخزن: الحركة بتتسجل في دفتر المخزون
                stock.post(cur, "purchase_ready", doc_id, lot_id, dest_id, kilos, count,
                           doc_line_id=lot_id)
            repo.insert_line(cur, doc_id, ln["product_id"], ln.get("color_id"), kilos,
                             count, price, lot_id)
        audit.record(cur, "create", "purchases", doc_id, f"{sys_no}/{serial}",
                     f"{'جاهز' if kind == 'ready' else 'خام'} — {len(lines)} سطر")
    return {"sys_no": sys_no, "doc_id": doc_id}


def purchase_docs(kind, limit=200):
    return perm.hide_money(repo.docs(kind, limit))


def purchase_lines(doc_id):
    return perm.hide_money(repo.lines(doc_id))
