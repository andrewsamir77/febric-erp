"""المرتجعات (12 مورد خام، 13 مورد جاهز، 14 عميل)."""

from decimal import Decimal

from app import db
from app.errors import BusinessError
from app.money import D, money
from app.repos import docs, returns as repo
from app.services import lock, audit, lock, entries, perm, stock


# ================= 12 و 13: مرتجع للمورد =================
def _purchase_price(cur, lot):
    """سعر الشراء الأصلي للوط من أمر الشراء اللي عمله (مش تكلفته الحالية).

    اللوط الفرعي (باقي خام أو تقسيم) ملوش أمر شراء، فبنطلع للوط الأصلي.
    """
    lot_id = lot["id"]
    for _ in range(20):
        cur.execute("SELECT price FROM purchase_lines WHERE lot_id = %s "
                    "AND price IS NOT NULL ORDER BY id LIMIT 1", (lot_id,))
        row = cur.fetchone()
        if row and row["price"] is not None:
            return D(row["price"])
        cur.execute("SELECT parent_lot_id FROM lots WHERE id = %s", (lot_id,))
        up = cur.fetchone()
        if not up or not up["parent_lot_id"] or up["parent_lot_id"] == lot_id:
            return None
        lot_id = up["parent_lot_id"]
    return None


def _sale_line(cur, lot_id, customer_id):
    """سطر الفاتورة اللي العميل اشترى بيه اللوط ده (الأحدث)."""
    cur.execute(
        "SELECT sl.id, sl.price FROM sales_invoice_lines sl "
        "JOIN sales_invoices si ON si.id = sl.doc_id "
        "WHERE sl.lot_id = %s AND si.customer_id = %s "
        "ORDER BY sl.id DESC LIMIT 1", (lot_id, customer_id))
    return cur.fetchone()


def dyehouses_with_lots(supplier_id):
    return repo.dyehouses_with_lots(supplier_id)


def lots_for_supplier_return(kind, supplier_id, place_id=None):
    return repo.lots_for_supplier_return(kind, supplier_id, place_id)


def create_supplier_return(kind, doc_date, supplier_id, serial, notes, lines,
                           dyehouse_id=None, warehouse_id=None):
    if kind not in ("ready", "raw"):
        raise BusinessError("نوع المرتجع غير معروف")
    perm.require("ret_supplier_ready" if kind == "ready" else "ret_supplier_raw", "add")
    lock.check(doc_date)
    if not supplier_id:
        raise BusinessError("اختار المورد")
    if kind == "raw" and not dyehouse_id:
        raise BusinessError("اختار المصبغة اللي الخام راجع منها")
    if kind == "ready" and not warehouse_id:
        raise BusinessError("اختار المخزن اللي البضاعة هتخرج منه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "returns_supplier")
        doc_id = repo.insert_supplier(
            cur, sys_no, serial, doc_date, kind, supplier_id,
            dyehouse_id if kind == "raw" else None,
            warehouse_id if kind == "ready" else None, notes)
        total = Decimal("0")
        stock_value = Decimal("0")

        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["supplier_id"] != supplier_id:
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} لمورد تاني")
            if kind == "raw" and lot["dyehouse_id"] != dyehouse_id:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} مش عند المصبغة اللي اخترتها")
            kilos = D(ln["kilos"])
            count = int(ln["count_tops"])
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            if count < 0:
                raise BusinessError(f"سطر {i}: العدد ما ينفعش يكون سالب")
            # قرار العميل (25 ديسمبر): المرتجع بسعر الشراء الأصلي — «اتشرى
            # بجنيه يرجع بجنيه» — مش بتكلفة اللوط الحالية. الفرق بين سعر الشراء
            # وتكلفة اللوط (تقييم/إضافات) بيتحمل على 5200.
            if lot["cost_per_kg"] is None or D(lot["cost_per_kg"]) <= 0:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} سعره لسه ما اتحددش — "
                    "سعّر أمر الشراء الأول علشان مبلغ المرتجع يتحسب صح.")
            price = _purchase_price(cur, lot)
            if price is None:
                price = D(lot["cost_per_kg"])
            stock_value += money(kilos * D(lot["cost_per_kg"]))

            if kind == "ready":
                if lot["stage"] != "ready":
                    raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش منتج جاهز")
                stock.check_available(cur, lot["id"], warehouse_id, kilos, count,
                                      lot["lot_no"])
                stock.post(cur, "return_supplier_ready", doc_id, lot["id"], warehouse_id,
                           -kilos, -count, doc_line_id=lot["id"], doc_date=doc_date)
            else:
                if lot["stage"] != "raw" or lot["received"]:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} مش خام مستني عند المصبغة")
                # رصيد اللوط عند المصبغة بينقص بالمرتجع نفسه (الخام مش في
                # دفتر المخزون، فالكيلو بيتخصم من اللوط على طول).
                left_k = D(lot["kilos"])
                left_c = int(lot["count_tops"])
                if kilos > left_k:
                    raise BusinessError(
                        f"سطر {i}: المتبقي من اللوط {lot['lot_no']} عند المصبغة "
                        f"{left_k} كيلو بس")
                if count > left_c:
                    raise BusinessError(
                        f"سطر {i}: المتبقي من اللوط {lot['lot_no']} عند المصبغة "
                        f"{left_c} توب بس")
                cur.execute("UPDATE lots SET kilos = kilos - %s, count_tops = count_tops - %s "
                            "WHERE id = %s", (kilos, count, lot["id"]))

            line_total = money(kilos * price)
            total += line_total
            repo.insert_supplier_line(cur, doc_id, lot["id"],
                                      warehouse_id if kind == "ready" else None,
                                      kilos, count, price, line_total)

        repo.set_supplier_total(cur, doc_id, total)
        entries.supplier_return(cur, doc_id, doc_date, supplier_id, total, kind,
                                f"{sys_no}/{serial}", stock_value=stock_value)
        audit.record(cur, "create", "returns_supplier", doc_id, f"{sys_no}/{serial}",
                     f"{kind} — {len(lines)} سطر — {money(total)}")
    return {"sys_no": sys_no, "doc_id": doc_id, "total": total}


