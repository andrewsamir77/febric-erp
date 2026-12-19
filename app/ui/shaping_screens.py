"""شاشات التشكيل (المواصفات الناقصة §6 — شاشتين 28 و29 + تسعير التشكيل)."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from app import erp
from app.errors import BusinessError
from app.services import shaping as shp
from app.ui.doc_common import (HistoryPanel, date_edit, fill_combo, money, put_row,
                               qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class ShapingSendScreen(QWidget):
    """شاشة 28 — إرسال للتشكيل: خروج من مخزن الجاهز لعهدة المشكّل، بدون قيد."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("shaping_send")
        self.see_prices = bool(session.see_prices)
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "إرسال جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "جهة التشكيل", "المخزن", "كيلو",
             "العهدة الباقية", "الحالة", "القيمة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("factory", "factory", None), ("warehouse", "warehouse", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("custody_kilos", "custody_kilos", lambda v, r: qty(v)),
             ("status", "status", lambda v, r: {"posted": "مفتوح", "closed": "مقفول",
                                                "cancelled": "ملغي"}.get(v, v)),
             ("value", "value", lambda v, r: money(v))],
            ["اللوط", "الصنف", "كيلو", "عدد", "سعر الكيلو", "القيمة"],
            [("lot_no", "lot_no", None), ("product", "product", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("cost_per_kg", "cost_per_kg", lambda v, r: money(v)),
             ("value", "value", lambda v, r: money(v))],
            load_docs=shp.sends, load_lines=shp.send_lines)
        self.tabs.addTab(self.history, "أذون الإرسال")
        bar = QHBoxLayout()
        bar.addStretch(1)
        self.btn_close = QPushButton("إقفال الإذن المحدد (عهدة ناقصة)")
        self.btn_close.clicked.connect(lambda: self.close_selected(False))
        self.btn_cancel = QPushButton("إلغاء الإذن المحدد")
        self.btn_cancel.clicked.connect(lambda: self.close_selected(True))
        bar.addWidget(self.btn_close)
        bar.addWidget(self.btn_cancel)
        self.history.layout().addLayout(bar)
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("القماش الجاهز بيخرج من المخزن لعهدة جهة التشكيل. الحركة دي "
                      "مخزنية بس — مفيش قيد، لأن القماش لسه ملكنا. القيد بيتكتب وقت "
                      "الاستلام بأجرة التشكيل.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("جهة التشكيل"))
        self.factory = QComboBox()
        self.factory.setMinimumWidth(230)
        fill_combo(self.factory, shp.shaping_factories(), lambda r: r["name"],
                   keep_empty=True)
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
        line.addWidget(QLabel("اللوط"))
        self.lot = QComboBox()
        self.lot.setMinimumWidth(380)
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
        save = QPushButton("حفظ الإرسال")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        return page

    def reload_lots(self):
        from app.services import manufacturing as mfg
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
            put_row(self.grid, i, [i + 1, ln["lot_no"], ln["product"],
                                   qty(ln["kilos"]), ln["count_tops"]])
        self.total_lbl.setText(f"كيلو: {qty(total)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = shp.create_send(self.date.date().toPython(),
                                  self.factory.currentData(),
                                  self.warehouse.currentData(),
                                  self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم الحفظ",
                               f"اتحفظ إذن الإرسال برقم آلي {res['sys_no']}.")
        self.lines = []
        self.fill_lines()
        self.notes.clear()
        self.history.refresh()
        self.reload_lots()

    def close_selected(self, cancel):
        row = self.history.docs.currentRow()
        rows = getattr(self.history, "_doc_rows", [])
        if not (0 <= row < len(rows)):
            QMessageBox.warning(self, "تنبيه", "اختار الإذن من القايمة الأول.")
            return
        doc = rows[row]
        word = "إلغاء" if cancel else "إقفال"
        if QMessageBox.question(
                self, word + " إذن التشكيل",
                f"{word} الإذن {doc['sys_no']}؟ العهدة الباقية "
                f"({qty(doc['custody_kilos'])} كيلو) هترجع للمخزن."
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            res = shp.close_send(doc["id"], cancel=cancel)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم", f"الإذن بقى {res['status']} ورجّع "
                               f"{qty(res['returned_kilos'])} كيلو للمخزن.")
        self.history.refresh()


class ShapingReceiptScreen(QWidget):
    """شاشة 29 — استلام من التشكيل: الهالك على الراجع، والقيد عند التسعير."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("shaping_receipt")
        self.see_prices = bool(session.see_prices)
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "استلام جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم المستند", "التاريخ", "جهة التشكيل", "إذن الإرسال",
             "المخزن", "كيلو المرسل", "كيلو الراجع", "القيمة", "الحالة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("factory", "factory", None),
             ("send_no", "send_no", lambda v, r: v or "—"),
             ("warehouse", "warehouse", None),
             ("sent_kilos", "sent_kilos", lambda v, r: qty(v)),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("value", "value", lambda v, r: money(v)),
             ("priced", "priced", lambda v, r: "مسعّر" if v else "ناقص سعر")],
            ["اللوط", "الصنف", "اللون", "كيلو", "عدد", "أجرة الكيلو", "التكلفة"],
            [("lot_no", "lot_no", None), ("product", "product", None),
             ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("shape_price", "shape_price", lambda v, r: money(v)),
             ("total_cost", "total_cost", lambda v, r: money(v))],
            load_docs=shp.receipts, load_lines=shp.receipt_lines)
        self.tabs.addTab(self.history, "أذون الاستلام")
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("الراجع مايزيدش عن المرسل، والفرق (الهالك) بيتحمل على تكلفة "
                      "الراجع. الإذن غير المسعّر مايدخلش المخزن.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("جهة التشكيل"))
        self.factory = QComboBox()
        self.factory.setMinimumWidth(210)
        fill_combo(self.factory, shp.shaping_factories(), lambda r: r["name"],
                   keep_empty=True)
        self.factory.currentIndexChanged.connect(self.reload_sends)
        head.addWidget(self.factory)
        head.addWidget(QLabel("إذن الإرسال"))
        self.send = QComboBox()
        self.send.setMinimumWidth(240)
        self.send.currentIndexChanged.connect(self.on_send)
        head.addWidget(self.send)
        head.addWidget(QLabel("المخزن"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(160)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("رقم المستند"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(110)
        head.addWidget(self.serial)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(170)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        self.custody_lbl = QLabel("اختار إذن الإرسال علشان تشوف العهدة.")
        self.custody_lbl.setObjectName("Hint")
        lay.addWidget(self.custody_lbl)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("اللوط"))
        self.lot = QComboBox()
        self.lot.setMinimumWidth(300)
        line.addWidget(self.lot)
        line.addWidget(QLabel("كيلو الراجع"))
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

        self.grid = table(["#", "اللوط", "كيلو", "عدد", "أجرة الكيلو"])
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("كيلو الراجع: 0")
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

    def reload_sends(self):
        rows = shp.open_sends(self.factory.currentData())
        fill_combo(self.send, rows,
                   lambda r: f"إذن {r['sys_no']} — عهدة {qty(r['custody'])} كيلو",
                   keep_empty=True)

    def on_send(self):
        sid = self.send.currentData()
        if not sid:
            self.custody_lbl.setText("اختار إذن الإرسال علشان تشوف العهدة.")
            return
        rows = shp.send_custody(sid)
        total = sum((Decimal(str(r["kilos"])) for r in rows), Decimal("0"))
        parts = [f"{r['lot_no']} {qty(r['kilos'])} كيلو" for r in rows]
        self.custody_lbl.setText("العهدة: " + " + ".join(parts) +
                                 f" = {qty(total)} كيلو مرسل.")
        fill_combo(self.lot, rows, lambda r: f"{r['lot_no']} ({qty(r['kilos'])})",
                   keep_empty=False)

    def add_line(self):
        lot_id = self.lot.currentData()
        if not lot_id:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو الراجع لازم يكون أكبر من صفر.")
            return
        price = None
        if self.price is not None and self.price.value() > 0:
            price = self.price.value()
        self.lines.append({"lot_id": lot_id, "kilos": kilos,
                           "count_tops": self.count.value(), "shape_price": price,
                           "lot_label": self.lot.currentText()})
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
            put_row(self.grid, i, [i + 1, ln["lot_label"], qty(ln["kilos"]),
                                   ln["count_tops"],
                                   money(ln.get("shape_price"))
                                   if self.see_prices else "—"])
        self.total_lbl.setText(f"كيلو الراجع: {qty(total)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = shp.create_receipt(
                self.date.date().toPython(), self.factory.currentData(),
                self.send.currentData(), self.warehouse.currentData(),
                self.serial.text().strip(), self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        msg = f"اتحفظ إذن الاستلام برقم آلي {res['sys_no']}."
        if not res["priced"]:
            msg += "\nالإذن بدون أجرة: القماش مش في المخزن، والمحاسبة هتسعّره من " \
                   "شاشة تسعير التشكيل."
        QMessageBox.information(self, "تم الحفظ", msg)
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.history.refresh()
        self.reload_sends()


class ShapingPricingScreen(QWidget):
    """تسعير التشكيل: أذون الاستلام اللي لسه بدون أجرة."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_price = session.can("shaping_pricing", "add") and bool(session.see_prices)
        self.rows = []
        self.editors = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        cap = QLabel("تسعير التشكيل — أذون استلام بدون أجرة")
        cap.setObjectName("SectionTitle")
        lay.addWidget(cap)
        note = QLabel("القماش الراجع مايدخلش المخزن ولا يتكتب قيد إلا بعد ما المحاسبة "
                      "تحدد أجرة الكيلو.")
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

        self.docs = table(["الرقم الآلي", "رقم المستند", "التاريخ", "جهة التشكيل",
                           "سطور ناقصة", "كل السطور", "كيلو الراجع"])
        self.docs.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.docs.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.docs.itemSelectionChanged.connect(self.load_lines)
        lay.addWidget(self.docs, 1)

        self.lines_lbl = QLabel("اختار إذن من القايمة.")
        self.lines_lbl.setStyleSheet("font-weight:700;")
        lay.addWidget(self.lines_lbl)
        self.lines = table(["اللوط", "الصنف", "كيلو", "أجرة الكيلو"])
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
            self.rows = shp.unpriced_receipts()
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
        rows = shp.receipt_lines(doc["id"])
        self.lines.setRowCount(len(rows))
        self.lines_lbl.setText(f"سطور الإذن {doc['sys_no']} — {doc['factory']}")
        for i, ln in enumerate(rows):
            put_row(self.lines, i, [ln["lot_no"], ln["product"], qty(ln["kilos"]), ""])
            ed = price_spin()
            if ln["shape_price"] is not None:
                ed.setValue(Decimal(str(ln["shape_price"])))
            self.lines.setCellWidget(i, 3, ed)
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
            res = shp.set_prices(self.rows[row]["id"], prices)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        if res["unpriced"]:
            QMessageBox.information(
                self, "تم", f"اتحفظت الأجرة. فاضل {res['unpriced']} سطر، "
                            "والقماش لسه ما دخلش المخزن.")
        else:
            QMessageBox.information(
                self, "تم", "اتسعّر الإذن ودخل القماش المخزن، والقيد اتكتب بمبلغ "
                            f"{money(res['total'])} ج.م.")
        self.refresh()
