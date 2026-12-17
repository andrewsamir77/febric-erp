"""مخزن الخيوط: شراء وتسعير وصرف للتصنيع ومرتجع ورصيد (المرحلة 1 من المواصفات الناقصة).

• الخيط بيتشرى بالكيلو (والعدد بيان إضافي)، وبيمر بنفس دورة التسعير:
  أمين المخزن بيسجل الوارد بدون سعر، والمحاسبة بتسعّر.
• الخيط غير المسعّر ما بيدخلش المخزن وما بيظهرش في كشف المورد.
• الصرف للتصنيع والمرتجع حركة مخزون بس — بدون قيد (زي التحويل بين المخازن).
"""

from app import db
from app.errors import BusinessError, NotAllowed
from app.money import D, money, price as price_of
from app.repos import docs
from app.services import accounting as acc
from app.services import audit, entries, lock, perm


def yarns(active_only=False):
    return db.query("SELECT * FROM yarns" + (" WHERE active" if active_only else "") +
                    " ORDER BY name")


def factories(active_only=False, kind=None):
    where, args = [], []
    if active_only:
        where.append("active")
    if kind:
        where.append("kind = %s")
        args.append(kind)
    sql = "SELECT * FROM factories"
    if where:
        sql += " WHERE " + " AND ".join(where)
    return db.query(sql + " ORDER BY name", tuple(args))


def _lock(cur, yarn_id, place_type, place_id):
    cur.execute(
        "SELECT kilos, cones FROM yarn_balances WHERE yarn_id = %s AND place_type = %s "
        "AND place_id = %s FOR UPDATE", (yarn_id, place_type, place_id))
    return cur.fetchone()


def _add(cur, yarn_id, place_type, place_id, kilos, cones):
    cur.execute(
        "INSERT INTO yarn_balances(yarn_id, place_type, place_id, kilos, cones) "
        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (yarn_id, place_type, place_id) "
        "DO UPDATE SET kilos = yarn_balances.kilos + EXCLUDED.kilos, "
        "cones = yarn_balances.cones + EXCLUDED.cones",
        (yarn_id, place_type, place_id, kilos, cones))


def _check_available(cur, yarn_id, place_type, place_id, kilos, cones, name):
    row = _lock(cur, yarn_id, place_type, place_id)
    avail_k = D(row["kilos"]) if row else D(0)
    avail_c = int(row["cones"]) if row else 0
    if D(kilos) > avail_k:
        raise BusinessError(
            f"الكمية المطلوبة أكبر من المتاح من الخيط {name} (المتاح {avail_k} كيلو).")
    if int(cones) > avail_c:
        raise BusinessError(
            f"عدد الكونات المطلوب أكبر من المتاح من الخيط {name} (المتاح {avail_c}).")


def _check_single_factory(cur, yarn_id, factory_id, name):
    """الخيط مايتصرفش لجهتين: لو له عهدة عند مصنع تاني، لازم يرجع المخزن الأول."""
    cur.execute(
        "SELECT f.name, b.kilos FROM yarn_balances b "
        "JOIN factories f ON f.id = b.place_id "
        "WHERE b.place_type = 'factory' AND b.yarn_id = %s AND b.place_id <> %s "
        "AND b.kilos > 0 LIMIT 1", (yarn_id, factory_id))
    row = cur.fetchone()
    if row:
        raise BusinessError(
            f"الخيط {name} مصروف بالفعل لجهة التصنيع {row['name']} "
            f"({row['kilos']} كيلو) — لازم يرجع المخزن الأول قبل ما يتصرف لمصنع تاني.")


def _yarn_name(yarn_id):
    rows = db.query("SELECT name, active FROM yarns WHERE id = %s", (yarn_id,))
    if not rows:
        raise BusinessError("الخيط مش موجود.")
    if not rows[0]["active"]:
        raise BusinessError(f"الخيط {rows[0]['name']} موقوف — مش ينفع في مستند جديد.")
    return rows[0]["name"]


