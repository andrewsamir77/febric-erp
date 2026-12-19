"""شاشات التصنيع (المواصفات الناقصة §4 — شاشات 23 إلى 26 + تسعير التصنيع)."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTabWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from app import erp
from app.errors import BusinessError
from app.services import manufacturing as mfg
from app.ui.doc_common import (HistoryPanel, date_edit, fill_combo, money, put_row,
                               qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class MfgOrderScreen(QWidget):
    """شاشة 23 — أمر تصنيع: خروج الخام/الخيوط من المخزن لعهدة مصنع النسيج."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("mfg_order")
        self.see_prices = bool(session.see_prices)
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "أمر جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "المصنع", "المخزن", "كيلو", "العهدة الباقية",
             "الحالة", "القيمة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("factory", "factory", None), ("warehouse", "warehouse", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("custody_kilos", "custody_kilos", lambda v, r: qty(v)),
             ("status", "status", lambda v, r: {"posted": "مفتوح", "closed": "مقفول",
                                                "cancelled": "ملغي"}.get(v, v)),
             ("value", "value", lambda v, r: money(v))],
            ["المدخل", "النوع", "كيلو", "الكونات", "العدد", "سعر الكيلو", "القيمة"],
            [("input", "input", None),
             ("input_type", "input_type",
              lambda v, r: "خام" if v == "raw" else "خيوط"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("cones", "cones", lambda v, r: v or "—"),
             ("count_tops", "count_tops", lambda v, r: v or "—"),
             ("cost_per_kg", "cost_per_kg", lambda v, r: money(v)),
             ("value", "value", lambda v, r: money(v))],
            load_docs=mfg.orders, load_lines=mfg.order_lines)
        self.tabs.addTab(self.history, "أوامر التصنيع")
        bar = QHBoxLayout()
        bar.addStretch(1)
        self.btn_close = QPushButton("إقفال الأمر المحدد (عهدة ناقصة)")
        self.btn_close.setToolTip("بيرجّع العهدة الباقية للمخزن ويعكس قيد التحويل الباقي")
        self.btn_close.clicked.connect(lambda: self.close_selected(False))
        self.btn_cancel = QPushButton("إلغاء الأمر المحدد")
        self.btn_cancel.clicked.connect(lambda: self.close_selected(True))
        bar.addWidget(self.btn_close)
        bar.addWidget(self.btn_cancel)
        self.history.layout().addLayout(bar)
        self.history.refresh()
        self.tabs.currentChanged.connect(self.on_tab)

    def close_selected(self, cancel):
        row = self.history.docs.currentRow()
        rows = getattr(self.history, "_doc_rows", [])
        if not (0 <= row < len(rows)):
            QMessageBox.warning(self, "تنبيه", "اختار الأمر من القايمة الأول.")
            return
        doc = rows[row]
        word = "إلغاء" if cancel else "إقفال"
        if QMessageBox.question(
                self, word + " أمر التصنيع",
                f"{word} أمر التصنيع {doc['sys_no']}؟ العهدة الباقية "
                f"({qty(doc['custody_kilos'])} كيلو) هترجع للمخزن وقيد التحويل هيتعكس."
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            res = mfg.close_order(doc["id"], cancel=cancel)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم", f"الأمر بقى {res['status']} ورجّع "
                               f"{money(res['returned_value'])} ج.م للمخزن.")
        self.history.refresh()

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("الخام أو الخيوط بتخرج من المخزن لعهدة مصنع النسيج. الحركة "
                      "بتتقيّد تحويل على «1330 خيوط وخام تحت التصنيع»، والقيد "
                      "النهائي بيتكتب وقت استلام القماش.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("مصنع النسيج"))
        self.factory = QComboBox()
        self.factory.setMinimumWidth(240)
        fill_combo(self.factory, mfg.weaving_factories(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.factory)
        head.addWidget(QLabel("المخزن اللي هيخرج منه"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(180)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.reload_lots)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(220)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("نوع المدخل"))
        self.kind = QComboBox()
        self.kind.addItem("خام (لوط)", "raw")
        self.kind.addItem("خيوط (نمرة)", "yarn")
        self.kind.currentIndexChanged.connect(self.on_kind)
        line.addWidget(self.kind)
        self.input_lbl = QLabel("اللوط")
        line.addWidget(self.input_lbl)
        self.input = QComboBox()
        self.input.setMinimumWidth(320)
        line.addWidget(self.input)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("كونات/عدد"))
        self.extra = count_spin()
        line.addWidget(self.extra)
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "المدخل", "النوع", "كيلو", "الكونات/العدد", "سعر الكيلو",
                           "القيمة"])
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("عدد السطور: 0")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ أمر التصنيع")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        self.on_kind()
        return page

    def on_tab(self, idx):
        if idx == 1:
            self.history.refresh()

    def on_kind(self):
        if self.kind.currentData() == "raw":
            self.input_lbl.setText("اللوط")
            self.reload_lots()
        else:
            self.input_lbl.setText("النمرة")
            from app.services import yarn as yarn_svc
            fill_combo(self.input, yarn_svc.yarns(active_only=True),
                       lambda r: r["name"], keep_empty=True)

    def reload_lots(self):
        if self.kind.currentData() != "raw":
            return
        rows = mfg.lots_in_warehouse(self.warehouse.currentData())
        fill_combo(self.input, rows,
                   lambda r: f"{r['lot_no']} — {r['product']} (متاح {qty(r['kilos'])})",
                   keep_empty=True)

    def input_name(self, data):
        return data.get("label", "")

    def add_line(self):
        input_id = self.input.currentData()
        if not input_id:
            QMessageBox.warning(self, "تنبيه", "اختار المدخل الأول.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو لازم يكون أكبر من صفر.")
            return
        label = self.input.currentText().split(" (متاح")[0]
        if self.kind.currentData() == "raw":
            ln = {"input_type": "raw", "lot_id": input_id, "kilos": kilos,
                  "count_tops": self.extra.value(), "label": label}
        else:
            ln = {"input_type": "yarn", "yarn_id": input_id, "kilos": kilos,
                  "cones": self.extra.value(), "label": label}
        self.lines.append(ln)
        self.fill_lines()
        self.kilos.setValue(Decimal("0"))
        self.extra.setValue(0)

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            del self.lines[row]
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        for i, ln in enumerate(self.lines):
            name = self.input_name(ln)
            if ln["input_type"] == "raw":
                extra = ln.get("count_tops") or 0
                ref = ln.get("lot_id")
            else:
                extra = ln.get("cones") or 0
                ref = ln.get("yarn_id")
            cost = mfg.input_cost(ln["input_type"], ref) if self.see_prices else None
            value = (Decimal(str(ln["kilos"])) * Decimal(str(cost))
                     if cost else None)
            put_row(self.grid, i, [i + 1, name,
                                   "خام" if ln["input_type"] == "raw" else "خيوط",
                                   qty(ln["kilos"]), extra,
                                   money(cost) if self.see_prices else "—",
                                   money(value) if self.see_prices else "—"])
        self.total_lbl.setText(f"عدد السطور: {len(self.lines)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = mfg.create_order(self.date.date().toPython(),
                                   self.factory.currentData(),
                                   self.warehouse.currentData(),
                                   self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ أمر التصنيع برقم آلي {res['sys_no']}.\n"
            f"قيمة المدخلات: {money(res['value'])} ج.م — القيد اتحوّل على 1330.")
        self.lines = []
        self.fill_lines()
        self.notes.clear()
        self.history.refresh()
        self.reload_lots()


