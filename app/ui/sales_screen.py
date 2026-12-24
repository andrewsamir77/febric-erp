"""شاشة 11: فاتورة البيع (منتج جاهز بس، وكل سطر لوط واحد)."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTabWidget, QVBoxLayout, QWidget)


from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp
from app.services import codes as codes_svc
from app.ui import print_flow
from app.ui.doc_common import (HistoryPanel, code_field, date_edit, dec, fill_combo,
                               money, put_row, qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class SalesScreen(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("sales_invoice")
        self.lines = []
        self.lots = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "فاتورة جديدة")

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الفاتورة", "التاريخ", "العميل", "المخزن",
             "المندوب", "الدفع", "كيلو", "عدد", "الإجمالي"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("wh", "warehouse", lambda v, r: v or "—"),
             ("rep", "rep", None), ("payment", "payment", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("total", "total", lambda v, r: money(v))],
            ["اللوط", "الصنف", "اللون", "كيلو", "عدد", "السعر", "الإجمالي"],
            [("lot", "lot_no", None), ("product", "product", None),
             ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("price", "price", lambda v, r: money(v)),
             ("total", "total", lambda v, r: money(v))],
            load_docs=erp.sale_docs,
            load_lines=erp.sale_lines,
            print_title="فاتورة بيع")
        self.tabs.addTab(self.history, "الفواتير السابقة")
        self.history.refresh()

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

        head.addWidget(QLabel("العميل"))
        self.customer = SearchCombo()
        self.customer.setMinimumWidth(200)
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"], keep_empty=True)
        self.customer.currentIndexChanged.connect(self.on_customer)
        head.addWidget(self.customer)
        self.btn_new_customer = QPushButton("عميل جديد")
        self.btn_new_customer.setToolTip(
            "لو العميل مش متسجل: اكتب اسمه وتليفونه من هنا، وتكمل باقي بياناته "
            "بعدين من شاشة العملاء.")
        self.btn_new_customer.clicked.connect(self.new_customer)
        head.addWidget(self.btn_new_customer)
        head.addWidget(QLabel("كود العميل"))
        self.customer_code = code_field()
        head.addWidget(self.customer_code)

        head.addWidget(QLabel("المندوب"))
        self.rep = SearchCombo()
        self.rep.setMinimumWidth(150)
        fill_combo(self.rep, erp.reps_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.rep)

        head.addWidget(QLabel("الدفع"))
        self.payment = SearchCombo()
        self.payment.addItem("نقدي", erp.CASH)
        self.payment.addItem("آجل", erp.CREDIT)
        head.addWidget(self.payment)
        head.addStretch(1)
        lay.addLayout(head)

        head2 = QHBoxLayout()
        head2.setSpacing(8)
        head2.addWidget(QLabel("المخزن اللي هتخرج منه"))
        self.warehouse = SearchCombo()
        self.warehouse.setMinimumWidth(190)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.load_lots)
        head2.addWidget(self.warehouse)
        head2.addWidget(QLabel("رقم الفاتورة"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(140)
        head2.addWidget(self.serial)
        head2.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(240)
        head2.addWidget(self.notes)
        head2.addStretch(1)
        lay.addLayout(head2)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("رقم اللوط"))
        self.scan = QLineEdit()
        self.scan.setFixedWidth(180)
        self.scan.setPlaceholderText("اكتب رقم اللوط واضغط Enter")
        self.scan.setToolTip("اكتب رقم اللوط (أو امسح الباركود) واضغط Enter — "
                             "مفيش قايمة لوطات")
        self.scan.returnPressed.connect(self.scan_lot)
        line.addWidget(self.scan)
        self.current_lot_id = None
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

        self.lot_hint = QLabel("")
        self.lot_hint.setObjectName("Hint")
        lay.addWidget(self.lot_hint)

        self.grid = table(["#", "اللوط", "الصنف", "اللون", "كيلو", "عدد",
                           "السعر", "الإجمالي"])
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
            "البيع للمنتج الجاهز بس. كل سطر لوط واحد، ولو العميل عايز من لوطين "
            "يبقى سطرين. مسموح بالبيع لحد 10 كيلو زيادة عن المتاح والمخزن يمشي بالسالب.")
        hint.setObjectName("Note")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        if not self.can_edit:
            for w in (self.btn_add, self.btn_save, self.btn_del):
                w.setEnabled(False)
        self.load_lots()
        return page

    def prefill_from_order(self, payload):
        """فتح الفاتورة ومعاها بيانات أمر التخطيط: العميل والسطور المطلوبة."""
        order = payload["order"]
        idx = self.customer.findData(order.get("customer_id"))
        if idx >= 0:
            self.customer.setCurrentIndex(idx)
        self.serial.setText(f"طلب {order['sys_no']}")
        self.pending_plan_id = order["id"]
        QMessageBox.information(self, "طلب تخطيط", payload["hint"])

    def on_customer(self):
        cid = self.customer.currentData()
        self.customer_code.setText(str(cid) if cid else "")

    def new_customer(self):
        """تسجيل عميل جديد من داخل الفاتورة: الاسم والتليفون بس."""
        dlg = NewCustomerDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            cid = codes_svc.quick_customer(dlg.name.text(), dlg.phone.text())
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"],
                   keep_empty=True)
        idx = self.customer.findData(cid)
        if idx >= 0:
            self.customer.setCurrentIndex(idx)
        QMessageBox.information(
            self, "تم تسجيل العميل",
            f"اتسجل «{dlg.name.text().strip()}». تقدر تكمل بياناته (حد الائتمان "
            "وغيره) من شاشة العملاء في أي وقت.")

    def load_lots(self):
        """بنجهّز لوطات المخزن في الذاكرة، والاختيار بقى بكتابة الرقم مش بقايمة."""
        wid = self.warehouse.currentData()
        self.lots = erp.lots_for_sale(wid) if wid else []
        self.current_lot_id = None
        if not wid:
            self.lot_hint.setText("اختار المخزن الأول.")
        elif not self.lots:
            self.lot_hint.setText("مفيش لوطات متاحة في المخزن ده.")
        else:
            self.lot_hint.setText("اكتب رقم اللوط واضغط Enter، ويظهر لك الصنف والمتاح.")

    def scan_lot(self):
        """كتابة رقم اللوط (أو مسح الباركود) + Enter: بيختار اللوط ويوري المتاح."""
        code = self.scan.text().strip().replace(" ", "")
        self.scan.clear()
        if not code:
            return
        for l in self.lots:
            if str(l["lot_no"]).replace(" ", "").upper() == code.upper():
                self.current_lot_id = l["id"]
                self.show_lot()
                return
        self.current_lot_id = None
        self.lot_hint.setText(f"اللوط {code} مش موجود في المخزن المختار.")

    def current_lot(self):
        return next((l for l in self.lots if l["id"] == self.current_lot_id), None)

    def show_lot(self):
        lot = self.current_lot()
        if lot:
            color = f" / {lot['color']}" if lot.get("color") else ""
            self.lot_hint.setText(
                f"اللوط {lot['lot_no']} — {lot['product']}{color} — "
                f"فاضل {qty(lot['kilos_available'])} كيلو، "
                f"{lot['count_available']} توب")

    def add_line(self):
        lot = self.current_lot()
        if not lot:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط")
            return
        k = self.kilos.value()
        c = self.count.value()
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو")
            return
        if c <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب العدد")
            return
        avail = Decimal(str(lot["kilos_available"]))
        if Decimal(str(k)) > avail + erp.OVERSELL_KG:
            QMessageBox.warning(
                self, "تنبيه",
                f"المتاح في اللوط {lot['lot_no']} هو {qty(avail)} كيلو، "
                f"والمسموح زيادة {qty(erp.OVERSELL_KG)} كيلو بس")
            return
        if c > lot["count_available"]:
            QMessageBox.warning(
                self, "تنبيه",
                f"المتاح في اللوط {lot['lot_no']} هو {lot['count_available']} توب بس")
            return
        self.lines.append({
            "lot_id": lot["id"], "lot_no": lot["lot_no"],
            "warehouse_id": lot["warehouse_id"],
            "product": lot["product"], "color": lot["color"] or "",
            "kilos": Decimal(str(k)), "count_tops": c,
            "price": Decimal(str(self.price.value())),
        })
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
            put_row(self.grid, i - 1,
                    [i, ln["lot_no"], ln["product"], ln["color"] or "—",
                     qty(ln["kilos"]), ln["count_tops"], money(ln["price"]),
                     money(line_total)])
        self.total_lbl.setText(f"الإجمالي: {money(total)} ج.م")

    def save(self):
        if not self.can_edit:
            return
        if not self.warehouse.currentData():
            QMessageBox.warning(self, "تنبيه", "اختار المخزن اللي البضاعة هتخرج منه")
            return
        if not self.lines:
            QMessageBox.warning(self, "تنبيه", "ضيف سطر واحد على الأقل")
            return
        try:
            res = erp.create_sale(
                self.date.date().toPython(), self.customer.currentData(),
                self.rep.currentData(), self.payment.currentData(),
                self.serial.text().strip(), self.notes.text().strip(), self.lines,
                warehouse_id=self.warehouse.currentData())
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظت الفاتورة برقم آلي {res['sys_no']} بإجمالي {money(res['total'])} ج.م.")
        self.offer_print(res)
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.load_lots()
        self.history.refresh()

    def offer_print(self, res):
        """سؤال «عايز تطبع؟» بعد حفظ الفاتورة (A4)."""
        header = [("الرقم الآلي", res["sys_no"]),
                  ("التاريخ", str(self.date.date().toPython())),
                  ("العميل", self.customer.currentText()),
                  ("الدفع", "نقدي" if self.payment.currentData() == "cash" else "آجل")]
        rows = [[ln["product"], ln.get("lot_no", "—"), qty(ln["kilos"]),
                 ln["count_tops"], money(ln["price"]),
                 money(dec(ln["kilos"]) * dec(ln["price"]))] for ln in self.lines]
        print_flow.after_save(
            self, "فاتورة بيع", header,
            ["الصنف", "اللوط", "كيلو", "عدد", "السعر", "الإجمالي"], rows,
            ["الإجمالي", "", "", "", "", money(res["total"])])

    def refresh(self):
        self.history.refresh()
        self.load_lots()


class NewCustomerDialog(QDialog):
    """عميل جديد: اسم وتليفون بس — الباقي من شاشة العملاء بعدين."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("عميل جديد")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("اسم العميل")
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("التليفون (اختياري)")
        form.addRow("الاسم", self.name)
        form.addRow("التليفون", self.phone)
        lay.addLayout(form)
        note = QLabel("بعد الحفظ هتلاقيه في شاشة العملاء وتقدر تعدّل بياناته.")
        note.setObjectName("Note")
        note.setWordWrap(True)
        lay.addWidget(note)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                QDialogButtonBox.StandardButton.Cancel)
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("حفظ")
        btns.button(QDialogButtonBox.StandardButton.Cancel).setText("إلغاء")
        btns.accepted.connect(self._ok)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def _ok(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "تنبيه", "اكتب اسم العميل.")
            return
        self.accept()