# ================= شراء خيوط =================
def create_purchase(doc_date, supplier_id, warehouse_id, serial, notes, lines):
    perm.require("yarn_purchase", "add")
    lock.check(doc_date)
    if not supplier_id:
        raise BusinessError("اختار المورد.")
    if not warehouse_id:
        raise BusinessError("اختار مخزن الخيوط.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")
    for i, ln in enumerate(lines, 1):
        if not ln.get("yarn_id"):
            raise BusinessError(f"سطر {i}: اختار الخيط.")
        if D(ln.get("kilos") or 0) <= 0:
            raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
        if int(ln.get("cones") or 0) < 0:
            raise BusinessError(f"سطر {i}: عدد الكونات ما ينفعش يكون سالب.")
        if ln.get("price") not in (None, "") and D(ln["price"]) < 0:
            raise BusinessError(f"سطر {i}: السعر ما ينفعش يكون سالب.")
        _yarn_name(ln["yarn_id"])

    priced = all(ln.get("price") not in (None, "") for ln in lines)
    with db.transaction() as cur:
        sys_no = docs.next_sys_no(cur, "yarn_purchases")
        cur.execute(
            "INSERT INTO yarn_purchases(sys_no, serial, doc_date, supplier_id, "
            "warehouse_id, notes, priced) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, serial or "", doc_date, supplier_id, warehouse_id, notes or "",
             priced))
        doc_id = cur.fetchone()["id"]
        for ln in lines:
            cur.execute(
                "INSERT INTO yarn_purchase_lines(doc_id, yarn_id, kilos, cones, price) "
                "VALUES (%s,%s,%s,%s,%s)",
                (doc_id, ln["yarn_id"], D(ln["kilos"]), int(ln.get("cones") or 0),
                 price_of(ln["price"]) if ln.get("price") not in (None, "") else None))
        if priced:
            _post_purchase(cur, doc_id, doc_date, supplier_id, sys_no)
        audit.record(cur, "create", "yarn_purchases", doc_id, str(sys_no),
                     f"{len(lines)} سطر")
    return {"sys_no": sys_no, "doc_id": doc_id, "priced": priced}


def _post_purchase(cur, doc_id, doc_date, supplier_id, sys_no):
    """دخول المخزون + قيد: مخزون الخيوط ← الموردين. مرة واحدة لكل سطر."""
    cur.execute("SELECT * FROM yarn_purchase_lines WHERE doc_id = %s AND NOT posted "
                "ORDER BY id", (doc_id,))
    rows = cur.fetchall()
    cur.execute("SELECT warehouse_id FROM yarn_purchases WHERE id = %s", (doc_id,))
    warehouse_id = cur.fetchone()["warehouse_id"]
    total = D(0)
    for r in rows:
        value = D(r["kilos"]) * price_of(r["price"] or 0)
        total += value
        _add(cur, r["yarn_id"], "warehouse", warehouse_id, D(r["kilos"]), int(r["cones"]))
        cur.execute("UPDATE yarn_purchase_lines SET posted = TRUE WHERE id = %s",
                    (r["id"],))
    if total > 0:
        acc.post_entry(
            cur, doc_date, f"شراء خيوط {sys_no}", [
                (acc.account("1320")["id"], total, 0, "مخزون الخيوط"),
                (acc.party_account(cur, "supplier", supplier_id), 0, total,
                 "مستحق للمورد"),
            ], source_type="yarn_purchases", source_id=doc_id)
    cur.execute("UPDATE yarn_purchases SET priced = TRUE WHERE id = %s", (doc_id,))
    return total


def set_prices(doc_id, prices):
    """تسعير وارد خيوط: صلاحية أسعار + تعديل، وبيترحّل المخزون والقيد أول مرة."""
    perm.require("yarn_purchase", "edit")
    if not perm.can_see_prices():
        raise NotAllowed("تسعير وارد الخيوط محتاج صلاحية «يشوف الأسعار».")
    if not prices:
        raise BusinessError("مفيش أسعار اتكتبت.")
    with db.transaction() as cur:
        cur.execute("SELECT * FROM yarn_purchases WHERE id = %s FOR UPDATE", (doc_id,))
        doc = cur.fetchone()
        if not doc:
            raise BusinessError("وارد الخيوط مش موجود.")
        if doc["status"] != "posted":
            raise BusinessError("المستند ملغي، مينفعش يتسعر.")
        for line_id, value in prices.items():
            if value in (None, ""):
                continue
            cur.execute("UPDATE yarn_purchase_lines SET price = %s WHERE id = %s "
                        "AND doc_id = %s", (price_of(value), line_id, doc_id))
        left = db.query("SELECT count(*) AS n FROM yarn_purchase_lines "
                        "WHERE doc_id = %s AND price IS NULL", (doc_id,))[0]["n"]
        total = D(0)
        if left == 0:
            total = _post_purchase(cur, doc_id, doc["doc_date"], doc["supplier_id"],
                                   doc["sys_no"])
        audit.record(cur, "price", "yarn_purchases", doc_id, str(doc["sys_no"]),
                     f"تسعير — فاضل {left} سطر")
    return {"doc_id": doc_id, "unpriced": left, "total": total}