# ================= 14: مرتجع من العميل =================
def lots_for_customer_return(customer_id):
    return repo.lots_for_customer_return(customer_id)


def resolve_return_customer(customer_id, typed_name="", typed_code=None):
    """عميل مرتجع العميل: مختار من القايمة أو اسم جديد بيتسجل بكوده."""
    if customer_id:
        return customer_id
    name = (typed_name or "").strip()
    if not name:
        raise BusinessError("اختار العميل")
    from app.services import codes as codes_svc
    return codes_svc.quick_customer(name, "", typed_code, screen="ret_customer")


def create_customer_return(doc_date, customer_id, sales_rep_id, serial, notes, lines,
                           warehouse_id=None):
    perm.require("ret_customer", "add")
    lock.check(doc_date)
    if not customer_id:
        raise BusinessError("اختار العميل")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي البضاعة هترجع فيه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "returns_customer")
        doc_id = repo.insert_customer(cur, sys_no, serial, doc_date, customer_id,
                                      sales_rep_id, warehouse_id, notes)
        total = Decimal("0")

        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] not in ("ready", "dyed"):
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش منتج جاهز")
            kilos = D(ln["kilos"])
            count = int(ln["count_tops"])
            # قرار العميل (25 ديسمبر): سعر المرتجع هو سعر الفاتورة اللي
            # العميل اشترى بيها فعلًا — مش سعر اللوط الحالي — وسطر المرتجع
            # بيتربط بسطر الفاتورة.
            sale_line = _sale_line(cur, lot["id"], customer_id)
            if sale_line is None:
                raise BusinessError(
                    f"سطر {i}: مفيش فاتورة بيع للعميل ده على اللوط "
                    f"{lot['lot_no']} — المرتجع بيتسعر بسعر الفاتورة.")
            price = D(sale_line["price"])
            if kilos <= 0:
                raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
            if count < 0 or price < 0:
                raise BusinessError(f"سطر {i}: الأرقام ما ينفعش تكون سالبة")

            sold, back = repo.sold_and_returned(cur, lot["id"], customer_id)
            left_k = D(sold["k"]) - D(back["k"])
            left_c = int(sold["c"]) - int(back["c"])
            if kilos > left_k:
                raise BusinessError(
                    f"سطر {i}: اللي اتباع من اللوط {lot['lot_no']} للعميل ده "
                    f"والباقي للرجوع {left_k} كيلو بس")
            if count > left_c:
                raise BusinessError(
                    f"سطر {i}: الباقي للرجوع من اللوط {lot['lot_no']} {left_c} توب بس")

            stock.post(cur, "return_customer", doc_id, lot["id"], warehouse_id, kilos, count,
                       doc_line_id=lot["id"], doc_date=doc_date)
            line_total = money(kilos * price)
            total += line_total
            # تكلفة الكيلو وقت المرتجع بتتحفظ على السطر: حساب حصة التكاليف
            # المضافة بعد كده بيعتمد عليها، مش على تكلفة اللوط الحالية.
            repo.insert_customer_line(cur, doc_id, lot["id"], warehouse_id, kilos, count,
                                      price, line_total,
                                      sale_line_id=sale_line["id"],
                                      cost_per_kg=lot["cost_per_kg"])

        repo.set_customer_total(cur, doc_id, total)
        cur.execute(
            "SELECT COALESCE(SUM(l.kilos * lt.cost_per_kg), 0) AS c "
            "FROM return_customer_lines l JOIN lots lt ON lt.id = l.lot_id "
            "WHERE l.doc_id = %s", (doc_id,))
        cost = D(cur.fetchone()["c"])
        entries.customer_return(cur, doc_id, doc_date, customer_id, "credit", total,
                                cost, f"{sys_no}/{serial}")
        audit.record(cur, "create", "returns_customer", doc_id, f"{sys_no}/{serial}",
                     f"{len(lines)} سطر — {money(total)}")
    return {"sys_no": sys_no, "doc_id": doc_id, "total": total}


def supplier_return_docs(kind, limit=200):
    return perm.hide_money(repo.supplier_docs(kind, limit))


def supplier_return_lines(doc_id):
    return perm.hide_money(repo.supplier_lines(doc_id))


def customer_return_docs(limit=200):
    return perm.hide_money(repo.customer_docs(limit))


def customer_return_lines(doc_id):
    return perm.hide_money(repo.customer_lines(doc_id))
