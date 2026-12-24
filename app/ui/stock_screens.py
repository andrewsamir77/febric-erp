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

STAGE_LABEL = {"ready": "الجاهز", "raw": "الخام", None: "الكل"}


def _item(value):
    item = QTableWidgetItem(str(value))
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


class _Base(QWidget):
    stage = "ready"
    title = ""
    base_title = ""

    def __init__(self, session, stage="ready"):
        super().__init__()
        self.session = session
        self.stage = stage
        self.see_prices = bool(session.see_prices)
        self.rows = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        self.cap = QLabel("")
        self.cap.setObjectName("PageTitle")
        lay.addWidget(self.cap)
        self._update_title()
        note = QLabel(self.subtitle())
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        top.addWidget(QLabel("النوع"))
        self.stage_combo = SearchCombo()
        self.stage_combo.addItem("الكل", "")
        self.stage_combo.addItem("الجاهز", "ready")
        self.stage_combo.addItem("الخام", "raw")
        self.stage_combo.setCurrentIndex(max(0, self.stage_combo.findData(self.stage or "")))
        self.stage_combo.currentIndexChanged.connect(self._stage_changed)
        top.addWidget(self.stage_combo)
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

    def _update_title(self):
        label = STAGE_LABEL.get(self.stage)
        self.cap.setText(f"{self.base_title} — {label}" if self.stage else self.base_title)

    def _stage_changed(self):
        """تبديل النوع (كل/جاهز/خام): يحدّث العنوان والأعمدة والبيانات."""
        self.stage = self.stage_combo.currentData() or None
        self._update_title()
        self.refresh()

    def _apply_columns(self):
        """عمود اللون بيتخفي في عرض الخام (الخام مالوش لون)."""
        heads = [self.grid.horizontalHeaderItem(i).text()
                 for i in range(self.grid.columnCount())]
        if "اللون" in heads:
            self.grid.setColumnHidden(heads.index("اللون"), self.stage == "raw")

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
        self._apply_columns()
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
        self.base_title = "رصيد المخزن باللوط"
        super().__init__(session, stage)

    def subtitle(self):
        if self.stage == "raw":
            return ("كيلو وعدد كل لوط خام: اللي في المخزن واللي لسه عند المصبغة "
                    "(بيظهر باسم المصبغة).")
        return "كيلو وعدد كل لوط جاهز/مصبوغ في المخزن، لوط لوط."

    def build_body(self):
        # الخام مالوش لون، فعمود اللون بيتشال من تقاريره
        heads = ["الصنف", "اللون", "اللوط", "الموقع", "كيلو", "عدد",
                 "تكلفة الكيلو", "القيمة"]
        self.grid = table(heads)
        self.body.addWidget(self.grid, 1)

    def fill(self):
        self.grid.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            vals = [r["product"], r["color"] or "—", r["lot_no"], r["warehouse"],
                    qty(r["kilos"]), r["count_tops"] or 0,
                    money(r["cost_per_kg"]), money(r["value"])]
            for j, v in enumerate(vals):
                self.grid.setItem(i, j, _item(v))


class StockTotalScreen(_Base):
    """رصيد المخزن مجمّع — صنف ولون من غير لوطات."""

    def __init__(self, session, stage="ready"):
        self.base_title = "رصيد المخزن مجمّع"
        super().__init__(session, stage)

    def subtitle(self):
        return ("إجمالي كل صنف/لون من غير تفصيل اللوطات: الكيلو والعدد والقيمة. "
                "التفصيل باللوط في شاشة «رصيد المخزن باللوط».")

    def build_body(self):
        heads = ["الصنف", "اللون", "كيلو", "عدد", "عدد اللوطات", "القيمة"]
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
        self._apply_columns()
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
