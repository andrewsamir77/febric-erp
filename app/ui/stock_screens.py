"""شاشات المخزن الستة: رصيد باللوط / رصيد مجمّع / قيمة — لكل من الجاهز والخام.

كل شاشة ليها `stage`: "ready" للجاهز والمصبوغ، "raw" للخام (في المخزن أو عند
المصبغة). الشاشات بتيجي في القايمة كستة مداخل منفصلة زي ما العميل طلب.
"""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from app.ui.search_combo import SearchCombo
from app.services import stock_inquiry, stock_value
from app.ui.doc_common import fill_combo, money, qty, table

STAGE_LABEL = {"ready": "الجاهز", "raw": "الخام"}


def _item(value):
    item = QTableWidgetItem(str(value))
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


class _Base(QWidget):
    stage = "ready"
    title = ""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.see_prices = bool(session.see_prices)
        self.rows = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        cap = QLabel(self.title)
        cap.setObjectName("SectionTitle")
        lay.addWidget(cap)
        note = QLabel(self.subtitle())
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        top.addWidget(QLabel("المخزن"))
        self.warehouse = SearchCombo()
        self.warehouse.setMinimumWidth(150)
        fill_combo(self.warehouse, stock_inquiry.filters()["warehouses"],
                   lambda r: r["name"], keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.warehouse)
        b = QPushButton("تحديث")
        b.clicked.connect(self.refresh)
        top.addWidget(b)
        top.addStretch(1)
        self.total_lbl = QLabel("")
        self.total_lbl.setStyleSheet("font-size:14px; font-weight:700;")
        top.addWidget(self.total_lbl)
        lay.addLayout(top)

        self.body = QVBoxLayout()
        lay.addLayout(self.body, 1)
        self.build_body()
        self.refresh()

    def subtitle(self):
        return ""

    def build_body(self):
        raise NotImplementedError

    def refresh(self):
        wid = self.warehouse.currentData()
        try:
            self.rows = stock_inquiry.rows_for(self.stage, wid)
        except Exception as ex:
            self.rows = []
            self.total_lbl.setText(f"تعذر تحميل البيانات: {ex}")
            return
        self.fill()
        t = stock_inquiry.totals(self.rows)
        txt = (f"{qty(t['kilos'])} كيلو — {t['count_tops']} توب — "
               f"{len(self.rows)} سطر")
        if t["value"] is not None:
            txt += f" — القيمة {money(t['value'])} ج.م"
        self.total_lbl.setText(txt)

    def fill(self):
        raise NotImplementedError


class StockByLotScreen(_Base):
    """رصيد المخزن باللوط."""

    def __init__(self, session, stage="ready"):
        self.stage = stage
        self.title = f"رصيد المخزن باللوط — {STAGE_LABEL[stage]}"
        super().__init__(session)

    def subtitle(self):
        if self.stage == "raw":
            return ("كيلو وعدد كل لوط خام: اللي في المخزن واللي لسه عند المصبغة "
                    "(بيظهر باسم المصبغة).")
        return "كيلو وعدد كل لوط جاهز/مصبوغ في المخزن، لوط لوط."

    def build_body(self):
        # الخام مالوش لون، فعمود اللون بيتشال من تقاريره
        heads = ["الصنف", "اللوط", "الموقع", "كيلو", "عدد", "تكلفة الكيلو", "القيمة"]
        if self.stage != "raw":
            heads.insert(1, "اللون")
        self.grid = table(heads)
        self.body.addWidget(self.grid, 1)

    def fill(self):
        self.grid.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            vals = [r["product"], r["lot_no"], r["warehouse"],
                    qty(r["kilos"]), r["count_tops"] or 0,
                    money(r["cost_per_kg"]), money(r["value"])]
            if self.stage != "raw":
                vals.insert(1, r["color"] or "—")
            for j, v in enumerate(vals):
                self.grid.setItem(i, j, _item(v))


class StockTotalScreen(_Base):
    """رصيد المخزن مجمّع — صنف ولون من غير لوطات."""

    def __init__(self, session, stage="ready"):
        self.stage = stage
        self.title = f"رصيد المخزن مجمّع — {STAGE_LABEL[stage]}"
        super().__init__(session)

    def subtitle(self):
        return ("إجمالي كل صنف/لون من غير تفصيل اللوطات: الكيلو والعدد والقيمة. "
                "التفصيل باللوط في شاشة «رصيد المخزن باللوط».")

    def build_body(self):
        heads = ["الصنف", "كيلو", "عدد", "عدد اللوطات", "القيمة"]
        if self.stage != "raw":
            heads.insert(1, "اللون")
        self.grid = table(heads)
        self.body.addWidget(self.grid, 1)

    def refresh(self):
        wid = self.warehouse.currentData()
        try:
            self.rows = stock_inquiry.rows_for(self.stage, wid)
        except Exception as ex:
            self.rows = []
            self.total_lbl.setText(f"تعذر تحميل البيانات: {ex}")
            return
        self.fill()
        t = stock_inquiry.totals(self.rows)
        txt = f"{qty(t['kilos'])} كيلو — {t['count_tops']} توب"
        if t["value"] is not None:
            txt += f" — القيمة {money(t['value'])} ج.م"
        self.total_lbl.setText(txt)

    def fill(self):
        groups = stock_inquiry.grouped(self.rows)
        self.grid.setRowCount(len(groups))
        for i, g in enumerate(groups):
            vals = [g["product"], g["color"], qty(g["kilos"]), g["count_tops"],
                    g["lots"], money(g["value"])]
            for j, v in enumerate(vals):
                self.grid.setItem(i, j, _item(v))
