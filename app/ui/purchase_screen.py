"""شاشة 8 (أمر شراء منتج جاهز) وشاشة 9 (أمر شراء خام)."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from app import db, erp
from app.ui.doc_common import (HistoryPanel, code_field, date_edit, fill_combo,
                               money, put_row, qty, table)


def kilos_spin():
    s = QDoubleSpinBox()
    s.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
    s.setDecimals(3)
    s.setMaximum(1_000_000)
    s.setMinimum(0)
    s.setFixedWidth(110)
    s.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return s


def price_spin():
    s = QDoubleSpinBox()
    s.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
    s.setDecimals(2)
    s.setMaximum(10_000_000)
    s.setMinimum(0)
    s.setFixedWidth(110)
    s.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return s


def count_spin():
    s = QSpinBox()
    s.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
    s.setMaximum(1_000_000)
    s.setMinimum(0)
    s.setFixedWidth(90)
    s.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return s


class PurchaseScreen(QWidget):
    def __init__(self, kind, session):
        super().__init__()
        self.kind = kind
        self.session = session
        self.can_edit = session.can_edit("po_ready" if kind == "ready" else "po_raw")
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "فاتورة جديدة")

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الفاتورة", "التاريخ", "المورد",
             "المخزن" if kind == "ready" else "المصبغة",
             "كيلو", "عدد", "الإجمالي"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("dest", "dest", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("total", "total", lambda v, r: money(v))],
            (["الصنف", "اللون", "اللوط", "كيلو", "عدد", "السعر", "الإجمالي"]
             if kind == "ready" else
             ["الصنف", "اللوط", "كيلو", "عدد", "السعر", "الإجمالي"]),
            ([("product", "product", None), ("color", "color", lambda v, r: v or "—"),
              ("lot", "lot_no", None), ("kilos", "kilos", lambda v, r: qty(v)),
              ("count", "count_tops", lambda v, r: v),
              ("price", "price", lambda v, r: money(v)),
              ("total", "total", lambda v, r: money(v))] if kind == "ready" else
             [("product", "product", None),
              ("lot", "lot_no", None), ("kilos", "kilos", lambda v, r: qty(v)),
              ("count", "count_tops", lambda v, r: v),
              ("price", "price", lambda v, r: money(v)),
              ("total", "total", lambda v, r: money(v))]),
            load_docs=lambda: erp.purchase_docs(kind),
            load_lines=erp.purchase_lines)
        self.tabs.addTab(self.history, "الفواتير السابقة")
        self.history.refresh()

    # ---------- تبويب الإدخال ----------
    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.date = date_edit()
        head.addWidget(QLabel("التاريخ"))
        head.addWidget(self.date)

        head.addWidget(QLabel("المورد"))
        self.supplier = QComboBox()
        self.supplier.setMinimumWidth(210)
        fill_combo(self.supplier, erp.suppliers_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.supplier)
        head.addWidget(QLabel("كود المورد"))
        self.supplier_code = code_field()
        head.addWidget(self.supplier_code)
        self.supplier.currentIndexChanged.connect(self.on_supplier)

        head.addWidget(QLabel("المخزن اللي هتدخل فيه" if self.kind == "ready"
                             else "المصبغة اللي هيروح لها"))
        self.dest = QComboBox()
        self.dest.setMinimumWidth(180)
        rows = erp.warehouses_list() if self.kind == "ready" else erp.dyehouses_list()
        fill_combo(self.dest, rows, lambda r: r["name"], keep_empty=True)
        head.addWidget(self.dest)
        head.addStretch(1)
        lay.addLayout(head)

        head2 = QHBoxLayout()
        head2.setSpacing(8)
        head2.addWidget(QLabel("رقم فاتورة المورد"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(160)
        head2.addWidget(self.serial)
        head2.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(260)
        head2.addWidget(self.notes)
        head2.addStretch(1)
        lay.addLayout(head2)

        # سطر الإدخال
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("الصنف"))
        self.product = QComboBox()
        self.product.setMinimumWidth(160)
        fill_combo(self.product, db.query("SELECT id, name FROM products WHERE active ORDER BY name"),
                   lambda r: r["name"], keep_empty=True)
        line.addWidget(self.product)

        # اللون للجاهز بس: الخام بيتصبغ بعدين، فلونه بيتحدد وقت الاستلام من المصبغة
        self.color = None
        if self.kind == "ready":
            line.addWidget(QLabel("اللون"))
            self.color = QComboBox()
            self.color.setMinimumWidth(130)
            fill_combo(self.color,
                       db.query("SELECT id, name FROM colors WHERE active ORDER BY name"),
                       lambda r: r["name"], keep_empty=True)
            line.addWidget(self.color)

        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        line.addWidget(QLabel("سعر الكيلو"))
        self.price = price_spin()
        line.addWidget(self.price)
        self.btn_add = QPushButton("إضافة سطر")
        self.btn_add.setObjectName("Primary")
        self.btn_add.clicked.connect(self.add_line)
        line.addWidget(self.btn_add)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "الصنف", "اللون", "كيلو", "عدد", "سعر الكيلو",
                           "الإجمالي"] if self.kind == "ready" else
                          ["#", "الصنف", "كيلو", "عدد", "سعر الكيلو", "الإجمالي"])
        lay.addWidget(self.grid, 1)

        foot = QHBoxLayout()
        self.btn_del = QPushButton("حذف السطر المحدد")
        self.btn_del.clicked.connect(self.del_line)
        foot.addWidget(self.btn_del)
        foot.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0.00 ج.م")
        self.total_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        foot.addWidget(self.total_lbl)
        self.btn_save = QPushButton("حفظ الفاتورة")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(self.btn_save)
        lay.addLayout(foot)

        hint = QLabel(
            "كل سطر بياخد لوط لوحده (رقم اللوط بيظهر في جدول الفواتير السابقة)."
            if self.kind == "ready" else
            "كل سطر بياخد لوط لوحده، والخام بيروح للمصبغة مش لمخزن. "
            "الاستلام من المصبغة بيدخل المخزن ويحسب التكلفة بعد الهدر.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        if not self.can_edit:
            for w in (self.btn_add, self.btn_save, self.btn_del):
                w.setEnabled(False)
            hint.setText("عندك صلاحية عرض بس على الشاشة دي.")
        self.on_supplier()
        return page

    def on_supplier(self):
        sid = self.supplier.currentData()
        self.supplier_code.setText(str(sid) if sid else "")

    # ---------- السطور ----------
    def add_line(self):
        pid = self.product.currentData()
        if not pid:
            QMessageBox.warning(self, "تنبيه", "اختار الصنف")
            return
        k, c, p = self.kilos.value(), self.count.value(), self.price.value()
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو")
            return
        if c <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب العدد")
            return
        color_id = self.color.currentData() if self.color else None
        self.lines.append({"product_id": pid,
                           "product": self.product.currentText(),
                           "color_id": color_id,
                           "color": self.color.currentText() if color_id else "",
                           "kilos": Decimal(str(k)), "count_tops": c,
                           "price": Decimal(str(p))})
        self.kilos.setValue(0)
        self.count.setValue(0)
        self.fill_lines()

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            self.lines.pop(row)
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        total = Decimal("0")
        for i, ln in enumerate(self.lines, 1):
            line_total = ln["kilos"] * ln["price"]
            total += line_total
            row = [i, ln["product"]]
            if self.kind == "ready":
                row.append(ln["color"] or "—")
            row += [qty(ln["kilos"]), ln["count_tops"], money(ln["price"]),
                    money(line_total)]
            put_row(self.grid, i - 1, row)
        self.total_lbl.setText(f"الإجمالي: {money(total)} ج.م")

    # ---------- الحفظ ----------
    def save(self):
        if not self.can_edit:
            return
        try:
            res = erp.create_purchase(
                self.kind, self.date.date().toPython(),
                self.supplier.currentData(), self.dest.currentData(),
                self.serial.text().strip(), self.notes.text().strip(), self.lines)
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظت الفاتورة برقم آلي {res['sys_no']}.\n"
            f"عدد اللوطات: {len(self.lines)}")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.history.refresh()

    def refresh(self):
        self.history.refresh()
