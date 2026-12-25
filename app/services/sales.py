"""فاتورة البيع (شاشة 11)."""

from decimal import Decimal

from app import db
from app.errors import BusinessError
from app.money import D, money, price as price_of
from app.repos import docs, sales as repo
from app.services import audit, lock, entries, perm, stock
from app.services.purchases import CASH, CREDIT, OVERSELL_KG, _check_line



def pricing_screen_for(lot):
    """اسم شاشة التسعير اللي تتسعّر منها اللوط حسب حالته."""
    if lot.get("stage") == "raw" and not lot.get("received"):
        return "تسعير الخام"
    return "تسعير الجاهز"


def lots_for_sale(warehouse_id=None):
    return repo.lots_for_sale(warehouse_id)


def create_sale(doc_date, customer_id, sales_rep_id, payment, serial, notes, lines,
                warehouse_id=None, treasury_id=None):
    perm.require("sales_invoice", "add")
    lock.check(doc_date)
    if not customer_id:
        raise BusinessError("اختار العميل")
    if payment not in (CASH, CREDIT):
        raise BusinessError("اختار نقدي ولا آجل")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "sales_invoices")
        doc_id = repo.insert(cur, sys_no, serial, doc_date, customer_id, sales_rep_id,
                             warehouse_id, payment, notes, treasury_id)
        total = post_lines(cur, doc_id, lines, warehouse_id, doc_date)
        repo.set_total(cur, doc_id, total)
        entries.sale(cur, doc_id, doc_date, payment, customer_id, total,
                     doc_cost(cur, doc_id), f"{sys_no}/{serial}", treasury_id)
        audit.record(cur, "create", "sales_invoices", doc_id, f"{sys_no}/{serial}",
                     f"{len(lines)} سطر — إجمالي {money(total)}")
    return {"sys_no": sys_no, "doc_id": doc_id, "total": total}


def resolve_customer(customer_id, typed_name="", typed_code=None):
    """عميل الفاتورة: إما مختار من القايمة، أو اسم مكتوب في الخانة.

    الاسم اللي مش متسجل بيتسجل أوتوماتيك بكوده، واللي متسجل بيتاخد كوده.
    """
    if customer_id:
        return customer_id
    name = (typed_name or "").strip()
    if not name:
        raise BusinessError("اختار العميل")
    from app.services import codes as codes_svc
    return codes_svc.quick_customer(name, "", typed_code, screen="sales_invoice")


def post_lines(cur, doc_id, lines, warehouse_id, doc_date=None):
    """يرحّل سطور الفاتورة على المخزون ويرجع الإجمالي (بيتستخدم في الإضافة والتعديل)."""
    total = Decimal("0")
    for i, ln in enumerate(lines, 1):
        cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
        lot = cur.fetchone()
        if lot is None:
            raise BusinessError(f"سطر {i}: اللوط مش موجود")
        if lot["stage"] not in ("ready", "dyed"):
            raise BusinessError(
                f"سطر {i}: اللوط {lot['lot_no']} خام ولسه ما اتصبغش، البيع للمنتج الجاهز بس")
        if lot["status"] != "active":
            raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} ملغي، مينفعش تبيع منه")
        if lot["sale_price"] is None or D(lot["sale_price"]) <= 0:
            # قرار صاحب الشغل: اللوط اللي مالوش سعر بيع ما بيتباعش — ومينفعش
            # يتمّن بسعر التكلفة بدل سعر البيع.
            raise BusinessError(
                f"سطر {i}: اللوط {lot['lot_no']} لسه ما اتحددش سعره — "
                f"سعّره من شاشة {pricing_screen_for(lot)} الأول.")
        wh = warehouse_id
        if not wh:
            have = stock.warehouses_of_lot(cur, lot["id"])
            if len(have) == 1:
                wh = have[0]
            else:
                raise BusinessError("اختار المخزن اللي البضاعة هتخرج منه")
        kilos = D(ln["kilos"])
        count = int(ln["count_tops"])
        # السعر بييجي من سعر البيع المسجّل على اللوط نفسه — مش من التكلفة
        price = price_of(ln.get("price") or lot["sale_price"])
        if price <= 0:
            raise BusinessError(
                f"سطر {i}: اللوط {lot['lot_no']} لسه ما اتحددش سعر بيعه — "
                f"حدده من شاشة {pricing_screen_for(lot)} الأول قبل البيع.")
        _check_line(i, kilos, count, price)

        stock.check_available(cur, lot["id"], wh, kilos, count, lot["lot_no"],
                              allow_kilos=OVERSELL_KG)
        repo.insert_line(cur, doc_id, lot["id"], wh, kilos, count, price,
                         lot["cost_per_kg"])
        stock.post(cur, "sale", doc_id, lot["id"], wh, -kilos, -count,
                       doc_date=doc_date)
        total += kilos * price
    return money(total)


def doc_cost(cur, doc_id):
    """تكلفة البضاعة المباعة في الفاتورة (كيلو × تكلفة اللوط)."""
    # تكلفة السطر وقت البيع (محفوظة على السطر) — مش تكلفة اللوط الحالية
    cur.execute(
        "SELECT COALESCE(SUM(l.kilos * COALESCE(l.cost_per_kg, lt.cost_per_kg)), 0) AS c "
        "FROM sales_invoice_lines l JOIN lots lt ON lt.id = l.lot_id "
        "WHERE l.doc_id = %s", (doc_id,))
    return D(cur.fetchone()["c"])


def doc_header(doc_id):
    """هيدر فاتورة بيع للتعديل (من غير أي مبالغ)."""
    return repo.header(doc_id)


def sale_docs(limit=200):
    return perm.hide_money(repo.docs(limit))


def sale_lines(doc_id):
    return perm.hide_money(repo.lines(doc_id))


def last_price(customer_id, lot_id):
    """آخر سعر اتباع بيه للعميل — بيرجع None للي ما يشوفش الأسعار."""
    if not perm.can_see_prices():
        return None
    return repo.last_price(customer_id, lot_id)
