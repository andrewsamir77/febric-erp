"""الاستلام من المصبغة (شاشة 10)."""

from decimal import Decimal

from app import db
from app.errors import BusinessError, NotAllowed, NotFound
from app.money import D, money
from app.repos import docs, dye as repo
from app.services.concurrency import friendly_concurrency
from app.services import lock, audit, lock, context, entries, perm, stock


def raw_lots_for_dyehouse(dyehouse_id):
    return repo.raw_lots(dyehouse_id)


def _opt(value):
    """رقم اختياري: فاضي = None (يعني لسه ما اتحددش)."""
    if value is None or value == "":
        return None
    return D(value)


def _raw_price(cur, lot):
    """سعر كيلو الخام: من أمر الشراء اللي عمل اللوط، أو من تكلفة اللوط لو موجودة."""
    cur.execute("SELECT price FROM purchase_lines WHERE lot_id = %s", (lot["id"],))
    row = cur.fetchone()
    if row and row["price"] is not None:
        return D(row["price"])
    if lot["cost_per_kg"] is not None:
        return D(lot["cost_per_kg"])
    return None


def _entry_parts(rows):
    """أجزاء القيد لكل سطر: (التكلفة الكلية، تكلفة الخام، أجور الصباغة والتعبئة)."""
    parts = []
    for r in rows:
        raw_part = D(r["raw_kilos"]) * D(r["raw_price"] or 0)
        # الأجور والتعبئة = الإجمالي − الخام (ما بيعتمدش على أساس الأجر)
        fees = D(r["total_cost"] or 0) - raw_part
        parts.append((D(r["total_cost"] or 0), raw_part, fees))
    return parts


BASIS_LABEL = {"ready": "على الجاهز (بعد الصباغة)", "raw": "على الخام (قبل الصباغة)"}


def dyehouse_basis(dyehouse_id):
    """أساس أجر الصباغة اللي المصبغة بتشتغل بيه (جاهز أو خام)."""
    rows = db.query("SELECT COALESCE(dye_basis, 'ready') AS b FROM dyehouses "
                    "WHERE id = %s", (dyehouse_id,))
    return rows[0]["b"] if rows else "ready"


