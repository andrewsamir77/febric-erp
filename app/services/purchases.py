"""أوامر الشراء (شاشة 8 جاهز، وشاشة 9 خام)."""

from decimal import Decimal

from app import db
from app.errors import BusinessError, NotAllowed, NotFound
from app.money import D, money, price as price_of
from app.repos import docs, purchases as repo
from app.services import lock, audit, lock, context, entries, perm, stock

OVERSELL_KG = Decimal("10")   # مسموح بالبيع لحد 10 كيلو زيادة عن المتاح
CASH = "cash"
CREDIT = "credit"


def _check_line(i, kilos, count, price, need_count=True):
    if D(kilos) <= 0:
        raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر")
    if need_count and int(count) <= 0:
        raise BusinessError(f"سطر {i}: العدد لازم يكون أكبر من صفر")
    if price is not None and D(price) <= 0:
        raise BusinessError(f"سطر {i}: السعر لازم يكون أكبر من صفر")


def _is_priced(value):
    """السعر الصالح أكبر من صفر. الصفر أو الفاضي = لسه ما اتسعرش."""
    if value is None or value == "":
        return False
    try:
        return D(value) > 0
    except Exception:
        return False


def _sync_unpriced_dye_lines(cur, lot_id, price):
    """إذن الاستلام بيحفظ سعر الخام وقت إنشائه. الإذن اللي لسه ما اتسعّرش بيبقى
    سعره محفوظ على السطر، فلما أمر الشراء يتسعّر (أول مرة أو يتسعّر تاني) لازم
    السعر المحفوظ يتحدّث، وإلا تسعير الإذن أو إلغاؤه بيحسب بسعر قديم و1310 يبقى
    مش مطابق لقيمة الخام في التقارير.

    السطور المسعّرة (cost_per_kg مش NULL) ما بتتلمسش: إعادة تسعير أمر شراء اتُصبغ
    منه خام بترفض قبل كده في lot_moved.
    """
    cur.execute(
        "UPDATE dye_receipt_lines SET raw_price = %s "
        "WHERE lot_id = %s AND cost_per_kg IS NULL AND raw_price IS DISTINCT FROM %s",
        (price, lot_id, price))


def _price_or_none(value):
    """السعر ممكن يكون فاضي: أمين المخزن بيسجل الكميات بس والسعر بييجي بعدين."""
    if value is None or value == "":
        return None
    return price_of(value)


def create_purchase(kind, doc_date, supplier_id, dest_id, serial, notes, lines):
    """kind = ready (منتج جاهز يدخل مخزن) أو raw (خام يروح مصبغة)."""
    if kind not in ("ready", "raw"):
        raise BusinessError("نوع أمر الشراء غير معروف")
    perm.require("po_ready" if kind == "ready" else "po_raw", "add")
    lock.check(doc_date)
    if not supplier_id:
        raise BusinessError("اختار المورد")
    if not dest_id:
        raise BusinessError("اختار المخزن" if kind == "ready" else "اختار المصبغة")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")
    for i, ln in enumerate(lines, 1):
        if not ln.get("product_id"):
            raise BusinessError(f"سطر {i}: اختار الصنف")
        _check_line(i, ln["kilos"], ln["count_tops"], ln.get("price"))
    priced = all(_is_priced(ln.get("price")) for ln in lines)

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "purchases")
        doc_id = repo.insert(
            cur, sys_no, serial, doc_date, kind, supplier_id,
            dest_id if kind == "ready" else None,
            dest_id if kind == "raw" else None, notes, priced=priced)
        prefix = "P" if kind == "ready" else "R"
        for i, ln in enumerate(lines, 1):
            lot_no = f"{prefix}{sys_no:04d}/{i}"
            kilos, count = D(ln["kilos"]), int(ln["count_tops"])
            price = _price_or_none(ln.get("price"))
            # سعر البيع ممكن يتكتب مع أمر الشراء (اختياري) — وهو اللي بيتباع بيه
            # اللوط. من غيره اللوط بيتسعّر بعدين من شاشة تسعير الجاهز.
            sale_p = _price_or_none(ln.get("sale_price")) if kind == "ready" else None
            # الخام مالوش لون: لونه بيتحدد وقت استلام المصبغة
            lot_color = None if kind == "raw" else ln.get("color_id")
            lot_id = repo.insert_lot(
                cur, lot_no, ln["product_id"], lot_color, kind, supplier_id,
                dest_id if kind == "ready" else None,
                dest_id if kind == "raw" else None,
                kilos, count,
                Decimal("0"), 0,
                price, sale_p)
            # الجاهز بيدخل المخزن، بس الحركة بتتسجل وقت التسعير:
            # البضاعة اللي لسه ما اتسعرتش مش بتدخل الدفاتر ولا المخزن.
            posted = kind != "ready" or price is not None
            if posted and kind == "ready":
                stock.post(cur, "purchase_ready", doc_id, lot_id, dest_id, kilos, count,
                           doc_line_id=lot_id, doc_date=doc_date)
            repo.insert_line(cur, doc_id, ln["product_id"], lot_color, kilos,
                             count, price, lot_id, stock_posted=posted)
        if priced:
            total_p = sum((D(ln["kilos"]) * _price_or_none(ln.get("price"))
                           for ln in lines), Decimal("0"))
            entries.purchase(cur, doc_id, doc_date, kind, supplier_id, total_p,
                             f"{sys_no}/{serial}")
        audit.record(cur, "create", "purchases", doc_id, f"{sys_no}/{serial}",
                     f"{'جاهز' if kind == 'ready' else 'خام'} — {len(lines)} سطر"
                     + ("" if priced else " — بدون سعر (ناقص تسعير)"))
    return {"sys_no": sys_no, "doc_id": doc_id, "priced": priced}


