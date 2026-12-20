"""شاشة 27 — تخطيط الأوامر: تنظيمي فقط، ما بتحجزش مخزون ولا بتعمل قيد."""

from decimal import Decimal

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)


from app.ui.errors import show_error
from app import erp
from app.errors import BusinessError
from app.services import planning as plan_svc
from app.ui.doc_common import (HistoryPanel, date_edit, fill_combo, put_row, qty,
                               table)
from app.ui.purchase_screen import count_spin, kilos_spin


class PlanScreen(QWidget):
    """أوامر التخطيط + التحويل لفاتورة بيع."""

    def __init__(self, session, navigate=None):
        super().__init__()
        self.session = session
        self.navigate = navigate
        self.can_edit = session.can_edit("plan_orders")
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "أمر تخطيط جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "العميل", "التسليم", "كيلو", "عدد", "الحالة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("customer", "customer", lambda v, r: v or "—"),
             ("due_date", "due_date", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("status", "status", lambda v, r: plan_svc.STATUS_LABEL.get(v, v))],
            ["الصنف", "اللون", "كيلو", "عدد", "أمر التصنيع"],
            [("product", "product", None), ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("mfg_order", "mfg_order", lambda v, r: v or "—")],
            load_docs=plan_svc.orders, load_lines=plan_svc.order_lines)
        self.tabs.addTab(self.history, "متابعة الطلبات")
        bar = QHBoxLayout()
        bar.addStretch(1)
        for label, status in (("تحت التنفيذ", "running"), ("خلص", "done"),
                              ("إلغاء الأمر", "cancelled")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, s=status: self.change_status(s))
            bar.addWidget(b)
        self.btn_invoice = QPushButton("تحويل لفاتورة بيع")
        self.btn_invoice.setObjectName("Primary")
        self.btn_invoice.clicked.connect(self.to_invoice)
        bar.addWidget(self.btn_invoice)
        self.history.layout().addLayout(bar)
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("أمر التخطيط تنظيمي بس: بيسجل المطلوب وتاريخ التسليم والحالة، "
                      "وما بيحجزش مخزون ولا بيكتب قيد. المخزون بيتحجز وقت البيع.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("العميل"))
        self.customer = QComboBox()
        self.customer.setMinimumWidth(210)
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"],
                   keep_empty=True)
        head.addWidget(self.customer)
        head.addWidget(QLabel("التسليم المطلوب"))
        self.due = QDateEdit()
        self.due.setCalendarPopup(True)
        self.due.setDisplayFormat("yyyy-MM-dd")
        self.due.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.due.setFixedWidth(130)
        self.due.setDate(QDate.currentDate().addDays(7))
        head.addWidget(self.due)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(240)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("الصنف"))
        self.product = QComboBox()
        self.product.setMinimumWidth(200)
        fill_combo(self.product, erp.products_list(), lambda r: r["name"], keep_empty=True)
        line.addWidget(self.product)
        line.addWidget(QLabel("اللون"))
        self.color = QComboBox()
        self.color.setMinimumWidth(150)
        fill_combo(self.color, erp.colors_list(), lambda r: r["name"], keep_empty=True)
        line.addWidget(self.color)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "الصنف", "اللون", "كيلو", "عدد"])
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("عدد السطور: 0")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ أمر التخطيط")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        return page

    def add_line(self):
        if not self.product.currentData():
            QMessageBox.warning(self, "تنبيه", "اختار الصنف.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو المطلوب لازم يكون أكبر من صفر.")
            return
        self.lines.append({"product_id": self.product.currentData(),
                           "color_id": self.color.currentData(), "kilos": kilos,
                           "count_tops": self.count.value(),
                           "product_name": self.product.currentText(),
                           "color_name": self.color.currentText() or "—"})
        self.fill_lines()
        self.kilos.setValue(Decimal("0"))
        self.count.setValue(0)

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            del self.lines[row]
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        for i, ln in enumerate(self.lines):
            put_row(self.grid, i, [i + 1, ln["product_name"], ln["color_name"],
                                   qty(ln["kilos"]), ln["count_tops"]])
        self.total_lbl.setText(f"عدد السطور: {len(self.lines)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = plan_svc.create_order(
                self.date.date().toPython(), self.customer.currentData(),
                self.due.date().toPython(), self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(self, "تم الحفظ",
                               f"اتحفظ أمر التخطيط برقم آلي {res['sys_no']}.")
        self.lines = []
        self.fill_lines()
        self.notes.clear()
        self.history.refresh()

    def selected(self):
        row = self.history.docs.currentRow()
        rows = getattr(self.history, "_doc_rows", [])
        if 0 <= row < len(rows):
            return rows[row]
        return None

    def change_status(self, status):
        doc = self.selected()
        if not doc:
            QMessageBox.warning(self, "تنبيه", "اختار الأمر من القايمة الأول.")
            return
        try:
            res = plan_svc.set_status(doc["id"], status)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        QMessageBox.information(self, "تم", f"الحالة بقت: {res['label']}")
        self.history.refresh()

    def to_invoice(self):
        doc = self.selected()
        if not doc:
            QMessageBox.warning(self, "تنبيه", "اختار الأمر من القايمة الأول.")
            return
        try:
            payload = plan_svc.to_invoice(doc["id"])
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        if self.navigate is None:
            return
        self.navigate("sales_invoice", payload)