@friendly_concurrency
def create_dye_receipt(doc_date, dyehouse_id, warehouse_id, serial, notes, lines,
                       basis=None):
    """basis: «ready» الاستلام على الجاهز بعد الصباغة (الافتراضي)، أو «raw» على الخام
    قبل الصباغة — في الحالة التانية مفيش كيلو نهائي منفصل، والتكلفة بتتوزع على
    الكيلو الخام نفسه (مفيش هالك في الصباغة)."""
    perm.require("dye_receipt", "add")
    lock.check(doc_date)
    # الأساس بييجي من المصبغة نفسها؛ الإذن يقدر يغيّره لو الحالة شاذة.
    if basis in (None, ""):
        basis = dyehouse_basis(dyehouse_id)
    if basis not in BASIS_LABEL:
        raise BusinessError("أساس الاستلام لازم يكون «على الخام» أو «على الجاهز».")
    if not dyehouse_id:
        raise BusinessError("اختار المصبغة")
    if not warehouse_id:
        raise BusinessError("اختار المخزن اللي الشغل هيدخل فيه")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل")

    priced = all(ln.get("dye_price") not in (None, "") and
                 ln.get("pack_price") not in (None, "") for ln in lines)

    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "dye_receipts")
        doc_id = repo.insert(cur, sys_no, serial, doc_date, dyehouse_id, warehouse_id,
                             notes, priced=priced)
        cur.execute("UPDATE dye_receipts SET receipt_basis = %s WHERE id = %s",
                    (basis, doc_id))

        for i, ln in enumerate(lines, 1):
            cur.execute("SELECT * FROM lots WHERE id = %s FOR UPDATE", (ln["lot_id"],))
            lot = cur.fetchone()
            if lot is None:
                raise BusinessError(f"سطر {i}: اللوط مش موجود")
            if lot["stage"] != "raw":
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} مش خام")
            if lot["dyehouse_id"] != dyehouse_id:
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} اتبعت لمصبغة تانية")
            if lot["received"]:
                raise BusinessError(f"سطر {i}: اللوط {lot['lot_no']} اتستلم قبل كده")
            raw_k = D(ln["raw_kilos"])
            fin_in = ln.get("finished_kilos")
            fin_in = D(fin_in) if fin_in not in (None, "") else None
            # المقام دايمًا الكيلو الجاهز بعد الهالك. أساس المصبغة بيحدد
            # الكيلو اللي بتتحسب عليه أجرة الصباغة بس (خام ولا جاهز).
            if basis == "ready":
                fin_k = fin_in
            else:
                fin_k = fin_in if (fin_in and fin_in > 0) else raw_k
            count = int(ln["count_tops"])
            dye_p = _opt(ln.get("dye_price"))
            pack_p = _opt(ln.get("pack_price"))
            if raw_k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو الخام لازم يكون أكبر من صفر")

            back = repo.returned_kilos(cur, lot["id"])
            hold = repo.open_commitment(cur, lot["id"], exclude_doc_id=doc_id)
            base_k = D(lot["kilos"]) - D(back["k"]) - D(hold["k"])
            base_c = int(lot["count_tops"]) - int(back["c"]) - int(hold["c"])
            if raw_k > base_k:
                held = repo.commitment_label(hold)
                if held and D(hold["k"]) > 0:
                    raise BusinessError(
                        f"سطر {i}: اللوط {lot['lot_no']} عليه إذن استلام {held} لسه "
                        f"ما اتسعرش — الكيلو ده محسوب مستهلك. المتاح للاستلام "
                        f"{base_k} كيلو. سعّر الإذن {held} أو الغيه الأول.")
                raise BusinessError(
                    f"سطر {i}: الكيلو الخام أكبر من اللي اتبعت للمصبغة "
                    f"({base_k} كيلو متبقي للوط {lot['lot_no']})")
            if count > base_c:
                raise BusinessError(
                    f"سطر {i}: العدد أكبر من اللي اتبعت للمصبغة "
                    f"({base_c} توب متبقي للوط {lot['lot_no']})")
            if fin_k <= 0:
                raise BusinessError(f"سطر {i}: الكيلو النهائي لازم يكون أكبر من صفر")
            if count < 0 or (dye_p or 0) < 0 or (pack_p or 0) < 0:
                raise BusinessError(f"سطر {i}: الأرقام ما ينفعش تكون سالبة")

            raw_price = _raw_price(cur, lot)
            if priced and raw_price is None:
                raise BusinessError(
                    f"سطر {i}: اللوط {lot['lot_no']} سعره لسه ما اتحددش — سعّر أمر "
                    "الشراء الأول، أو سيب أجور الصباغة فاضية وحددها بعدين.")
            if priced:
                # تكلفة الجزء المستلم بس: الكيلو الخام اللي اتستهلك في الاستلام ده
                labour_k = fin_k if basis == "ready" else raw_k
                total = money(raw_k * raw_price + labour_k * dye_p + D(count) * pack_p)
                cost_per_kg = (D(total) / fin_k).quantize(Decimal("0.0001"))
            else:
                total = None
                cost_per_kg = None

            # الاستلام الجزئي: الباقي بيفضل عند المصبغة كلوط فرعي،
            # واللوط الأصلي بيمثل الجزء اللي اتستلم بس.
            left_k = base_k - raw_k
            left_c = base_c - count
            remainder_id = None
            if left_k > 0 or left_c > 0:
                from app.repos import transfers as transfers_repo
                new_no, root_id = repo.next_sublot_no(cur, lot)
                # الباقي لسه خام عند المصبغة: من غير لون
                remainder_id = transfers_repo.insert_sublot(
                    cur, new_no, lot["product_id"], None, "raw",
                    lot["supplier_id"], dyehouse_id, None, left_k, left_c,
                    raw_price if raw_price is not None else lot["cost_per_kg"], False,
                    root_id, lot["sale_price"])
                cur.execute("UPDATE lots SET kilos = %s, count_tops = %s WHERE id = %s",
                            (raw_k, count, lot["id"]))
            repo.insert_line(cur, doc_id, lot["id"], raw_k, fin_k, count, dye_p, pack_p,
                             total, cost_per_kg, stock_posted=priced,
                             sent_kilos=base_k, sent_count=base_c,
                             remainder_lot_id=remainder_id,
                             color_id=ln.get("color_id"),
                             raw_price=raw_price)
            # الرصيد بيتحدّث من دفتر المخزون تحت (stock.post)، مش هنا،
            # علشان مايتحسبش مرتين
            if priced:
                cur.execute(
                    "UPDATE lots SET stage = 'dyed', received = TRUE, warehouse_id = %s, "
                    "cost_per_kg = %s, color_id = COALESCE(%s, color_id) WHERE id = %s",
                    (warehouse_id, cost_per_kg, ln.get("color_id"), lot["id"]))
                stock.post(cur, "dye_receipt", doc_id, lot["id"], warehouse_id, fin_k,
                           count, doc_line_id=lot["id"], doc_date=doc_date)
            # لسه ما اتسعرش: اللوط بيفضل خام عند المصبغة في الدفاتر، ومن غير لون —
            # اللون محفوظ على سطر الاستلام وبيتكتب على اللوط وقت التسعير
        if priced:
            entries.dye_receipt(cur, doc_id, doc_date, dyehouse_id,
                                _entry_parts(repo.lines_with_ids(doc_id)),
                                f"{sys_no}/{serial}")
        audit.record(cur, "create", "dye_receipts", doc_id, f"{sys_no}/{serial}",
                     f"{len(lines)} سطر" + ("" if priced else " — بدون أجور (ناقص تسعير)"))
    left = [{"lot_no": r["lot_no"], "kilos": r["left_k"]}
            for r in db.query(
                "SELECT l.remainder_lot_id, lt.lot_no, lt.kilos AS left_k "
                "FROM dye_receipt_lines l JOIN lots lt ON lt.id = l.remainder_lot_id "
                "WHERE l.doc_id = %s", (doc_id,))] if True else []
    return {"sys_no": sys_no, "doc_id": doc_id, "priced": priced, "remainders": left}


