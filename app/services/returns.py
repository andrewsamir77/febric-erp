"""المرتجعات (12 مورد خام، 13 مورد جاهز، 14 عميل)."""

from decimal import Decimal

from app import db
from app.errors import BusinessError
from app.money import D, money
from app.repos import docs, returns as repo
from app.services import lock, audit, lock, entries, perm, stock


# ================= 12 و 13: مرتجع للمورد =================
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
            # مبلغ المرتجع بيتحسب بتكلفة اللوط الأصلية (سعر الشراء)، مش بسعر
            # يتكتب هنا. لو أمر الشراء لسه ما اتسعرش، مفيش تكلفة تتقيم بيها.
            if lot["cost_per_kg"] is None or D(lot["cost_per_kg"]) <= 0:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} سعره لسه ما اتحددش — "
                    "سعّر أمر الشراء الأول علشان مبلغ المرتجع يتحسب صح.")
            price = D(lot["cost_per_kg"])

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
                cur.execute(
                    "SELECT COALESCE(SUM(kilos),0) AS k, COALESCE(SUM(count_tops),0) AS c "
                    "FROM return_supplier_lines WHERE lot_id = %s", (lot["id"],))
                done = cur.fetchone()
                left_k = D(lot["kilos"]) - D(done["k"])
                left_c = int(lot["count_tops"]) - int(done["c"])
                if kilos > left_k:
                    raise BusinessError(
                        f"سطر {i}: المتبقي من اللوط {lot['lot_no']} عند المصبغة "
                        f"{left_k} كيلو بس")
                if count > left_c:
                    raise BusinessError(
                        f"سطر {i}: المتبقي من اللوط {lot['lot_no']} عند المصبغة "
                        f"{left_c} توب بس")

            line_total = money(kilos * price)
            total += line_total
            repo.insert_supplier_line(cur, doc_id, lot["id"],
                                      warehouse_id if kind == "ready" else None,
                                      kilos, count, price, line_total)

        repo.set_supplier_total(cur, doc_id, total)
        entries.supplier_return(cur, doc_id, doc_date, supplier_id, total, kind,
                                f"{sys_no}/{serial}")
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
            # السعر من سعر اللوط نفسه (تسعير الجاهز) — مش بيتكتب في المرتجع
            sale = lot.get("sale_price")
            if sale is None:
                sale = lot.get("cost_per_kg")
            if not ln.get("price") and not sale:
                from app.services.sales import pricing_screen_for
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} لسه ما اتحددش سعره — "
                    f"سعّره من شاشة {pricing_screen_for(lot)} الأول.")
            price = D(ln.get("price") or sale)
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
            repo.insert_customer_line(cur, doc_id, lot["id"], warehouse_id, kilos, count,
                                      price, line_total)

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
