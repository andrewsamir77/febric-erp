"""شاشة كارت اللوط: كل حركة اتعملت على اللوط بالترتيب من الشراء لآخر حركة."""

from decimal import Decimal

from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from app.ui.search_combo import SearchCombo
from app import lotcard
from app.ui.doc_common import money, put_row, qty, table

STAGE = {"ready": "جاهز", "dyed": "مصبوغ", "raw": "خام عند المصبغة"}


class LotCardScreen(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        lay = QVBoxLayout(self)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(QLabel("اللوط"))
        self.lot = SearchCombo()
        self.lot.setMinimumWidth(150)
        self.lot.setMinimumHeight(34)
        self.lot.currentIndexChanged.connect(self.load_card)
        top.addWidget(self.lot)
        btn = QPushButton("تحديث")
        btn.setMinimumHeight(34)
        btn.clicked.connect(self.reload)
        top.addWidget(btn)
        top.addStretch(1)
        lay.addLayout(top)

        self.facts = QLabel("")
        self.facts.setObjectName("Hint")
        self.facts.setWordWrap(True)
        lay.addWidget(self.facts)

        cap1 = QLabel("الرصيد الحالي في المخازن")
        cap1.setObjectName("SectionTitle")
        lay.addWidget(cap1)
        self.wh = table(["المخزن", "كيلو", "عدد", "القيمة"])
        hw = self.wh.horizontalHeader()
        hw.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hw.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.wh.setMinimumHeight(86)
        lay.addWidget(self.wh, 1)

        cap2 = QLabel("حركة اللوط بالترتيب")
        cap2.setObjectName("SectionTitle")
        lay.addWidget(cap2)
        self.grid = table(["التاريخ", "الحركة", "المستند", "الطرف", "المكان",
                           "كيلو", "عدد", "رصيد كيلو", "رصيد عدد", "ملاحظات"])
        hg = self.grid.horizontalHeader()
        hg.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hg.setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.grid, 3)

        self.summary = QLabel("")
        self.summary.setStyleSheet("font-weight:700; font-size:13px;")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)

        self.reload()

    def refresh(self):
        """يتنادى لما الشاشة تتفتح أو زرار تحديث يتضغط."""
        self.reload()

    def reload(self):
        current = self.lot.currentData()
        rows = lotcard.lots_list()
        self.lot.blockSignals(True)
        self.lot.clear()
        for r in rows:
            label = (f"{r['lot_no']} — {r['product']}"
                     f"{' / ' + r['color'] if r['color'] else ''} "
                     f"({STAGE.get(r['stage'], r['stage'])})")
            self.lot.addItem(label, r["id"])
        idx = self.lot.findData(current) if current is not None else -1
        if idx >= 0:
            self.lot.setCurrentIndex(idx)
        elif self.lot.count():
            self.lot.setCurrentIndex(0)
        self.lot.blockSignals(False)
        self.load_card()

    def load_card(self):
        lid = self.lot.currentData()
        self.grid.setRowCount(0)
        self.wh.setRowCount(0)
        if not lid:
            self.facts.setText("مفيش لوطات لسه.")
            self.summary.setText("")
            return

        f = lotcard.lot_facts(lid)
        parts = [f"اللوط {f['lot_no']}",
                 f"{f['product']}{' / ' + f['color'] if f['color'] else ''}",
                 f"الحالة: {STAGE.get(f['stage'], f['stage'])}",
                 f"المورد: {f['supplier'] or '—'}"]
        if f["dyehouse"]:
            parts.append(f"المصبغة: {f['dyehouse']}")
        if f["parent_lot"]:
            parts.append(f"لوط فرعي من {f['parent_lot']}")
        parts.append(f"تكلفة الكيلو: {money(f['cost_per_kg'])} ج.م")
        parts.append(f"الكمية الأصلية: {qty(f['kilos'])} كيلو / {f['count_tops']} توب")
        parts.append(f"المتاح دلوقتي: {qty(f['kilos_available'])} كيلو / "
                     f"{f['count_available']} توب")
        self.facts.setText(" — ".join(parts))

        rows = lotcard.lot_timeline(lid)
        self.grid.setRowCount(len(rows))
        in_k = out_k = Decimal("0")
        in_t = out_t = 0
        for i, r in enumerate(rows):
            in_k += Decimal(str(r["k_in"] or 0))
            out_k += Decimal(str(r["k_out"] or 0))
            in_t += int(r["t_in"] or 0)
            out_t += int(r["t_out"] or 0)
            dk = Decimal(str(r["k_in"] or 0)) - Decimal(str(r["k_out"] or 0))
            dt = int(r["t_in"] or 0) - int(r["t_out"] or 0)
            put_row(self.grid, i, [
                r["doc_date"], r["kind"], r["doc"], r["party"] or "—",
                r["place"] or "—", qty(dk) if dk else "—", dt if dt else "—",
                qty(r["bal_k"]), r["bal_t"], r["note"] or "—"])

        stock = lotcard.lot_balances(lid)
        self.wh.setRowCount(len(stock))
        value = Decimal("0")
        has_value = True
        for i, r in enumerate(stock):
            # القيمة بتتشال للي ما لوش صلاحية أسعار — شرطة بدل ما الشاشة تقع
            has_value = r.get("value") is not None
            if has_value:
                value += Decimal(str(r["value"] or 0))
            put_row(self.wh, i, [r["warehouse"], qty(r["kilos"]), r["count_tops"],
                                 money(r["value"]) if has_value else "—"])
        if not stock:
            put_row(self.wh, 0, ["مفيش رصيد في أي مخزن", "—", "—", "—"])

        value_txt = f" — قيمة الرصيد: {money(value)} ج.م" if has_value else ""
        self.summary.setText(
            f"عدد الحركات: {len(rows)} — داخل: {qty(in_k)} كيلو / {in_t} توب — "
            f"خارج: {qty(out_k)} كيلو / {out_t} توب — الرصيد الحالي: "
            f"{qty(f['kilos_available'])} كيلو / {f['count_available']} توب"
            + value_txt)