def dye_docs(limit=200):
    return perm.hide_money(repo.docs(limit))


def dye_lines(doc_id):
    return perm.hide_money(repo.lines(doc_id))


def set_dye_prices(doc_id, prices):
    """تسعير استلام مصبغة محفوظ: أجور الصباغة والتعبئة لكل سطر.

    التكلفة زي الاستلام العادي: (الخام × سعره) + (كيلو الصباغة × أجرها)
    + (العدد × التعبئة)، مقسومة على الكيلو النهائي. محتاج سعر الخام يكون معروف.
    """
    if not prices:
        raise BusinessError("مفيش أسعار اتكتبت.")
    with db.transaction() as cur:
        doc = repo.get_doc(cur, doc_id)
        if not doc:
            raise NotFound("إذن الاستلام مش موجود.")
        perm.require("dye_receipt", "edit")
        if not perm.can_see_prices():
            raise NotAllowed("تسعير إذن الاستلام محتاج صلاحية «يشوف الأسعار».")
        if doc["status"] != "posted":
            raise BusinessError("الإذن ملغي، مينفعش يتسعر.")
        rows = repo.lines_with_ids(doc_id)
        if not rows:
            raise BusinessError("الإذن مفيش فيه سطور.")
        from app.repos import docs as docs_repo
        head = docs_repo.header(cur, "dye_receipts", doc_id)
        from app.services import cost_correction
        cost_correction.refuse_if_corrected_after(
            cur, [r["lot_id"] for r in rows], head["created_at"])
        # إعادة التقييم بتغيّر تكلفة اللوط من غير حركة مخزن، فحارس الحركة ما
        # بيشوفهاش؛ إعادة التسعير بعدها بتمسح فرق التقييم من التكلفة و1300
        # بيفضل فيه. نفس حارس أمر الشراء، وبيمشي على اللوط وفروعه (الجزء
        # المحوّل لمخزن تاني).
        from app.services.purchases import _revalued_after
        for row in rows:
            rev = _revalued_after(cur, row["lot_id"], head["created_at"])
            if rev:
                raise BusinessError(
                    f"اللوط {row['lot_no']} اتعملّه إعادة تقييم بعد الاستلام "
                    f"(مستند {rev['sys_no']}) — الغِ إعادة التقييم الأول، أو "
                    "صحّح التكلفة بتسوية.")
        from app.services import lock as lock_svc
        post_date = head["doc_date"]
        if lock_svc.is_locked(post_date):
            post_date = lock_svc.first_open_date()
        docs_repo.save_version(cur, "dye_receipts", doc_id, head["version"],
                               docs_repo.snapshot(cur, "dye_receipts", doc_id))
        priced_lines = 0
        for row in rows:
            value = prices.get(row["id"])
            if not value:
                continue
            dye_p = _opt(value.get("dye_price"))
            pack_p = _opt(value.get("pack_price"))
            if dye_p is None or pack_p is None:
                raise BusinessError(
                    f"سطر اللوط {row['lot_no']}: لازم أجر الصباغة وأجر التعبئة الاتنين.")
            if row["raw_price"] is None:
                raise BusinessError(
                    f"سطر اللوط {row['lot_no']}: سعر الخام لسه ما اتحددش — "
                    "سعّر أمر الشراء الأول.")
            base_k = D(row["raw_kilos"])
            fin_k = D(row["finished_kilos"])
            # أساس المصبغة بيحدد الكيلو اللي بتتحسب عليه أجرة الصباغة
            # (جاهز ولا خام)، والمقام دايمًا الكيلو الجاهز.
            labour_k = fin_k if doc["receipt_basis"] == "ready" else base_k
            total = money(base_k * D(row["raw_price"]) + labour_k * dye_p
                          + int(row["count_tops"]) * pack_p)
            cost_per_kg = (D(total) / fin_k).quantize(Decimal("0.0001"))
            repo.set_line_prices(cur, row["id"], dye_p, pack_p, total, cost_per_kg,
                                 raw_price=D(row["raw_price"]))
            cur.execute("UPDATE lots SET cost_per_kg = %s WHERE id = %s",
                        (cost_per_kg, row["lot_id"]))
            if not row["stock_posted"]:
                cur.execute(
                    "UPDATE lots SET stage = 'dyed', received = TRUE, warehouse_id = %s, "
                    "color_id = COALESCE(%s, color_id) WHERE id = %s",
                    (doc["warehouse_id"], row["color_id"], row["lot_id"]))
                stock.post(cur, "dye_receipt", doc_id, row["lot_id"],
                           doc["warehouse_id"], row["finished_kilos"],
                           row["count_tops"], doc_line_id=row["lot_id"],
                           doc_date=post_date)
                repo.mark_line_posted(cur, row["id"])
            priced_lines += 1
        cur.execute(
            "SELECT COUNT(*) AS n FROM dye_receipt_lines WHERE doc_id = %s "
            "AND cost_per_kg IS NULL", (doc_id,))
        left = int(cur.fetchone()["n"])
        if left == 0:
            repo.mark_priced(cur, doc_id, context.user_id())
        docs_repo.bump_version(cur, "dye_receipts", doc_id)
        if left == 0:
            parts = _entry_parts(repo.lines_with_ids(doc_id))
            new_total = sum((money(t) for t, _r, _f in parts), D(0))
            existing = entries.posted_total(cur, "dye_receipts", doc_id)
            # نفس التكلفة = مفيش قيد جديد. التكلفة اللي اتغيرت = عكس القديم
            # وترحيل الجديد مرة واحدة.
            if existing == 0 or money(existing) != money(new_total):
                if existing != 0:
                    entries.reverse_for(cur, "dye_receipts", doc_id, head["doc_date"],
                                        "إعادة تسعير")
                cur.execute("SELECT dyehouse_id FROM dye_receipts WHERE id = %s",
                            (doc_id,))
                dyehouse_id = cur.fetchone()["dyehouse_id"]
                entries.dye_receipt(cur, doc_id, post_date, dyehouse_id, parts,
                                    f"{head['sys_no']}/{head['serial']}",
                                    backdated_ok=True)
        audit.record(cur, "price", "dye_receipts", doc_id,
                     f"{head['sys_no']}/{head['serial']}",
                     f"تسعير {priced_lines} سطر" + ("" if left == 0 else f" — فاضل {left}"))
    return {"doc_id": doc_id, "unpriced_lines": left}


def unpriced_docs(limit=200):
    """أذون استلام مصبغة لسه بدون أجور."""
    return perm.hide_money(repo.unpriced(limit))


def lines_with_ids(doc_id):
    return perm.hide_money(repo.lines_with_ids(doc_id))
