"""كارت اللوط: تاريخ اللوط كامل بالترتيب مع رصيد جاري."""

from decimal import Decimal

from app.money import D
from app.repos import lotcard as repo, stock
from app.services import perm


def lots_list():
    return repo.lots_list()


def lot_facts(lot_id):
    """بيانات اللوط الأساسية (dict واحد) — التكلفة بتتشال للي ما يشوفش الأسعار."""
    row = repo.lot_facts(lot_id)
    if row is None:
        return None
    return perm.hide_money([row])[0]


def lot_balances(lot_id):
    """رصيد اللوط في كل مخزن على حدة (من دفتر المخزون)."""
    return stock.balances_for_lot(lot_id)


def lot_timeline(lot_id):
    """الحركات بالترتيب. المستند الملغي بيظهر بحالته وبسيب الرصيد زي ما هو."""
    rows = repo.timeline(lot_id)
    out, bk, bt = [], Decimal("0"), 0
    for r in rows:
        r = dict(r)
        posted = (r.get("status") or "posted") == "posted"
        if posted:
            bk += D(r["k_in"]) - D(r["k_out"])
            bt += int(r["t_in"] or 0) - int(r["t_out"] or 0)
        r["bal_k"] = bk
        r["bal_t"] = bt
        r["doc"] = f"{r['sys_no']} / {r['serial']}" if r["serial"] else str(r["sys_no"])
        out.append(r)
    return perm.hide_money(out)
