"""شاشة «قيمة المخزون»: كل لوط بتكلفته، والضغط على اللوط يوري حركة تكلفته.

التكلفة اتشالت من شاشة البيع وبتتشاف هنا بس.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton,
                               QSplitter, QVBoxLayout, QWidget)

from app.ui.search_combo import SearchCombo
from app.services import stock_value
from app.ui.doc_common import fill_combo, money, qty, table


STAGE_AR = {"raw": "خام", "dyed": "مصبوغ", "ready": "جاهز"}


class StockValueScreen(QWidget):
    def __init__(self, session, stage=None):
        super().__init__()
        self.session = session
        self.stage = stage
        self.rows = []
        self.see_prices = bool(session.see_prices)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        self.cap = QLabel("")
        self.cap.setObjectName("PageTitle")
        self._update_title()
        lay.addWidget(self.cap)
        note = QLabel("اضغط على أي لوط تشوف حركة تكلفته: من فين جت — الشراء، "
                      "استلام المصبغة، أو إعادة التقييم.")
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
        fill_combo(self.warehouse, stock_value.warehouses(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.warehouse)
        b = QPushButton("تحديث")
        b.clicked.connect(self.refresh)
        top.addWidget(b)
        top.addStretch(1)
        self.total_lbl = QLabel("")
        self.total_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        top.addWidget(self.total_lbl)
        lay.addLayout(top)

        split = QSplitter(Qt.Orientation.Vertical)
        heads = ["اللوط", "الصنف", "اللون", "الحالة", "المخزن", "كيلو", "عدد",
                 "تكلفة الكيلو", "القيمة"]
        self.grid = table(heads)
        self.grid.itemSelectionChanged.connect(self.show_movements)
        split.addWidget(self.grid)

        box = QWidget()
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 6, 0, 0)
        bv.setSpacing(6)
        self.move_cap = QLabel("حركة التكلفة")
        self.move_cap.setObjectName("SectionTitle")
        bv.addWidget(self.move_cap)
        self.moves = table(["التاريخ", "المصدر", "المستند", "كيلو",
                            "تكلفة الكيلو", "التفاصيل"])
        bv.addWidget(self.moves, 1)
        split.addWidget(box)
        split.setSizes([420, 220])
        lay.addWidget(split, 1)

        if not self.see_prices:
            self.total_lbl.setText("عرض الكميات بس (بدون أسعار)")
        self.refresh()

    def _update_title(self):
        label = {"ready": " — الجاهز", "raw": " — الخام"}.get(self.stage or "", "")
        self.cap.setText("قيمة المخزون — كل لوط بتكلفته" + label)

    def _stage_changed(self):
        self.stage = self.stage_combo.currentData() or None
        self._update_title()
        self.refresh()

    def refresh(self):
        self.grid.setColumnHidden(2, self.stage == "raw")
        wid = self.warehouse.currentData()
        try:
            self.rows = stock_value.lots_with_cost(wid, self.stage)
        except Exception as ex:
            self.rows = []
            self.move_cap.setText(f"تعذر تحميل البيانات: {ex}")
        self.grid.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            vals = [r["lot_no"], r["product"], r["color"] or "—",
                    STAGE_AR.get(r["stage"], r["stage"]),
                    r["warehouse"] or "—", qty(r["kilos"]), r["count_tops"] or 0,
                    money(r["cost_per_kg"]), money(r["value"])]
            for j, v in enumerate(vals):
                self.grid.setItem(i, j, self._item(v))
        if self.see_prices:
            total = stock_value.total_value(self.rows)
            self.total_lbl.setText(f"إجمالي القيمة: {money(total)} ج.م "
                                   f"({len(self.rows)} لوط)")
        if self.rows:
            self.grid.selectRow(0)
            self.show_movements(self.rows[0]["id"])
        else:
            self.moves.setRowCount(0)

    @staticmethod
    def _item(value):
        from PySide6.QtWidgets import QTableWidgetItem
        item = QTableWidgetItem(str(value))
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        return item

    def current_lot_id(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.rows):
            return self.rows[row]["id"]
        return None

    def show_movements(self, lot_id=None):
        lot_id = lot_id or self.current_lot_id()
        if not lot_id:
            return
        lot = next((r for r in self.rows if r["id"] == lot_id), None)
        if lot:
            self.move_cap.setText(
                f"حركة التكلفة — اللوط {lot['lot_no']} ({lot['product']}) — "
                f"التكلفة الحالية {money(lot['cost_per_kg'])} ج.م/كيلو")
        try:
            moves = stock_value.cost_movements(lot_id)
        except Exception as ex:
            self.move_cap.setText(f"تعذر تحميل حركة التكلفة: {ex}")
            return
        self.moves.setRowCount(len(moves))
        for i, m in enumerate(moves):
            vals = [str(m["date"]), m["source"], m["doc"], qty(m["kilos"]),
                    money(m["cost"]), m["note"]]
            for j, v in enumerate(vals):
                self.moves.setItem(i, j, self._item(v))
