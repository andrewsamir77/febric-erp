"""شاشة استعلام المخزون (بدل الجرد).

المستخدم بيختار: كل الأصناف أو صنف/خامة واحدة، لون، ومخزن — ويشوف الكيلو
والعدد (والقيمة لو معاه صلاحية الأسعار)، ويصدّر Excel ويقارن بنفسه.
"""

from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from app.ui.search_combo import SearchCombo
from app import export
from app.money import fmt_qty
from app.services import stock_inquiry
from app.ui.doc_common import fill_combo, money, qty, table


class StockInquiryScreen(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.rows = []
        self.totals = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        cap = QLabel("استعلام المخزون")
        cap.setObjectName("SectionTitle")
        lay.addWidget(cap)
        note = QLabel("اختار الصنف أو اللون أو المخزن (أو سيبهم على «الكل») وشوف "
                      "الكيلو والعدد. مفيش جرد ولا تسوية فروق — بتقارن بنفسك، "
                      "وتقدر تصدّر Excel.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.product = SearchCombo()
        self.color = SearchCombo()
        self.warehouse = SearchCombo()
        for label, combo in (("الصنف", self.product), ("اللون", self.color),
                             ("المخزن", self.warehouse)):
            top.addWidget(QLabel(label))
            combo.setMinimumWidth(150)
            top.addWidget(combo)
        top.addStretch(1)
        b_show = QPushButton("عرض")
        b_show.setObjectName("Primary")
        b_show.clicked.connect(self.refresh)
        top.addWidget(b_show)
        self.btn_export = QPushButton("تصدير Excel")
        self.btn_export.clicked.connect(self.export_excel)
        top.addWidget(self.btn_export)
        lay.addLayout(top)

        self.grid = table(["الصنف", "اللون", "اللوط", "المخزن", "كيلو", "عدد", "القيمة"])
        lay.addWidget(self.grid, 1)

        self.total_lbl = QLabel("")
        self.total_lbl.setStyleSheet("font-weight:700;")
        lay.addWidget(self.total_lbl)

        for combo, data in ((self.product, "products"), (self.color, "colors"),
                            (self.warehouse, "warehouses")):
            combo.currentIndexChanged.connect(self.refresh)
        self.load_filters()
        self.refresh()

    def load_filters(self):
        f = stock_inquiry.filters()
        for combo, key in ((self.product, "products"), (self.color, "colors"),
                           (self.warehouse, "warehouses")):
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("الكل", None)
            for r in f[key]:
                combo.addItem(r["name"], r["id"])
            combo.blockSignals(False)

    def refresh(self):
        try:
            self.rows, self.totals = stock_inquiry.inquiry(
                self.product.currentData(), self.color.currentData(),
                self.warehouse.currentData())
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            self.rows, self.totals = [], {}
        self.grid.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            vals = [r["product"], r["color"], r["lot_no"], r["warehouse"],
                    qty(r["kilos"]), r["count_tops"], money(r.get("value"))]
            for j, v in enumerate(vals):
                from PySide6.QtWidgets import QTableWidgetItem
                self.grid.setItem(i, j, QTableWidgetItem("—" if v is None else str(v)))
        value = self.totals.get("value")
        self.total_lbl.setText(
            f"الإجمالي: {fmt_qty(self.totals.get('kilos', 0))} كيلو — "
            f"{self.totals.get('count_tops', 0)} توب"
            + (f" — القيمة {money(value)} ج.م" if value is not None else ""))

    def export_excel(self):
        msg = export.blocked_message()
        if msg:
            QMessageBox.information(self, "تنبيه", msg)
            return None
        if not self.rows:
            QMessageBox.information(self, "تمام", "مفيش بيانات تتصدّر.")
            return None
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "استعلام المخزون.xlsx",
                                              "Excel (*.xlsx)")
        if not path:
            return None
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        return self.write_excel(path)

    def write_excel(self, path):
        """التصدير الفعلي (منفصل عن نافذة الملف علشان يتختبر)."""
        headers = ["الصنف", "اللون", "اللوط", "المخزن", "كيلو", "عدد", "القيمة"]
        rows = [[r["product"], r["color"], r["lot_no"], r["warehouse"],
                 r["kilos"], r["count_tops"], r.get("value")] for r in self.rows]
        totals = ["الإجمالي", "", "", "", self.totals.get("kilos"),
                  self.totals.get("count_tops"), self.totals.get("value")]
        export.write_sheet(path, headers, rows, title="استعلام المخزون", totals=totals)
        QMessageBox.information(self, "تم", f"اتصدّر إلى {path}")
        return path