def unpriced_docs(limit=200):
    return perm.hide_money(db.query(
        "SELECT p.id, p.sys_no, p.serial, p.doc_date, s.name AS supplier, "
        "count(l.id) FILTER (WHERE l.price IS NULL) AS unpriced_lines, "
        "count(l.id) AS lines FROM yarn_purchases p "
        "JOIN suppliers s ON s.id = p.supplier_id "
        "JOIN yarn_purchase_lines l ON l.doc_id = p.id "
        "WHERE p.status = 'posted' "
        "GROUP BY p.id, p.sys_no, p.serial, p.doc_date, s.name "
        "HAVING count(l.id) FILTER (WHERE l.price IS NULL) > 0 "
        "ORDER BY p.id DESC LIMIT %s", (limit,)))


def purchase_docs(limit=200):
    return perm.hide_money(db.query(
        "SELECT p.id, p.sys_no, p.serial, p.doc_date, s.name AS supplier, "
        "w.name AS warehouse, p.priced, COALESCE(sum(l.kilos), 0) AS kilos, "
        "COALESCE(sum(l.kilos * COALESCE(l.price, 0)), 0) AS value "
        "FROM yarn_purchases p JOIN suppliers s ON s.id = p.supplier_id "
        "JOIN warehouses w ON w.id = p.warehouse_id "
        "LEFT JOIN yarn_purchase_lines l ON l.doc_id = p.id "
        "GROUP BY p.id, p.sys_no, p.serial, p.doc_date, s.name, w.name, p.priced "
        "ORDER BY p.id DESC LIMIT %s", (limit,)))


def purchase_lines(doc_id):
    return perm.hide_money(db.query(
        "SELECT l.id, y.name AS yarn, l.kilos, l.cones, l.price, "
        "l.kilos * COALESCE(l.price, 0) AS value FROM yarn_purchase_lines l "
        "JOIN yarns y ON y.id = l.yarn_id WHERE l.doc_id = %s ORDER BY l.id", (doc_id,)))