def _revalued_after(cur, lot_id, since):
    """إعادة تقييم سارية على اللوط أو أي لوط فرعي منه بعد تاريخ معين.

    إعادة التقييم بتغيّر تكلفة اللوط من غير حركة مخزن، فحارس lot_moved ما بيشوفهاش.
    إعادة تسعير أمر الشراء بعدها بتمسح فرق التقييم من تكلفة اللوط و1310 بيفضل فيه.
    """
    cur.execute(
        "WITH RECURSIVE tree(id) AS ("
        "  SELECT id FROM lots WHERE id = %s"
        "  UNION ALL"
        "  SELECT l.id FROM lots l JOIN tree t ON l.parent_lot_id = t.id) "
        "SELECT r.sys_no FROM revaluations r "
        "JOIN revaluation_lines rl ON rl.doc_id = r.id "
        "WHERE rl.lot_id IN (SELECT id FROM tree) AND r.status = 'posted' "
        "AND r.created_at > %s ORDER BY r.id LIMIT 1", (lot_id, since))
    return cur.fetchone()


def lot_moved(cur, lot_id, doc_id, include_split=True):
    """هل اللوط اتحرك بعد الشراء؟ (بيع أو صباغة أو تحويل)

    التكلفة بعد كده ما ينفعش تتغير ولا المستند يتلغي، لأن كل الحركات اللي
    اتعملت كانت على التكلفة القديمة. القسمة لوحدها (لوط فرعي لسه ما اتحركش)
    ما بتمنعش التسعير — التسعير بيوصّل تكلفته للفرعي، وده المطلوب.
    """
    cur.execute(
        "SELECT 1 FROM stock_ledger WHERE lot_id = %s "
        "AND NOT (doc_id = %s AND doc_type = 'purchase_ready') LIMIT 1",
        (lot_id, doc_id))
    if cur.fetchone():
        return True
    # مرتجع مورد خام مابيعديش على دفتر المخزون (الخام مش في المخزن)،
    # فبيتحسب من سطور المرتجع نفسها.
    cur.execute(
        "SELECT 1 FROM return_supplier_lines l JOIN returns_supplier r ON r.id = l.doc_id "
        "WHERE l.lot_id = %s AND r.status = 'posted' LIMIT 1", (lot_id,))
    if cur.fetchone():
        return True
    cur.execute("SELECT 1 FROM dye_receipt_lines WHERE lot_id = %s "
                "AND stock_posted = TRUE LIMIT 1", (lot_id,))
    if cur.fetchone():
        return True
    if not include_split:
        return False
    cur.execute("SELECT 1 FROM lots WHERE parent_lot_id = %s LIMIT 1", (lot_id,))
    return cur.fetchone() is not None


