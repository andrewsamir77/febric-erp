"""دورات شغل عشوائية كاملة، المتوقع في كل دورة محسوب من غير البرنامج.

من جذر المشروع، على قاعدة فاضية:  python many_cycles.py [عدد الدورات] [seed]
"""
import collections, os, random, sys, time
sys.path.insert(0, os.getcwd())
if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")
from decimal import Decimal as D, ROUND_HALF_UP
from app import auth, db
from app.services import (accounting as A, cash, codes, context, documents as Doc, dye,
                          purchases as P, returns as R, sales as S, stock_value as SV,
                          transfers as T)

if db.query("select 1 from information_schema.tables where table_schema='public' limit 1"):
    sys.exit("القاعدة مش فاضية — مش هشتغل.")
db.init_schema(); db.query(open("sample_data.sql", encoding="utf-8").read())
context.set_user(auth.login("admin", "admin"))
N, SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 300, int(sys.argv[2]) if len(sys.argv) > 2 else 1
rng = random.Random(SEED)
m = lambda x: D(x).quantize(D("0.01"), ROUND_HALF_UP)
q, bal = db.query, A.account_balance
tre = codes.save("treasuries", None, {"name": "خزينة", "kind": "cash"})
wh2 = codes.save("warehouses", None, {"name": "مخزن تاني"})
stats, bad, drift, done = collections.Counter(), [], D(0), 0

def check(i, what, got, want, tol="0.01"):
    stats["checks"] += 1
    if abs(D(str(got)) - D(str(want))) > D(tol):
        bad.append(f"دورة {i} — {what}: {got} (متوقع {want})")

def lot_value(ids):
    return D(q("select coalesce(sum(round(b.kilos*l.cost_per_kg,2)),0) v from stock_balances b "
               "join lots l on l.id=b.lot_id where l.id=any(%s) and l.status='active'", (ids,))[0]["v"])

