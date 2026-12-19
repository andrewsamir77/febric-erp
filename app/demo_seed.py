"""بيانات وهمية لنسخة الديمو: أكواد ومستندات كفاية إن كل شاشة وتقرير يبان فيهم شغل.

بيتنده مرة واحدة بس (لو مفيش أصناف في قاعدة البيانات).
"""

from datetime import date, timedelta
from decimal import Decimal

from app import auth, db
from app.services import (adjustment, cash, codes, context, dye, manufacturing,
                          planning, purchases, returns, sales, shaping, yarn)


def _today(offset=0):
    return (date.today() + timedelta(days=offset)).isoformat()


def already_seeded():
    try:
        return bool(db.query("SELECT 1 FROM products LIMIT 1"))
    except Exception:
        return False


def seed():
    """بيزرع البيانات. بيرجع True لو زرع، False لو كانت مزروعة خلاص."""
    if already_seeded():
        return False

    admin = auth.login("admin", "admin")
    if admin is None:
        return False
    context.set_user(admin)

    wh1 = codes.save("warehouses", None, {"name": "المخزن الرئيسي", "address": "الإسكندرية"})
    wh2 = codes.save("warehouses", None, {"name": "مخزن الفرع", "address": "كفر الدوار"})
    sup = codes.save("suppliers", None, {"name": "مورد القطن", "phone": "01000000001"})
    sup2 = codes.save("suppliers", None, {"name": "مورد الخيوط", "phone": "01000000002"})
    dh1 = codes.save("dyehouses", None, {"name": "مصبغة النور", "address": "المحلة"})
    dh2 = codes.save("dyehouses", None, {"name": "مجهّز النصر", "address": "طنطا"})
    fac = codes.save("factories", None, {"name": "مصنع الأمل للنسيج", "kind": "weaving"})
    shp = codes.save("factories", None, {"name": "تشكيل السلام", "kind": "shaping"})
    cus1 = codes.save("customers", None, {"name": "محل الأناقة", "phone": "01100000001"})
    cus2 = codes.save("customers", None, {"name": "بيت الأزياء", "phone": "01100000002"})
    rep = codes.save("sales_reps", None, {"name": "محمد عبد الله", "phone": "01200000001"})
    cash.codes_ready() if hasattr(cash, "codes_ready") else None

    color_ids = {}
    for cname in ("أبيض", "أسود", "بيج", "أزرق", "أوف وايت", "أحمر"):
        color_ids[cname] = codes.save("colors", None, {"name": cname})
    products = []
    for name, colors in (("قطن سادة", ["أبيض", "أسود", "بيج"]),
                         ("كتان", ["أزرق", "أوف وايت"]),
                         ("شيفون", ["أحمر", "أسود"])):
        pid = codes.save("products", None, {"name": name})
        for cname in colors:
            products.append((pid, color_ids[cname]))

    lots = []
    for i, (pid, cid) in enumerate(products[:4]):
        res = purchases.create_purchase("ready", _today(-25 + i), sup, wh1,
                                        f"P-{100 + i}", "", [
            {"product_id": pid, "color_id": cid, "kilos": 300 + i * 50,
             "count_tops": 30, "price": 80 + i * 10}])
        purchases.set_prices(res["doc_id"], {
            r["id"]: str(80 + i * 10) for r in purchases.lines_with_ids(res["doc_id"])})
        row = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s LIMIT 1",
                       (res["doc_id"],))[0]
        lots.append(row["lot_id"])

    # بيع ومرتجع
    sales.create_sale(_today(-15), cus1, rep, "cash", "S-1001", "",
                      [{"lot_id": lots[0], "kilos": 100, "count_tops": 10,
                        "price": 150}], warehouse_id=wh1)
    sales.create_sale(_today(-10), cus2, rep, "credit", "S-1002", "",
                      [{"lot_id": lots[1], "kilos": 60, "count_tops": 6,
                        "price": 165}], warehouse_id=wh1)
    returns.create_customer_return(_today(-8), cus1, rep, "R-1001", "",
                                   [{"lot_id": lots[0], "kilos": 10,
                                     "count_tops": 1, "price": 150}],
                                   warehouse_id=wh1)

    # خام + استلام مصبغة مسعّر
    raw = purchases.create_purchase("raw", _today(-20), sup, dh1, "R-1001", "", [
        {"product_id": products[0][0], "color_id": products[0][1],
         "kilos": 200, "count_tops": 20}])
    purchases.set_prices(raw["doc_id"], {
        r["id"]: "60" for r in purchases.lines_with_ids(raw["doc_id"])})
    raw_lot = db.query("SELECT lot_id FROM purchase_lines WHERE doc_id = %s LIMIT 1",
                       (raw["doc_id"],))[0]["lot_id"]
    rec = dye.create_dye_receipt(_today(-18), dh1, wh1, "N-1001", "", [
        {"lot_id": raw_lot, "raw_kilos": 200, "finished_kilos": 180,
         "count_tops": 20}])
    line = dye.lines_with_ids(rec["doc_id"])[0]
    dye.set_dye_prices(rec["doc_id"],
                       {line["id"]: {"dye_price": "5", "pack_price": "1"}})

    # تسوية مخزون وإعادة تقييم
    adjustment.create(_today(-5), wh1, "decrease", "stocktake", "جرد الشهر", "",
                      [{"lot_id": lots[0], "kilos": Decimal("2")}])
    from app.services import revaluation
    revaluation.create(_today(-4), wh1, "تقييم الشهر",
                       [{"lot_id": lots[2], "new_cost": Decimal("95")}])

    # تخطيط
    planning.create_order(_today(-3), cus1, _today(7), "",
                          [{"product_id": products[1][0], "color_id": products[1][1],
                            "kilos": 120, "count_tops": 12}])

    # تشكيل: إرسال واستلام مسعّر
    send = shaping.create_send(_today(-6), shp, wh1, "تشكيل دفعة أولى",
                               [{"lot_id": lots[3], "kilos": Decimal("100"),
                                 "count_tops": 10}])
    srec = shaping.create_receipt(_today(-5), shp, send["doc_id"], wh1, "SH-1001", "",
                                  [{"lot_id": lots[3], "kilos": Decimal("95"),
                                    "count_tops": 9, "shape_price": "4"}])

    # خيوط: نمرة وشراء
    yarn_id = codes.save("yarns", None, {"name": "نمرة 30", "kind": "قطن",
                                         "unit": "كيلو"})
    codes.save("yarns", None, {"name": "نمرة 40", "kind": "بوليستر", "unit": "كيلو"})
    yp = yarn.create_purchase(_today(-22), sup2, wh1, "Y-1001", "", [
        {"yarn_id": yarn_id, "kilos": Decimal("150"), "cones": 15}])

    return True