# ================= صرف ومرتجع =================
def create_move(kind, doc_date, factory_id, warehouse_id, serial, notes, lines):
    """kind = issue (صرف للتصنيع) أو return (مرتجع من التصنيع). بدون قيد."""
    if kind not in ("issue", "return"):
        raise BusinessError("نوع الحركة غير معروف.")
    perm.require("yarn_issue" if kind == "issue" else "yarn_return", "add")
    lock.check(doc_date)
    if not factory_id:
        raise BusinessError("اختار جهة التصنيع.")
    if not warehouse_id:
        raise BusinessError("اختار مخزن الخيوط.")
    if not lines:
        raise BusinessError("ضيف سطر واحد على الأقل.")
    for i, ln in enumerate(lines, 1):
        if not ln.get("yarn_id"):
            raise BusinessError(f"سطر {i}: اختار الخيط.")
        if D(ln.get("kilos") or 0) <= 0:
            raise BusinessError(f"سطر {i}: الكيلو لازم يكون أكبر من صفر.")
    with db.transaction() as cur:
        cur.execute("SELECT name, active FROM factories WHERE id = %s", (factory_id,))
        fac = cur.fetchone()
        if not fac:
            raise BusinessError("جهة التصنيع مش موجودة.")
        if not fac["active"]:
            raise BusinessError(f"جهة التصنيع {fac['name']} موقوفة.")
        sys_no = docs.next_sys_no(cur, "yarn_moves")
        cur.execute(
            "INSERT INTO yarn_moves(sys_no, kind, doc_date, factory_id, warehouse_id, "
            "notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (sys_no, kind, doc_date, factory_id, warehouse_id, notes or ""))
        doc_id = cur.fetchone()["id"]
        for ln in lines:
            name = _yarn_name(ln["yarn_id"])
            kilos, cones = D(ln["kilos"]), int(ln.get("cones") or 0)
            if kind == "issue":
                _check_available(cur, ln["yarn_id"], "warehouse", warehouse_id,
                                 kilos, cones, name)
                _check_single_factory(cur, ln["yarn_id"], factory_id, name)
                _add(cur, ln["yarn_id"], "warehouse", warehouse_id, -kilos, -cones)
                _add(cur, ln["yarn_id"], "factory", factory_id, kilos, cones)
            else:
                _check_available(cur, ln["yarn_id"], "factory", factory_id,
                                 kilos, cones, name)
                _add(cur, ln["yarn_id"], "factory", factory_id, -kilos, -cones)
                _add(cur, ln["yarn_id"], "warehouse", warehouse_id, kilos, cones)
            cur.execute(
                "INSERT INTO yarn_move_lines(doc_id, yarn_id, kilos, cones) "
                "VALUES (%s,%s,%s,%s)", (doc_id, ln["yarn_id"], kilos, cones))
        audit.record(cur, "create", "yarn_moves", doc_id, str(sys_no),
                     ("صرف" if kind == "issue" else "مرتجع") + f" — {len(lines)} سطر")
    return {"sys_no": sys_no, "doc_id": doc_id}


def move_docs(kind, limit=200):
    return db.query(
        "SELECT m.id, m.sys_no, m.doc_date, f.name AS factory, w.name AS warehouse, "
        "COALESCE(sum(l.kilos), 0) AS kilos, COALESCE(sum(l.cones), 0) AS cones "
        "FROM yarn_moves m JOIN factories f ON f.id = m.factory_id "
        "JOIN warehouses w ON w.id = m.warehouse_id "
        "LEFT JOIN yarn_move_lines l ON l.doc_id = m.id WHERE m.kind = %s "
        "GROUP BY m.id, m.sys_no, m.doc_date, f.name, w.name ORDER BY m.id DESC "
        "LIMIT %s", (kind, limit))


def move_lines(doc_id):
    return db.query(
        "SELECT y.name AS yarn, l.kilos, l.cones FROM yarn_move_lines l "
        "JOIN yarns y ON y.id = l.yarn_id WHERE l.doc_id = %s ORDER BY l.id", (doc_id,))


# ================= رصيد الخيوط =================
def balances():
    """رصيد كل خيط: في المخازن، عند جهات التصنيع، ومتوسط التكلفة والقيمة."""
    rows = db.query(
        "SELECT y.id, y.name, y.kind, y.unit, "
        "COALESCE(SUM(CASE WHEN b.place_type = 'warehouse' THEN b.kilos END), 0) "
        "AS wh_kilos, "
        "COALESCE(SUM(CASE WHEN b.place_type = 'warehouse' THEN b.cones END), 0) "
        "AS wh_cones, "
        "COALESCE(SUM(CASE WHEN b.place_type = 'factory' THEN b.kilos END), 0) "
        "AS fac_kilos, "
        "COALESCE(SUM(CASE WHEN b.place_type = 'factory' THEN b.cones END), 0) "
        "AS fac_cones "
        "FROM yarns y LEFT JOIN yarn_balances b ON b.yarn_id = y.id "
        "GROUP BY y.id, y.name, y.kind, y.unit ORDER BY y.name")
    costs = db.query(
        "SELECT yarn_id, SUM(kilos * price) AS value, SUM(kilos) AS kilos "
        "FROM yarn_purchase_lines WHERE price IS NOT NULL GROUP BY yarn_id")
    cost_map = {r["yarn_id"]: (D(r["value"]), D(r["kilos"])) for r in costs}
    out = []
    for r in rows:
        value, kilos = cost_map.get(r["id"], (D(0), D(0)))
        avg = (value / kilos) if kilos else D(0)
        total_k = D(r["wh_kilos"]) + D(r["fac_kilos"])
        out.append({
            "id": r["id"], "name": r["name"], "kind": r["kind"], "unit": r["unit"],
            "warehouse_kilos": D(r["wh_kilos"]), "warehouse_cones": int(r["wh_cones"]),
            "factory_kilos": D(r["fac_kilos"]), "factory_cones": int(r["fac_cones"]),
            "total_kilos": total_k, "avg_cost": avg, "value": total_k * avg,
        })
    return perm.hide_money(out)


def balances_by_place():
    """تفصيل الرصيد لكل خيط في كل مخزن/جهة (للتصدير)."""
    return perm.hide_money(db.query(
        "SELECT y.name AS yarn, b.place_type, "
        "CASE WHEN b.place_type = 'warehouse' THEN w.name ELSE f.name END AS place, "
        "b.kilos, b.cones FROM yarn_balances b JOIN yarns y ON y.id = b.yarn_id "
        "LEFT JOIN warehouses w ON b.place_type = 'warehouse' AND w.id = b.place_id "
        "LEFT JOIN factories f ON b.place_type = 'factory' AND f.id = b.place_id "
        "WHERE b.kilos <> 0 OR b.cones <> 0 ORDER BY y.name, b.place_type"))