def cycle(i):
    global drift
    day = lambda n: f"2026-12-{n:02d}"
    sup = codes.save("suppliers", None, {"name": f"مورد {i}"})
    cus = codes.save("customers", None, {"name": f"عميل {i}"})
    dh = codes.save("dyehouses", None, {"name": f"مصبغة {i}"})
    base = {c: bal(c) for c in ("1300", "4100", "4200", "4300", f"1100-{tre}")}
    kg, price, tops = D(rng.randint(50, 500)), D(rng.randint(20, 90)), 10
    dyed = rng.random() < 0.6
    owed_dyer = D(0)
    if dyed:
        p = P.create_purchase("raw", day(1), sup, dh, f"c{i}", "", [{"product_id": 1, "kilos": kg, "count_tops": tops}])
        ln = q("select id,lot_id from purchase_lines where doc_id=%s", (p["doc_id"],))[0]
        P.set_prices(p["doc_id"], {ln["id"]: price})
        basis = rng.choice(["ready", "raw"]); waste = rng.choice([0, 5, 8, 12])
        fin = kg - D(int(kg) * waste // 100); rate, pack = D(rng.randint(5, 30)), D(rng.randint(0, 15))
        # جزء من الحالات: إذن استلام غير مسعّر والتسعير بيحصل بعدين (زي ما بيحصل
        # لما فاتورة المصبغة توصل متأخرة). الكيلو محجوز من لحظة إنشاء الإذن،
        # فلازم أي حركة عليه تترفض، ولازم 1310 يفضل مطابق بعد التسعير المتأخر.
        late = rng.random() < 0.35
        line = {"lot_id": ln["lot_id"], "raw_kilos": kg, "finished_kilos": fin,
                "count_tops": tops, "color_id": 1}
        if not late:
            line["dye_price"] = rate
            line["pack_price"] = pack
        r = dye.create_dye_receipt(day(3), dh, 1, f"d{i}", "", [line], basis=basis)
        lot = q("select lot_id from dye_receipt_lines where doc_id=%s", (r["doc_id"],))[0]["lot_id"]
        if late:
            dh2 = codes.save("dyehouses", None, {"name": f"مصبغة تانية {i}"})
            held_msg = ""
            try:
                T.create_dye_transfer(day(3), dh, dh2, "", "",
                                      [{"lot_id": lot, "kilos": D(1), "count_tops": 0}])
            except Exception as ex:                              # noqa: BLE001
                held_msg = str(ex)
            check(i, "تحويل الكيلو المحجوز على إذن غير مسعّر يترفض", 1 if held_msg else 0, 1)
            check(i, "رسالة الرفض بتسمّي رقم الإذن",
                  1 if f"{r['sys_no']}/d{i}" in held_msg else 0, 1)
            stats["استلام غير مسعّر ثم تسعير متأخر"] += 1
            rv = D(str(SV.total_value(SV.lots_with_cost(stage="raw"))))
            check(i, "1310 قبل التسعير المتأخر", bal("1310"), rv, "0.05")
            lines = dye.lines_with_ids(r["doc_id"])
            dye.set_dye_prices(r["doc_id"], {lines[0]["id"]: {"dye_price": str(rate),
                                                              "pack_price": str(pack)}})
            rv = D(str(SV.total_value(SV.lots_with_cost(stage="raw"))))
            check(i, "1310 بعد التسعير المتأخر", bal("1310"), rv, "0.05")
        owed_dyer = m((fin if basis == "ready" else kg) * rate + tops * pack)
        total = m(kg * price) + owed_dyer; stats["صباغة"] += 1
    else:
        p = P.create_purchase("ready", day(1), sup, 1, f"c{i}", "", [{"product_id": 1, "color_id": 1, "kilos": kg,
            "count_tops": tops, "price": price}])
        lot = q("select lot_id from purchase_lines where doc_id=%s", (p["doc_id"],))[0]["lot_id"]
        fin, total = kg, m(kg * price); stats["شراء جاهز"] += 1
    q("update lots set sale_price=%s where id=%s", (200, lot))
    check(i, "المورد بعد الشراء", bal(f"2100-{sup}"), -m(kg * price))
    check(i, "المصبغة", bal(f"2200-{dh}"), -owed_dyer)
    check(i, "1300 بعد الدخول", bal("1300") - base["1300"], total, "0.02")

    ids, sell_lot, wh = [lot], lot, 1
    if rng.random() < 0.3:
        moved = D(rng.randint(10, int(fin) - 10))
        t = T.create_warehouse_transfer(day(4), 1, wh2, "", "", [{"lot_id": lot, "kilos": moved, "count_tops": 3}])
        sell_lot = q("select new_lot_id n from transfer_lines where doc_id=%s", (t["doc_id"],))[0]["n"]
        ids.append(sell_lot); wh, available = wh2, moved; stats["تحويل مخزن"] += 1
    else:
        available = fin
    qty, sp = D(rng.randint(5, int(available))), D(rng.randint(100, 200))
    gross = m(qty * sp); pct = rng.choice([0, 0, 5, 10]); disc = m(gross * pct / 100); net = gross - disc
    pay = rng.choice(["cash", "credit"])
    s = S.create_sale(day(5), cus, None, pay, f"f{i}", "", [{"lot_id": sell_lot, "kilos": qty, "count_tops": 1,
        "price": sp}], warehouse_id=wh, discount=disc, **({"treasury_id": tre} if pay == "cash" else {}))
    stats["بيع " + ("نقدي" if pay == "cash" else "آجل")] += 1; stats["بيع بخصم"] += bool(disc)
    check(i, "العميل بعد البيع", bal(f"1200-{cus}"), 0 if pay == "cash" else net)

    back, value = D(0), D(0)
    if rng.random() < 0.5:
        back = D(rng.randint(1, int(qty))); value = m(back * sp * (100 - pct) / D(100))
        def give():
            return R.create_customer_return(day(7), cus, None, "r", "", [{"lot_id": sell_lot, "kilos": back,
                                            "count_tops": 0}], warehouse_id=wh)
        got = give(); check(i, "قيمة المرتجع", got["total"], value); value = D(str(got["total"]))
        stats["مرتجع"] += 1
        if rng.random() < 0.3:
            Doc.cancel_document("returns_customer", got["doc_id"], "غلط"); value = D(str(give()["total"]))
            stats["إلغاء مرتجع وتسجيله تاني"] += 1

    due = (net if pay == "credit" else D(0)) - value
    check(i, "العميل قبل التسوية", bal(f"1200-{cus}"), due)
    if due > 0:
        rc = cash.create_receipt(day(8), cus, due, "cash", tre); stats["تحصيل"] += 1
        if rng.random() < 0.2:
            Doc.cancel_document("receipts", rc["doc_id"], "غلط"); cash.create_receipt(day(9), cus, due, "cash", tre)
            stats["إلغاء تحصيل"] += 1
    elif due < 0:
        cash.create_payment(day(8), "customer", cus, -due, "cash", tre); stats["رد فلوس للعميل"] += 1
    cash.create_payment(day(10), "supplier", sup, m(kg * price), "cash", tre)
    if owed_dyer:
        cash.create_payment(day(10), "dyehouse", dh, owed_dyer, "cash", tre)

    for code, name in ((f"1200-{cus}", "العميل"), (f"2100-{sup}", "المورد"), (f"2200-{dh}", "المصبغة")):
        check(i, f"{name} في الآخر", bal(code), 0)
    money_in = (net if pay == "cash" else D(0)) + max(due, D(0)) - max(-due, D(0))
    check(i, "الخزينة", bal(f"1100-{tre}") - base[f"1100-{tre}"], money_in - m(kg * price) - owed_dyer)
    check(i, "الإيراد", -(bal("4100") - base["4100"]), gross)
    check(i, "الخصم", bal("4300") - base["4300"], disc)
    check(i, "المرتجعات", bal("4200") - base["4200"], value)
    kilos = q("select coalesce(sum(kilos),0) k from stock_ledger where lot_id=any(%s)", (ids,))[0]["k"]
    check(i, "رصيد الكيلو", kilos, fin - qty + back, "0.001")
    diff = abs((bal("1300") - base["1300"]) - lot_value(ids)); drift = max(drift, diff)
    check(i, "1300 مقابل المخزون", diff, 0, "0.05")
    dr, cr = A.totals(); check(i, "ميزان المراجعة", dr, cr)

start = time.time()
for i in range(1, N + 1):
    if time.time() - start > 260: break
    try:
        cycle(i)
    except Exception as ex:
        bad.append(f"دورة {i} — {type(ex).__name__}: {str(ex)[:160]}")
    done += 1
print(f"seed {SEED}: دورات {done}، تحققات {stats.pop('checks', 0)}، مشاكل {len(bad)}، أكبر فرق تقريب {drift}")
print(dict(stats))
for line in bad[:12]: print("  ", line)
sys.exit(1 if bad else 0)
