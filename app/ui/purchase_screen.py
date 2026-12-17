"""شاشة 8 (أمر شراء منتج جاهز) وشاشة 9 (أمر شراء خام)."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton,
                               QSpinBox, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from app import erp
from app.services import codes as codes_svc
from app.services import label_page
from app.ui import print_flow
from app.ui.doc_common import (DecimalEdit, HistoryPanel, code_field, date_edit,
                               dec, fill_combo, money, put_row, qty, table)


def kilos_spin():
    """وزن: 3 خانات عشرية (الكيلو والجرام)، أرقام هندية وفاصلة عربية مقبولة."""
    return DecimalEdit(places=3, width=110, label="الكيلو", example="1.350")


def price_spin():
    """سعر الكيلو: خانتين عشريتين للعرض والإدخال."""
    return DecimalEdit(places=2, width=110, label="سعر الكيلو", example="165.25")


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
        self.see_prices = bool(session.see_prices)
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "فاتورة جديدة")

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الفاتورة", "التاريخ", "المورد",
             "المخزن" if kind == "ready" else "المصبغة",
             "كيلو", "عدد", "الإجمالي", "الحالة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("dest", "dest", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("total", "total", lambda v, r: money(v)),
             ("priced", "priced", lambda v, r: "" if v is None or v else "ناقص سعر")],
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
            load_lines=erp.purchase_lines,
            print_title=("أمر شراء منتج جاهز" if kind == "ready"
                         else "أمر شراء خام"))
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
        fill_combo(self.product, codes_svc.active("products"),
                   lambda r: r["name"], keep_empty=True)
        line.addWidget(self.product)

        # اللون للجاهز بس: الخام بيتصبغ بعدين، فلونه بيتحدد وقت الاستلام من المصبغة
        self.color = None
        if self.kind == "ready":
            line.addWidget(QLabel("اللون"))
            self.color = QComboBox()
            self.color.setMinimumWidth(130)
            fill_combo(self.color, codes_svc.active("colors"),
                       lambda r: r["name"], keep_empty=True)
            line.addWidget(self.color)

        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        self.price_label = QLabel("سعر الكيلو")
        line.addWidget(self.price_label)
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
        self.btn_price = QPushButton("تسعير مستند محفوظ")
        self.btn_price.setToolTip("لأوامر الشراء اللي اتسجلت بالكميات بس ولسه بدون سعر")
        self.btn_price.clicked.connect(self.open_pricing)
        foot.addWidget(self.btn_price)
        lay.addLayout(foot)

        hint = QLabel(
            "كل سطر بياخد لوط لوحده (رقم اللوط بيظهر في جدول الفواتير السابقة)."
            if self.kind == "ready" else
            "كل سطر بياخد لوط لوحده، والخام بيروح للمصبغة مش لمخزن. "
            "الاستلام من المصبغة بيدخل المخزن ويحسب التكلفة بعد الهدر.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        if not self.see_prices:
            self.price.setVisible(False)
            self.price_label.setVisible(False)
            hint.setText("بنسجل الكميات بس. السعر بيتحدد بعد كده من اللي معاه "
                         "صلاحية الأسعار.")
        self.btn_price.setVisible(self.see_prices)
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
        price_value = Decimal(str(p)) if self.see_prices else None
        self.lines.append({"product_id": pid,
                           "product": self.product.currentText(),
                           "color_id": color_id,
                           "color": self.color.currentText() if color_id else "",
                           "kilos": Decimal(str(k)), "count_tops": c,
                           "price": price_value})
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
            line_total = dec(ln["kilos"]) * dec(ln["price"])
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
        self.offer_print(res, self.serial.text().strip())
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.history.refresh()

    def open_pricing(self):
        """نافذة تسعير أمر شراء محفوظ من غير سعر."""
        if not self.see_prices:
            return
        try:
            docs = erp.unpriced_docs(self.kind)
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        if not docs:
            QMessageBox.information(self, "تمام", "مفيش أوامر شراء ناقصة سعر.")
            return
        dlg = PricingDialog(self.kind, docs, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.history.refresh()

    def offer_print(self, res, serial):
        """سؤال «عايز تطبع؟»: المستند A4 + ملصق لكل توب (للجاهز)."""
        header = [("الرقم الآلي", res["sys_no"]), ("رقم الفاتورة", serial or "—"),
                  ("التاريخ", str(self.date.date().toPython())),
                  ("المورد", self.supplier.currentText())]
        rows = [[ln["product"], ln["color"] or "—", qty(ln["kilos"]), ln["count_tops"],
                 money(ln["price"])] for ln in self.lines]
        total = sum((dec(ln["kilos"]) * dec(ln["price"]) for ln in self.lines),
                    Decimal("0"))
        print_flow.after_save(
            self, "أمر شراء منتج جاهز" if self.kind == "ready" else "أمر شراء خام",
            header, ["الصنف", "اللون", "كيلو", "عدد", "سعر الكيلو"], rows,
            ["الإجمالي", "", "", "", money(total)])
        # ملصق لكل توب (Zebra 100×70 مم) — بيتفتح في المتصفح للطبع على درايفر Zebra
        self.offer_labels(res)

    def offer_labels(self, res):
        """سؤال طباعة الملصقات: ملصق لكل توب على نفس اللوط."""
        lots = [r for r in erp.lots_for_labels(res["doc_id"])
                if int(r["count_tops"] or 0) > 0]
        if not lots:
            return
        total = sum(int(r["count_tops"] or 0) for r in lots)
        answer = QMessageBox.question(
            self, "ملصقات",
            f"عايز تطبع ملصقات؟ {total} توب = {total} ملصق بمقاس 10×7 سم.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer != QMessageBox.StandardButton.Yes:
            return
        labels = []
        for r in lots:
            labels += label_page.labels_for_lot(
                {"lot_no": r["lot_no"], "product": r["product"],
                 "color": r["color"] or "", "kilos": r["kilos"],
                 "price": r.get("price")}, r["count_tops"])
        try:
            label_page.open_page(labels)
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", f"تعذر تجهيز الملصقات:\n{ex}")

    def refresh(self):
        self.history.refresh()


class PricingDialog(QDialog):
    """تسعير أمر شراء محفوظ: بنختار المستند الناقص وندخل سعر الكيلو لكل سطر."""

    def __init__(self, kind, docs, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setWindowTitle("تسعير أمر شراء")
        self.setMinimumWidth(760)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(QLabel("المستند"))
        self.doc = QComboBox()
        self.doc.setMinimumWidth(440)
        for d in docs:
            label = (f"{d['sys_no']} / {d['serial'] or '—'} — {d['party']} — "
                     f"{qty(d['kilos'])} كيلو / {d['count_tops']} توب")
            self.doc.addItem(label, d["id"])
        self.doc.currentIndexChanged.connect(self.load)
        top.addWidget(self.doc, 1)
        lay.addLayout(top)

        self.table = table(["الصنف", "اللوط", "كيلو", "عدد", "سعر الكيلو"])
        lay.addWidget(self.table, 1)
        self.editors = []

        note = QLabel("السعر بالجنيه للكيلو. المستند بيتعلّم «مسعّر» لما كل السطور "
                      "تاخد سعر، وتكلفة اللوط بتتحدث على طول.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_save = QPushButton("حفظ الأسعار")
        b_save.setObjectName("Primary")
        b_save.clicked.connect(self.save)
        btns.addWidget(b_save)
        lay.addLayout(btns)
        self.load()

    def load(self):
        doc_id = self.doc.currentData()
        self.editors = []
        if not doc_id:
            self.table.setRowCount(0)
            return
        rows = erp.purchase_lines_with_ids(doc_id)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["product"], r["lot_no"] or "—", qty(r["kilos"]), r["count_tops"]]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.table.setItem(i, j, it)
            ed = price_spin()
            if r["price"] is not None:
                ed.setValue(r["price"])
            self.table.setCellWidget(i, 4, ed)
            self.editors.append((r["id"], ed))

    def save(self):
        prices = {}
        for line_id, ed in self.editors:
            value = ed.value()
            if value and value > 0:
                prices[line_id] = value
        if not prices:
            QMessageBox.warning(self, "تنبيه", "اكتب سعر لسطر واحد على الأقل")
            return
        try:
            res = erp.set_purchase_prices(self.doc.currentData(), prices)
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        left = res.get("unpriced_lines", 0)
        msg = "الأسعار اتحفظت."
        if left:
            msg += f"\nفاضل {left} سطر من غير سعر."
        QMessageBox.information(self, "تم", msg)
        self.accept()