def unpriced_docs(kind, limit=200):
    """أوامر شراء محفوظة والكميات مسجلة بس السعر لسه ما دخلش."""
    return perm.hide_money(repo.unpriced(kind, limit))


def lines_with_ids(doc_id):
    """سطور أمر الشراء بأرقامها (للتسعير) — الأسعار بتتشال للي ما يشوفهاش."""
    return perm.hide_money(repo.lines_with_ids(doc_id))


def set_prices(doc_id, prices, sale_prices=None):
    """تسعير أمر شراء محفوظ: بيدخل سعر الكيلو لكل سطر (أو بعض السطور).

    محتاج صلاحية الأسعار + صلاحية تعديل على شاشة أمر الشراء. بيحدّث سعر السطر
    وتكلفة اللوط، وبيعلّم المستند «مسعّر» لما كل السطور تبقى ليها سعر، وبيحفظ
    نسخة المستند القديمة ويسجّل في سجل التدقيق.
    """
    if not prices and not sale_prices:
        raise BusinessError("مفيش أسعار اتكتبت.")
    with db.transaction() as cur:
        doc = repo.get_doc(cur, doc_id)
        if not doc:
            raise NotFound("أمر الشراء مش موجود.")
        screen = "po_ready" if doc["kind"] == "ready" else "po_raw"
        perm.require(screen, "edit")
        if not perm.can_see_prices():
            raise NotAllowed("تسعير أمر الشراء محتاج صلاحية «يشوف الأسعار».")
        if doc["status"] != "posted":
            raise BusinessError("أمر الشراء ملغي، مينفعش يتسعر.")
        rows = repo.lines_with_ids(doc_id)
        if not rows:
            raise BusinessError("أمر الشراء مفيش فيه سطور.")
        from app.repos import docs as docs_repo
        head = docs_repo.header(cur, "purchases", doc_id)
        # اللوط اللي اتحرك بعد الشراء تكلفته اتقفلت: إعادة التسعير هتغيّر تكلفة
        # بضاعة اتباعت أو اتصبغت بالفعل.
        for row in rows:
            if row["lot_id"] and lot_moved(cur, row["lot_id"], doc_id,
                                           include_split=False):
                raise BusinessError(
                    f"اللوط {row['lot_no']} اتحرك بعد الشراء (بيع أو صباغة أو تحويل) — "
                    "تكلفته ما ينفعش تتغير من هنا. صحّح بتسوية أو إعادة تقييم.")
            if row["lot_id"]:
                rev = _revalued_after(cur, row["lot_id"], head["created_at"])
                if rev:
                    raise BusinessError(
                        f"اللوط {row['lot_no']} اتعملّه إعادة تقييم بعد الشراء "
                        f"(مستند {rev['sys_no']}) — الغِ إعادة التقييم الأول، أو "
                        "صحّح التكلفة بتسوية.")
        from app.services import cost_correction
        cost_correction.refuse_if_corrected_after(
            cur, [r["lot_id"] for r in rows if r["lot_id"]], head["created_at"])
        from app.services import lock as lock_svc
        post_date = head["doc_date"]
        if lock_svc.is_locked(post_date):
            post_date = lock_svc.first_open_date()
        docs_repo.save_version(cur, "purchases", doc_id, head["version"],
                               docs_repo.snapshot(cur, "purchases", doc_id))
        priced_lines = 0
        for row in rows:
            value = prices.get(row["id"])
            if value in (None, ""):
                continue
            if not _is_priced(value):
                raise BusinessError(
                    f"سطر اللوط {row['lot_no']}: السعر لازم يكون أكبر من صفر — "
                    "سيب السطر فاضي لو لسه ما اتحددش، بس متحفظهوش بصفر.")
            price = price_of(value)
            priced_lines += 1
            changed = row["price"] is None or D(row["price"]) != price
            if changed:
                repo.set_line_price(cur, row["id"], price)
                if row["lot_id"]:
                    repo.set_lot_cost(cur, row["lot_id"], price)
                    _sync_unpriced_dye_lines(cur, row["lot_id"], price)
        if sale_prices and doc["kind"] == "ready":
            for row in rows:
                value = sale_prices.get(row["id"])
                if value in (None, ""):
                    continue
                if not _is_priced(value):
                    raise BusinessError(
                        f"سطر اللوط {row['lot_no']}: سعر البيع لازم يكون أكبر من صفر.")
                repo.set_lot_sale_price(cur, row["lot_id"], price_of(value))
        cur.execute(
            "SELECT COUNT(*) AS n FROM purchase_lines WHERE doc_id = %s "
            "AND (price IS NULL OR price = 0)", (doc_id,))
        left = int(cur.fetchone()["n"])
        if left == 0:
            # الجاهز ما بيدخلش المخزن غير لما المستند كله يتسعر — قبل كده الكمية
            # متسجلة بس، فمفيش حركة مخزن ولا قيد يسبق بقية الأسعار. وبنرحّل كل
            # سطر لسه ما اترحّلش، مش السطور اللي في التسعير الحالي بس.
            if doc["kind"] == "ready" and doc["warehouse_id"]:
                cur.execute("SELECT id, lot_id, kilos, count_tops FROM purchase_lines "
                            "WHERE doc_id = %s AND stock_posted = FALSE ORDER BY id",
                            (doc_id,))
                for row in cur.fetchall():
                    stock.post(cur, "purchase_ready", doc_id, row["lot_id"],
                               doc["warehouse_id"], row["kilos"], row["count_tops"],
                               doc_line_id=row["lot_id"], doc_date=post_date)
                    repo.mark_line_posted(cur, row["id"])
            repo.mark_priced(cur, doc_id, context.user_id())
        docs_repo.bump_version(cur, "purchases", doc_id)
        cur.execute("SELECT SUM(kilos * price) AS t FROM purchase_lines "
                    "WHERE doc_id = %s", (doc_id,))
        total = cur.fetchone()["t"]
        if left == 0:
            # القيد التلقائي: أول تسعير بيعمل القيد، وإعادة التسعير بتحط الفرق بس.
            # لو التكلفة ما اتغيرتش مفيش قيد جديد خالص.
            existing = entries.posted_total(cur, "purchases", doc_id)
            if existing == 0 or money(existing) != money(total or 0):
                if existing != 0:
                    entries.reverse_for(cur, "purchases", doc_id, post_date,
                                        "إعادة تسعير")
                cur.execute("SELECT supplier_id FROM purchases WHERE id = %s",
                            (doc_id,))
                supplier_id = cur.fetchone()["supplier_id"]
                entries.purchase(cur, doc_id, post_date, doc["kind"],
                                 supplier_id, total or 0,
                                 f"{head['sys_no']}/{head['serial']}",
                                 backdated_ok=True)
        audit.record(cur, "price", "purchases", doc_id,
                     f"{head['sys_no']}/{head['serial']}",
                     f"تسعير {priced_lines} سطر — الإجمالي {money(total or 0)}"
                     + ("" if left == 0 else f" — فاضل {left} سطر بدون سعر"))
    return {"doc_id": doc_id, "total": total, "unpriced_lines": left}


def purchase_docs(kind, limit=200):
    return perm.hide_money(repo.docs(kind, limit))


def purchase_lines(doc_id):
    return perm.hide_money(repo.lines(doc_id))


def lots_of_doc(doc_id):
    """لوطات أمر الشراء — للطباعة والملصقات (بدون أسعار)."""
    from app import db
    return db.query(
        "SELECT l.lot_no, p.name AS product, CASE WHEN l.stage = 'raw' THEN NULL ELSE c.name END AS color, l.kilos, l.count_tops "
        "FROM purchase_lines pl JOIN lots l ON l.id = pl.lot_id "
        "JOIN products p ON p.id = l.product_id "
        "LEFT JOIN colors c ON c.id = l.color_id "
        "WHERE pl.doc_id = %s ORDER BY l.id", (doc_id,))
