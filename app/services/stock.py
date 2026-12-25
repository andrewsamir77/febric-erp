"""خدمة المخزون: التحقق من المتاح وترحيل الحركات في نفس المعاملة."""

from app.errors import StockError
from app.money import D, qty
from app.repos import stock as stock_repo


def available(cur, lot_id, warehouse_id):
    """المتاح من اللوط في المخزن ده (بيقفل الصف قبل القراءة)."""
    row = stock_repo.lock_balance(cur, lot_id, warehouse_id)
    return D(row["kilos"]), int(row["count_tops"])


def check_available(cur, lot_id, warehouse_id, kilos, count_tops, lot_no,
                    allow_kilos=0, allow_tops=0):
    """يتأكد إن الكمية متاحة، وإلا بيرمي رسالة عربية فيها اللوط والمتاح."""
    avail_k, avail_c = available(cur, lot_id, warehouse_id)
    if D(kilos) > avail_k + D(allow_kilos):
        raise StockError(
            f"الكمية المطلوبة أكبر من المتاح في اللوط {lot_no} "
            f"(المتاح {qty(avail_k)} كيلو).")
    if int(count_tops) > avail_c + int(allow_tops):
        raise StockError(
            f"العدد المطلوب أكبر من المتاح في اللوط {lot_no} "
            f"(المتاح {avail_c} توب).")
    return avail_k, avail_c


def post(cur, doc_type, doc_id, lot_id, warehouse_id, kilos, count_tops,
         doc_line_id=None, note="", doc_date=None):
    """حركة مخزن. لو اتبعت تاريخ المستند بيتفحص القفل هنا كمان — فأي مسار
    بيحرك مخزون بتاريخ مقفول بيترفض، مش الشاشة بس."""
    if doc_date:
        from app.services import lock as lock_svc
        lock_svc.check(doc_date)
    from app.services import context
    stock_repo.post(cur, doc_type, doc_id, lot_id, warehouse_id, kilos, count_tops,
                    user_id=context.user_id(), doc_line_id=doc_line_id, note=note)


def warehouses_of_lot(cur, lot_id):
    return stock_repo.warehouses_of_lot(cur, lot_id)


def balances_for_lot(lot_id):
    return stock_repo.balances_for_lot(lot_id)


def warehouse_stock(warehouse_id):
    return stock_repo.warehouse_stock(warehouse_id)


def lot_total(lot_id):
    return stock_repo.lot_total(lot_id)
