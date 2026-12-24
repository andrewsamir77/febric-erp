"""شاشة التقارير الإضافية (§11): تقارير البرنامج القديم بفلتر تاريخ إجباري وتصدير Excel."""

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QFileDialog, QHBoxLayout,
                               QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)


from app.ui.flow import FlowLayout
from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp, export
from app.errors import BusinessError
from app.services import extra_reports as rp
from app.services import extra_reports2 as rp2
from app.services import extra_reports3 as rp3
from app.ui.doc_common import fill_combo, put_row, table


_EXTRA2 = {k: f for k, _t, f in rp2.REPORTS2}
_EXTRA3 = {k: f for k, _t, f in rp3.REPORTS3}


class ExtraReportsScreen(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.data = {"headers": [], "rows": [], "totals": None}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        top = FlowLayout()
        top.setSpacing(8)
        top.addWidget(QLabel("التقرير"))
        self.report = SearchCombo()
        self.report.setMinimumWidth(150)
        for key, title, _fn in (list(rp.REPORTS) + list(rp2.REPORTS2)
                                + list(rp3.REPORTS3)):
            self.report.addItem(title, key)
        self.report.currentIndexChanged.connect(self.on_report)
        top.addWidget(self.report)

        top.addWidget(QLabel("من"))
        self.start = QDateEdit()
        self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("yyyy-MM-dd")
        today = date.today()
        self.start.setDate(QDate(today.year, today.month, 1))
        self.start.setFixedWidth(130)
        top.addWidget(self.start)
        top.addWidget(QLabel("إلى"))
        self.end = QDateEdit()
        self.end.setCalendarPopup(True)
        self.end.setDisplayFormat("yyyy-MM-dd")
        self.end.setDate(QDate(today.year, today.month, today.day))
        self.end.setFixedWidth(130)
        top.addWidget(self.end)

        self.min_kilos = QLineEdit()
        self.min_kilos.setFixedWidth(90)
        self.min_kilos.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.min_kilos.setPlaceholderText("200")
        self.min_kilos.setVisible(False)
        top.addWidget(QLabel("أقل من (كيلو)"))
        self.min_kilos_label = top.itemAt(top.count() - 1).widget()
        self.min_kilos_label.setVisible(False)
        top.addWidget(self.min_kilos)

        self.filter_label = QLabel("")
        top.addWidget(self.filter_label)
        self.filter = SearchCombo()
        self.filter.setMinimumWidth(150)
        top.addWidget(self.filter)

        btn = QPushButton("عرض التقرير")
        btn.setObjectName("Primary")
        btn.setMinimumHeight(34)
        btn.clicked.connect(self.refresh)
        top.addWidget(btn)
        exp = QPushButton("تصدير Excel")
        exp.setMinimumHeight(34)
        exp.clicked.connect(self.export)
        top.addWidget(exp)
        lay.addLayout(top)

        self.summary = QLabel("")
        self.summary.setObjectName("Hint")
        lay.addWidget(self.summary)

        self.grid = table(["—"])
        lay.addWidget(self.grid, 1)
        self.on_report()

    # ---------------- الفلاتر ----------------
    def on_report(self):
        key = self.report.currentData()
        self.filter_label.setText("")
        self.filter.clear()
        if key == "customer_profits":
            self.filter_label.setText("العميل")
            fill_combo(self.filter, erp.customers_list(), lambda r: r["name"],
                       keep_empty=True)
            self.filter.setItemText(0, "كل العملاء")
        elif key == "dyehouse_manufacturing":
            self.filter_label.setText("المصبغة")
            fill_combo(self.filter, erp.dyehouses_list(), lambda r: r["name"],
                       keep_empty=True)
            self.filter.setItemText(0, "كل المصابغ")
        elif key == "order_tracking_summary":
            self.filter_label.setText("الحالة")
            self.filter.addItem("كل الحالات", None)
            self.filter.addItem("مفتوح", "open")
            self.filter.addItem("منفَّذ", "done")
            self.filter.addItem("ملغي", "cancelled")
        elif key == "stock_adjustments":
            self.filter_label.setText("المخزن")
            fill_combo(self.filter, erp.warehouses_list(), lambda r: r["name"],
                       keep_empty=True)
            self.filter.setItemText(0, "كل المخازن")
        elif key == "material_card":
            self.filter_label.setText("الصنف")
            fill_combo(self.filter, erp.products_list(), lambda r: r["name"],
                       keep_empty=True)
        elif key == "sales_volume":
            self.filter_label.setText("تجميع حسب")
            self.filter.addItem("العميل", "customer")
            self.filter.addItem("الصنف", "product")
            self.filter.addItem("المندوب", "rep")
        else:
            self.filter_label.setText("")
        shortage = key == "shortages"
        self.min_kilos.setVisible(shortage)
        self.min_kilos_label.setVisible(shortage)
        self.start.setEnabled(not shortage)
        self.end.setEnabled(not shortage)
        self.refresh()

    def _load(self):
        key = self.report.currentData()
        s, e = self.start.date().toPython(), self.end.date().toPython()
        val = self.filter.currentData()
        if key == "customer_profits":
            return rp.customer_profits(s, e, val)
        if key == "dyehouse_manufacturing":
            return rp.dyehouse_manufacturing(s, e, val)
        if key == "waste":
            return rp.waste(s, e)
        if key == "payment_methods":
            return rp.payment_methods(s, e)
        if key == "order_tracking":
            return rp.order_tracking(s, e)
        if key == "order_tracking_summary":
            return rp.order_tracking_summary(s, e, val)
        if key == "stock_adjustments":
            return rp.stock_adjustments(s, e, val)
        if key == "material_card":
            return rp.material_card(val, s, e)
        if key == "sales_volume":
            return rp.sales_volume(s, e, val or "customer")
        if key in _EXTRA2:
            return _EXTRA2[key](s, e, val)
        if key in _EXTRA3:
            return _EXTRA3[key](s, e, val)
        if key == "shortages":
            from app.money import parse_weight
            try:
                k = parse_weight(self.min_kilos.text() or "0", "أقل من")
            except Exception:
                raise BusinessError("اكتب رقم كيلو صحيح في خانة «أقل من».")
            return rp.shortages(k)
        raise BusinessError("التقرير ده مش موجود.")

    # ---------------- العرض ----------------
    def refresh(self):
        try:
            data = self._load()
        except BusinessError as ex:
            self.summary.setText(str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        self.data = data
        headers = data["headers"]
        self.grid.clear()
        self.grid.setColumnCount(len(headers))
        self.grid.setHorizontalHeaderLabels(headers)
        # أسماء الأطراف واللوطات تاخد عرضها الطبيعي بدل ما تتقطع
        # كل الأعمدة تاخد عرض محتواها، وآخر عمود (الإجمالي/القيمة) ياخد الباقي
        # علشان مايتقطعش نص ولا رقم
        last = len(headers) - 1
        for i in range(len(headers)):
            mode = (QHeaderView.ResizeMode.Stretch if i == last
                    else QHeaderView.ResizeMode.ResizeToContents)
            self.grid.horizontalHeader().setSectionResizeMode(i, mode)
        rows = data["rows"]
        self.grid.setRowCount(len(rows))
        for i, row in enumerate(rows):
            vals = []
            for v in row:
                if hasattr(v, "quantize"):
                    vals.append(f"{v:,.2f}")
                else:
                    vals.append(v)
            put_row(self.grid, i, vals)
        self.summary.setText(f"عدد السطور: {len(rows)}")

    def export(self):
        msg = export.blocked_message()
        if msg:
            QMessageBox.information(self, "تنبيه", msg)
            return
        if not self.data["headers"]:
            QMessageBox.warning(self, "تنبيه", "اعرض التقرير الأول.")
            return
        title = self.report.currentText()
        path, _ = QFileDialog.getSaveFileName(self, "احفظ ملف Excel", f"{title}.xlsx",
                                              "Excel (*.xlsx)")
        if not path:
            return
        totals = self.data.get("totals")
        if totals:
            totals = [float(v) if hasattr(v, "quantize") else v for v in totals]
        export.write_sheet(path, self.data["headers"], self.data["rows"],
                           title=title, totals=totals)
        QMessageBox.information(self, "تم", f"اتحفظ الملف: {path}")