class MfgReceiptScreen(QWidget):
    """شاشة 24 — استلام قماش من المصنع: لوط جديد لكل لون، والهالك على الناتج."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("mfg_receipt")
        self.see_prices = bool(session.see_prices)
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "استلام جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم المستند", "التاريخ", "المصنع", "أمر التصنيع",
             "المخزن", "كيلو المدخل", "كيلو الناتج", "القيمة", "الحالة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("factory", "factory", None),
             ("order_no", "order_no", lambda v, r: v or "—"),
             ("warehouse", "warehouse", None),
             ("input_kilos", "input_kilos", lambda v, r: qty(v)),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("value", "value", lambda v, r: money(v)),
             ("priced", "priced", lambda v, r: "مسعّر" if v else "ناقص سعر")],
            ["الصنف", "اللون", "اللوط", "كيلو", "عدد", "أجرة الكيلو", "التكلفة"],
            [("product", "product", None), ("color", "color", lambda v, r: v or "—"),
             ("lot_no", "lot_no", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("mfg_price", "mfg_price", lambda v, r: money(v)),
             ("total_cost", "total_cost", lambda v, r: money(v))],
            load_docs=mfg.receipts, load_lines=mfg.receipt_lines)
        self.tabs.addTab(self.history, "أذون الاستلام")
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("الناتج مايزيدش عن المدخل، والفرق (الهالك) بيتحمل على تكلفة "
                      "الكيلو الناتج. الإذن غير المسعّر مايدخلش المخزن.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("المصنع"))
        self.factory = QComboBox()
        self.factory.setMinimumWidth(220)
        fill_combo(self.factory, mfg.weaving_factories(), lambda r: r["name"], keep_empty=True)
        self.factory.currentIndexChanged.connect(self.reload_orders)
        head.addWidget(self.factory)
        head.addWidget(QLabel("أمر التصنيع"))
        self.order = QComboBox()
        self.order.setMinimumWidth(260)
        self.order.currentIndexChanged.connect(self.on_order)
        head.addWidget(self.order)
        head.addWidget(QLabel("المخزن"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(170)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("رقم المستند"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(120)
        head.addWidget(self.serial)
        head.addStretch(1)
        lay.addLayout(head)

        head2 = QHBoxLayout()
        head2.setSpacing(8)
        head2.addWidget(QLabel("أجرة التصنيع على"))
        self.basis = QComboBox()
        self.basis.addItem("أجرة على كيلو الداخل (الخيوط)", "input")
        self.basis.addItem("أجرة على كيلو الخارج (الناتج)", "output")
        self.basis.setToolTip("الأجرة بتتحسب على كيلو الداخل أو كيلو الناتج — الافتراضي الداخل")
        head2.addWidget(self.basis)
        head2.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(260)
        head2.addWidget(self.notes)
        head2.addStretch(1)
        lay.addLayout(head2)

        self.input_lbl = QLabel("اختار أمر التصنيع.")
        self.input_lbl.setObjectName("Hint")
        lay.addWidget(self.input_lbl)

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
        line.addWidget(QLabel("كيلو الناتج"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        if self.see_prices:
            line.addWidget(QLabel("أجرة الكيلو"))
            self.price = price_spin()
            line.addWidget(self.price)
        else:
            self.price = None
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "الصنف", "اللون", "كيلو", "عدد", "أجرة الكيلو"])
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("كيلو الناتج: 0")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ الاستلام")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        return page

    def reload_orders(self):
        rows = mfg.open_orders(self.factory.currentData())
        fill_combo(self.order, rows,
                   lambda r: f"أمر {r['sys_no']} — عهدة {qty(r['custody'])} كيلو",
                   keep_empty=True)
        self.input_lbl.setText("اختار أمر التصنيع علشان تشوف العهدة.")

    def on_order(self):
        oid = self.order.currentData()
        if not oid:
            self.input_lbl.setText("اختار أمر التصنيع علشان تشوف العهدة.")
            return
        rows = mfg.order_custody(oid)
        parts = [f"{r['input']} {qty(r['kilos'])} كيلو" for r in rows]
        total = sum((Decimal(str(r["kilos"])) for r in rows), Decimal("0"))
        self.input_lbl.setText("العهدة: " + " + ".join(parts) +
                               f" = {qty(total)} كيلو مدخل.")

    def add_line(self):
        if not self.product.currentData():
            QMessageBox.warning(self, "تنبيه", "اختار الصنف.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو الناتج لازم يكون أكبر من صفر.")
            return
        price = None
        if self.price is not None and self.price.value() > 0:
            price = self.price.value()
        self.lines.append({"product_id": self.product.currentData(),
                           "color_id": self.color.currentData(),
                           "kilos": kilos, "count_tops": self.count.value(),
                           "mfg_price": price,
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
        total = Decimal("0")
        for i, ln in enumerate(self.lines):
            total += ln["kilos"]
            put_row(self.grid, i, [i + 1, ln["product_name"], ln["color_name"],
                                   qty(ln["kilos"]), ln["count_tops"],
                                   money(ln.get("mfg_price"))
                                   if self.see_prices else "—"])
        self.total_lbl.setText(f"كيلو الناتج: {qty(total)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = mfg.create_receipt(
                self.date.date().toPython(), self.factory.currentData(),
                self.order.currentData(), self.warehouse.currentData(),
                self.serial.text().strip(), self.notes.text().strip(), self.lines,
                fee_basis=self.basis.currentData())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        msg = f"اتحفظ إذن الاستلام برقم آلي {res['sys_no']}."
        if not res["priced"]:
            msg += "\nالإذن بدون أجرة: القماش مش في المخزن، والمحاسبة هتسعّره من " \
                   "شاشة تسعير التصنيع."
        QMessageBox.information(self, "تم الحفظ", msg)
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.history.refresh()
        self.reload_orders()


class MfgPricingScreen(QWidget):
    """شاشة 25 — تسعير التصنيع: أذون الاستلام اللي لسه بدون أجرة."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_price = session.can("mfg_pricing", "add") and bool(session.see_prices)
        self.rows = []
        self.editors = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        cap = QLabel("تسعير التصنيع — أذون استلام بدون أجرة")
        cap.setObjectName("SectionTitle")
        lay.addWidget(cap)
        note = QLabel("أمين المخزن بيسجل الكيلو الناتج، والمحاسبة بتكتب أجرة الكيلو "
                      "هنا. القماش مايدخلش المخزن ولا القيد يتكتب إلا بعد التسعير.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        b = QPushButton("تحديث")
        b.clicked.connect(self.refresh)
        top.addWidget(b)
        top.addStretch(1)
        self.count_lbl = QLabel("")
        top.addWidget(self.count_lbl)
        lay.addLayout(top)

        self.docs = table(["الرقم الآلي", "رقم المستند", "التاريخ", "المصنع",
                           "سطور ناقصة", "كل السطور", "كيلو الناتج"])
        self.docs.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.docs.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.docs.itemSelectionChanged.connect(self.load_lines)
        lay.addWidget(self.docs, 1)

        self.lines_lbl = QLabel("اختار إذن من القايمة.")
        self.lines_lbl.setStyleSheet("font-weight:700;")
        lay.addWidget(self.lines_lbl)
        self.lines = table(["الصنف", "اللون", "اللوط", "كيلو", "أجرة الكيلو"])
        lay.addWidget(self.lines, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_save = QPushButton("ترحيل الأسعار")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        self.btn_save.setEnabled(self.can_price)
        btns.addWidget(self.btn_save)
        lay.addLayout(btns)
        if not self.can_price:
            note.setText(note.text() + "  (عندك صلاحية عرض بس على القايمة دي.)")
        self.refresh()

    def refresh(self):
        try:
            self.rows = mfg.unpriced_receipts()
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            self.rows = []
        self.docs.blockSignals(True)
        self.docs.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            put_row(self.docs, i, [r["sys_no"], r["serial"] or "—", r["doc_date"],
                                   r["factory"], r["unpriced_lines"], r["lines"],
                                   qty(r["kilos"])], doc_id=r["id"])
        self.docs.blockSignals(False)
        self.count_lbl.setText(f"أذون ناقصة: {len(self.rows)}")
        self.lines.setRowCount(0)
        self.editors = []
        self.lines_lbl.setText("اختار إذن من القايمة.")

    def load_lines(self):
        row = self.docs.currentRow()
        self.editors = []
        if not (0 <= row < len(self.rows)):
            self.lines.setRowCount(0)
            return
        doc = self.rows[row]
        rows = mfg.receipt_lines(doc["id"])
        self.lines.setRowCount(len(rows))
        self.lines_lbl.setText(f"سطور الإذن {doc['sys_no']} — {doc['factory']}")
        for i, ln in enumerate(rows):
            put_row(self.lines, i, [ln["product"], ln["color"] or "—", ln["lot_no"],
                                    qty(ln["kilos"]), ""])
            ed = price_spin()
            if ln["mfg_price"] is not None:
                ed.setValue(Decimal(str(ln["mfg_price"])))
            self.lines.setCellWidget(i, 4, ed)
            self.editors.append((ln["id"], ed))

    def save(self):
        row = self.docs.currentRow()
        if not (0 <= row < len(self.rows)):
            QMessageBox.warning(self, "تنبيه", "اختار الإذن الأول.")
            return
        prices = {}
        for line_id, ed in self.editors:
            if ed.value() and ed.value() > 0:
                prices[line_id] = ed.value()
        if not prices:
            QMessageBox.warning(self, "تنبيه", "اكتب أجرة لسطر واحد على الأقل.")
            return
        try:
            res = mfg.set_prices(self.rows[row]["id"], prices)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        if res["unpriced"]:
            QMessageBox.information(
                self, "تم", f"اتحفظت الأجرة. فاضل {res['unpriced']} سطر بدون أجرة، "
                            "والقماش لسه ما دخلش المخزن.")
        else:
            QMessageBox.information(
                self, "تم", "اتسعّر الإذن ودخل القماش المخزن، والقيد اتكتب بمبلغ "
                            f"{money(res['total'])} ج.م.")
        self.refresh()


class MfgReturnScreen(QWidget):
    """شاشة 26 — مرتجع لمصنع النسيج: القماش بيرجع للمصنع والسبب إجباري."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("mfg_return")
        self.see_prices = bool(session.see_prices)
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "مرتجع جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "المصنع", "المخزن", "السبب", "كيلو", "القيمة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("factory", "factory", None), ("warehouse", "warehouse", None),
             ("reason", "reason", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("value", "value", lambda v, r: money(v))],
            ["اللوط", "الصنف", "كيلو", "عدد", "القيمة"],
            [("lot_no", "lot_no", None), ("product", "product", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("value", "value", lambda v, r: money(v))],
            load_docs=mfg.returns, load_lines=mfg.return_lines)
        self.tabs.addTab(self.history, "المرتجعات")
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("القماش بيرجع للمصنع بتكلفته زي ما هي، والسبب إجباري "
                      "(عيوب نسيج، مقاس غلط…). القيد: مدين 2130 / دائن 1300.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("المصنع"))
        self.factory = QComboBox()
        self.factory.setMinimumWidth(220)
        fill_combo(self.factory, mfg.weaving_factories(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.factory)
        head.addWidget(QLabel("المخزن اللي هيرجع منه"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(180)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.reload_lots)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("السبب"))
        self.reason = QLineEdit()
        self.reason.setMinimumWidth(200)
        head.addWidget(self.reason)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(180)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("اللوط"))
        self.lot = QComboBox()
        self.lot.setMinimumWidth(360)
        line.addWidget(self.lot)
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

        self.grid = table(["#", "اللوط", "الصنف", "كيلو", "عدد"])
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("كيلو: 0")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ المرتجع")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        return page

    def reload_lots(self):
        rows = mfg.lots_in_warehouse(self.warehouse.currentData())
        fill_combo(self.lot, rows,
                   lambda r: f"{r['lot_no']} — {r['product']} (متاح {qty(r['kilos'])})",
                   keep_empty=True)

    def add_line(self):
        lot_id = self.lot.currentData()
        if not lot_id:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو لازم يكون أكبر من صفر.")
            return
        text = self.lot.currentText().split(" (متاح")[0]
        lot_no, _, product = text.partition(" — ")
        self.lines.append({"lot_id": lot_id, "kilos": kilos,
                           "count_tops": self.count.value(),
                           "lot_no": lot_no, "product": product})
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
        total = Decimal("0")
        for i, ln in enumerate(self.lines):
            total += ln["kilos"]
            put_row(self.grid, i, [i + 1, ln["lot_no"], ln["product"], qty(ln["kilos"]),
                                   ln["count_tops"]])
        self.total_lbl.setText(f"كيلو: {qty(total)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = mfg.create_return(
                self.date.date().toPython(), self.factory.currentData(),
                self.warehouse.currentData(), self.reason.text().strip(),
                self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم الحفظ",
                               f"اتحفظ المرتجع برقم آلي {res['sys_no']} بقيمة "
                               f"{money(res['total'])} ج.م.")
        self.lines = []
        self.fill_lines()
        self.reason.clear()
        self.notes.clear()
        self.history.refresh()
        self.reload_lots()
