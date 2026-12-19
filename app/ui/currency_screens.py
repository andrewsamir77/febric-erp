"""شاشات العملات: أسعار الصرف، البيع بالعملات (32)، ومرتجعه (33)."""

from decimal import Decimal

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)

from app import erp
from app.errors import BusinessError
from app.money import parse_price
from app.services import currency as cur_svc
from app.ui.doc_common import (HistoryPanel, date_edit, fill_combo, money, put_row,
                               qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class CurrencyRatesScreen(QWidget):
    """العملات وأسعار الصرف: كود العملة وسعرها في كل تاريخ."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("currencies")

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_rates(), "أسعار الصرف")
        self.tabs.addTab(self.build_currencies(), "العملات")
        self.refresh_rates()
        self.refresh_currencies()

    # ---------------- الأسعار ----------------
    def build_rates(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("سعر الصرف اللي بيتكتب هنا هو اللي الفاتورة بتاخده بتاريخها "
                      "(آخر سعر في نفس اليوم أو قبله)، وممكن المحاسب يعدّله في الفاتورة.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("التاريخ"))
        self.r_date = date_edit()
        row.addWidget(self.r_date)
        row.addWidget(QLabel("العملة"))
        self.r_currency = QComboBox()
        self.r_currency.setMinimumWidth(200)
        row.addWidget(self.r_currency)
        row.addWidget(QLabel("سعر الصرف"))
        self.r_rate = QLineEdit()
        self.r_rate.setFixedWidth(120)
        self.r_rate.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.r_rate.setPlaceholderText("48.50")
        row.addWidget(self.r_rate)
        btn = QPushButton("حفظ السعر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.save_rate)
        btn.setEnabled(self.can_edit)
        row.addWidget(btn)
        row.addStretch(1)
        lay.addLayout(row)

        self.rates_grid = table(["التاريخ", "الكود", "العملة", "سعر الصرف"])
        lay.addWidget(self.rates_grid, 1)
        return page

    def refresh_rates(self):
        fill_combo(self.r_currency, cur_svc.currencies(), lambda r: f"{r['code']} — {r['name']}",
                   keep_empty=False)
        rows = cur_svc.rates()
        self.rates_grid.setRowCount(len(rows))
        for i, r in enumerate(rows):
            put_row(self.rates_grid, i, [r["rate_date"], r["code"], r["currency"],
                                         f"{Decimal(str(r['rate'])):,.4f}"])

    def save_rate(self):
        if not self.can_edit:
            return
        try:
            rate = parse_price(self.r_rate.text())
        except Exception:
            QMessageBox.warning(self, "تنبيه", "اكتب سعر صرف صحيح.")
            return
        try:
            cur_svc.set_rate(self.r_date.date().toPython(),
                             self.r_currency.currentData(), rate)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم", "اتحفظ سعر الصرف.")
        self.r_rate.clear()
        self.refresh_rates()

    # ---------------- العملات ----------------
    def build_currencies(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("الكود"))
        self.c_code = QLineEdit()
        self.c_code.setFixedWidth(90)
        row.addWidget(self.c_code)
        row.addWidget(QLabel("الاسم"))
        self.c_name = QLineEdit()
        self.c_name.setMinimumWidth(180)
        row.addWidget(self.c_name)
        row.addWidget(QLabel("الرمز"))
        self.c_symbol = QLineEdit()
        self.c_symbol.setFixedWidth(70)
        row.addWidget(self.c_symbol)
        btn = QPushButton("إضافة / تعديل عملة")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.save_currency)
        btn.setEnabled(self.can_edit)
        row.addWidget(btn)
        row.addStretch(1)
        lay.addLayout(row)

        self.cur_grid = table(["الكود", "الاسم", "الرمز", "مفعّلة"])
        lay.addWidget(self.cur_grid, 1)
        return page

    def refresh_currencies(self):
        rows = cur_svc.currencies(active_only=False)
        self.cur_grid.setRowCount(len(rows))
        for i, r in enumerate(rows):
            put_row(self.cur_grid, i, [r["code"], r["name"], r["symbol"] or "—",
                                       "نعم" if r["active"] else "لا"])
        fill_combo(self.r_currency, cur_svc.currencies(),
                   lambda r: f"{r['code']} — {r['name']}", keep_empty=False)

    def save_currency(self):
        if not self.can_edit:
            return
        try:
            cur_svc.save_currency(self.c_code.text(), self.c_name.text(),
                                  self.c_symbol.text())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم", "اتحفظت العملة.")
        self.c_code.clear()
        self.c_name.clear()
        self.c_symbol.clear()
        self.refresh_currencies()


class CurrencySaleScreen(QWidget):
    """شاشة 32 — فاتورة بيع بعملة أجنبية، والقيد بالجنيه بسعر الفاتورة."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("currency_sale")
        self.lines = []
        self.lots = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "فاتورة عملة جديدة")
        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الفاتورة", "التاريخ", "العميل", "العملة",
             "سعر الصرف", "إجمالي العملة", "إجمالي الجنيه", "كيلو"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("customer", "customer", None),
             ("currency", "currency", None),
             ("fx_rate", "fx_rate", lambda v, r: f"{Decimal(str(v)):,.4f}"),
             ("total_currency", "total_currency", lambda v, r: money(v)),
             ("total_egp", "total_egp", lambda v, r: money(v)),
             ("kilos", "kilos", lambda v, r: qty(v))],
            ["اللوط", "الصنف", "كيلو", "عدد", "السعر بالعملة", "السعر بالجنيه",
             "الإجمالي بالجنيه"],
            [("lot_no", "lot_no", None), ("product", "product", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("price_currency", "price_currency", lambda v, r: money(v)),
             ("price", "price", lambda v, r: money(v)),
             ("total", "total", lambda v, r: money(v))],
            load_docs=cur_svc.invoices, load_lines=cur_svc.invoice_lines)
        self.tabs.addTab(self.history, "فواتير العملات")
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("نفس فاتورة البيع بالظبط، بس سعر الكيلو بالعملة والإجمالي بالجنيه "
                      "= (كيلو × السعر بالعملة) × سعر الصرف. القيد بالجنيه بس.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        self.date.dateChanged.connect(lambda _d: self.fill_rate())
        head.addWidget(self.date)
        head.addWidget(QLabel("العميل"))
        self.customer = QComboBox()
        self.customer.setMinimumWidth(190)
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.customer)
        head.addWidget(QLabel("المندوب"))
        self.rep = QComboBox()
        self.rep.setMinimumWidth(140)
        fill_combo(self.rep, erp.reps_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.rep)
        head.addWidget(QLabel("الدفع"))
        self.payment = QComboBox()
        self.payment.addItem("نقدي", erp.CASH)
        self.payment.addItem("آجل", erp.CREDIT)
        head.addWidget(self.payment)
        head.addStretch(1)
        lay.addLayout(head)

        head2 = QHBoxLayout()
        head2.setSpacing(8)
        head2.addWidget(QLabel("العملة"))
        self.currency = QComboBox()
        self.currency.setMinimumWidth(180)
        fill_combo(self.currency, cur_svc.currencies(),
                   lambda r: f"{r['code']} — {r['name']}", keep_empty=True)
        self.currency.currentIndexChanged.connect(lambda _i: self.fill_rate())
        head2.addWidget(self.currency)
        head2.addWidget(QLabel("سعر الصرف"))
        self.rate = QLineEdit()
        self.rate.setFixedWidth(110)
        self.rate.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head2.addWidget(self.rate)
        head2.addWidget(QLabel("المخزن"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(170)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.load_lots)
        head2.addWidget(self.warehouse)
        head2.addWidget(QLabel("رقم الفاتورة"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(120)
        head2.addWidget(self.serial)
        head2.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(200)
        head2.addWidget(self.notes)
        head2.addStretch(1)
        lay.addLayout(head2)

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
        line.addWidget(QLabel("سعر الكيلو بالعملة"))
        self.price = price_spin()
        line.addWidget(self.price)
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "اللوط", "الصنف", "كيلو", "عدد", "السعر بالعملة",
                           "القيمة بالعملة", "القيمة بالجنيه"])
        lay.addWidget(self.grid, 1)

        foot = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        foot.addWidget(rm)
        foot.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0.00")
        self.total_lbl.setObjectName("SectionTitle")
        foot.addWidget(self.total_lbl)
        save = QPushButton("حفظ الفاتورة")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        foot.addWidget(save)
        lay.addLayout(foot)
        self.load_lots()
        return page

    def _rate(self):
        try:
            return parse_price(self.rate.text())
        except Exception:
            return None

    def fill_rate(self):
        cid = self.currency.currentData()
        if not cid:
            return
        rate = cur_svc.rate_on(cid, self.date.date().toPython())
        self.rate.setText(f"{rate:.4f}" if rate else "")

    def load_lots(self):
        wid = self.warehouse.currentData()
        self.lots = erp.lots_for_sale(wid) if wid else []
        fill_combo(self.lot, self.lots,
                   lambda l: (f"{l['lot_no']} — {l['product']}"
                              f"{' / ' + l['color'] if l['color'] else ''}"
                              f" — متاح {qty(l['kilos_available'])} كيلو"), keep_empty=True)

    def current_lot(self):
        lid = self.lot.currentData()
        return next((l for l in self.lots if l["id"] == lid), None)

    def add_line(self):
        lot = self.current_lot()
        if lot is None:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط.")
            return
        k = self.kilos.value()
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو لازم يكون أكبر من صفر.")
            return
        price = self.price.value()
        if price <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب سعر الكيلو بالعملة.")
            return
        self.lines.append({"lot_id": lot["id"], "lot_no": lot["lot_no"],
                           "product": lot["product"], "kilos": k,
                           "count_tops": self.count.value(), "price": price})
        self.fill_lines()
        self.kilos.setValue(Decimal("0"))
        self.count.setValue(0)
        self.price.setValue(Decimal("0"))

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            del self.lines[row]
            self.fill_lines()

    def fill_lines(self):
        rate = self._rate() or Decimal("0")
        self.grid.setRowCount(len(self.lines))
        tot_cur = Decimal("0")
        tot_egp = Decimal("0")
        for i, ln in enumerate(self.lines):
            k = Decimal(str(ln["kilos"]))
            v_cur = (k * Decimal(str(ln["price"]))).quantize(Decimal("0.01"))
            v_egp = (k * Decimal(str(ln["price"])) * rate).quantize(Decimal("0.01"))
            tot_cur += v_cur
            tot_egp += v_egp
            put_row(self.grid, i, [i + 1, ln["lot_no"], ln["product"], qty(ln["kilos"]),
                                   ln["count_tops"], money(ln["price"]), money(v_cur),
                                   money(v_egp)])
        self.total_lbl.setText(f"إجمالي العملة: {money(tot_cur)} — "
                               f"بالجنيه: {money(tot_egp)}")

    def save(self):
        if not self.can_edit:
            return
        rate = self._rate()
        if rate is None or rate <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب سعر صرف صحيح.")
            return
        try:
            res = cur_svc.create_invoice(
                self.date.date().toPython(), self.customer.currentData(),
                self.rep.currentData(), self.warehouse.currentData(),
                self.payment.currentData(), self.serial.text().strip(),
                self.notes.text().strip(), self.currency.currentData(), rate, self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظت الفاتورة برقم آلي {res['sys_no']} — "
            f"{money(res['total_currency'])} × {res['rate']} = "
            f"{money(res['total_egp'])} ج.م.")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.history.refresh()
        self.load_lots()


class CurrencyReturnScreen(QWidget):
    """شاشة 33 — مرتجع بيع بالعملة بسعر صرف الفاتورة الأصلية."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("currency_return")
        self.lines = []
        self.inv_lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "مرتجع عملة جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "العميل", "الفاتورة", "العملة", "سعر الصرف",
             "كيلو", "إجمالي الجنيه"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("customer", "customer", None), ("invoice_no", "invoice_no", None),
             ("currency", "currency", None),
             ("fx_rate", "fx_rate", lambda v, r: f"{Decimal(str(v)):,.4f}"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("total_egp", "total_egp", lambda v, r: money(v))],
            ["اللوط", "الصنف", "كيلو", "عدد", "السعر بالعملة", "السعر بالجنيه",
             "الإجمالي بالجنيه"],
            [("lot_no", "lot_no", None), ("product", "product", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("price_currency", "price_currency", lambda v, r: money(v)),
             ("price", "price", lambda v, r: money(v)),
             ("total", "total", lambda v, r: money(v))],
            load_docs=cur_svc.returns_list, load_lines=cur_svc.return_lines)
        self.tabs.addTab(self.history, "مرتجعات العملات")
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("المرتجع بيرجع بسعر صرف الفاتورة الأصلية، والكمية المرتجعة "
                      "ما تزيدش عن اللي اتباع في الفاتورة دي.")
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
        self.customer.setMinimumWidth(190)
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"], keep_empty=True)
        self.customer.currentIndexChanged.connect(self.load_invoices)
        head.addWidget(self.customer)
        head.addWidget(QLabel("الفاتورة"))
        self.invoice = QComboBox()
        self.invoice.setMinimumWidth(300)
        self.invoice.currentIndexChanged.connect(self.load_invoice)
        head.addWidget(self.invoice)
        head.addWidget(QLabel("المخزن"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(170)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("رقم المرتجع"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(110)
        head.addWidget(self.serial)
        head.addStretch(1)
        lay.addLayout(head)

        self.info = QLabel("اختار الفاتورة علشان يظهر سعر الصرف واللوطات.")
        self.info.setObjectName("Hint")
        lay.addWidget(self.info)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("اللوط"))
        self.lot = QComboBox()
        self.lot.setMinimumWidth(360)
        self.lot.currentIndexChanged.connect(self.fill_price)
        line.addWidget(self.lot)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        line.addWidget(QLabel("سعر الكيلو بالعملة"))
        self.price = price_spin()
        line.addWidget(self.price)
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "اللوط", "الصنف", "كيلو", "عدد", "السعر بالعملة",
                           "القيمة بالجنيه"])
        lay.addWidget(self.grid, 1)

        foot = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        foot.addWidget(rm)
        foot.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0.00")
        self.total_lbl.setObjectName("SectionTitle")
        foot.addWidget(self.total_lbl)
        save = QPushButton("حفظ المرتجع")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        foot.addWidget(save)
        lay.addLayout(foot)
        self.load_invoices()
        return page

    def load_invoices(self):
        rows = cur_svc.open_invoices(self.customer.currentData())
        self._inv_rows = rows
        fill_combo(self.invoice, rows,
                   lambda r: (f"{r['sys_no']} — {r['doc_date']} — {r['customer']} — "
                              f"{money(r['total_currency'])} {r['currency']}"), keep_empty=True)
        self.load_invoice()

    def load_invoice(self):
        idx = self.invoice.currentIndex()
        rows = getattr(self, "_inv_rows", [])
        row = rows[idx - 1] if 0 <= idx - 1 < len(rows) else None
        self._inv = row
        if row is None:
            self.inv_lines = []
            fill_combo(self.lot, [], lambda r: "", keep_empty=True)
            self.info.setText("اختار الفاتورة علشان يظهر سعر الصرف واللوطات.")
            return
        self.info.setText(f"عملة الفاتورة {row['currency']} بسعر صرف "
                          f"{Decimal(str(row['fx_rate'])):,.4f}")
        self.inv_lines = cur_svc.invoice_lines(row["id"])
        fill_combo(self.lot, self.inv_lines,
                   lambda l: f"{l['lot_no']} — {l['product']} — "
                             f"{money(l['price_currency'])} {row['currency']}/كيلو",
                   keep_empty=True)
        if len(self.inv_lines) == 1:
            self.lot.setCurrentIndex(1)
        self.fill_price()

    def fill_price(self):
        idx = self.lot.currentIndex()
        if self.inv_lines and 1 <= idx <= len(self.inv_lines):
            self.price.setValue(Decimal(str(self.inv_lines[idx - 1]["price_currency"])))

    def add_line(self):
        if not getattr(self, "_inv", None):
            QMessageBox.warning(self, "تنبيه", "اختار الفاتورة الأول.")
            return
        idx = self.lot.currentIndex()
        if not self.inv_lines or not (1 <= idx <= len(self.inv_lines)):
            QMessageBox.warning(self, "تنبيه", "اختار اللوط من الفاتورة.")
            return
        ln = self.inv_lines[idx - 1]
        k = self.kilos.value()
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو لازم يكون أكبر من صفر.")
            return
        self.lines.append({"lot_id": ln["lot_id"], "lot_no": ln["lot_no"],
                           "product": ln["product"], "kilos": k,
                           "count_tops": self.count.value(),
                           "price": self.price.value()})
        self.fill_lines()
        self.kilos.setValue(Decimal("0"))
        self.count.setValue(0)

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            del self.lines[row]
            self.fill_lines()

    def fill_lines(self):
        rate = Decimal(str(self._inv["fx_rate"])) if getattr(self, "_inv", None) else Decimal("0")
        self.grid.setRowCount(len(self.lines))
        total = Decimal("0")
        for i, ln in enumerate(self.lines):
            k = Decimal(str(ln["kilos"]))
            v = (k * Decimal(str(ln["price"])) * rate).quantize(Decimal("0.01"))
            total += v
            put_row(self.grid, i, [i + 1, ln["lot_no"], ln["product"], qty(ln["kilos"]),
                                   ln["count_tops"], money(ln["price"]), money(v)])
        self.total_lbl.setText(f"الإجمالي: {money(total)} ج.م")

    def save(self):
        if not self.can_edit:
            return
        if not getattr(self, "_inv", None):
            QMessageBox.warning(self, "تنبيه", "اختار الفاتورة الأول.")
            return
        try:
            res = cur_svc.create_return(
                self.date.date().toPython(), self.customer.currentData(),
                self._inv["id"], self.warehouse.currentData(),
                self.serial.text().strip(), "", self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ المرتجع برقم آلي {res['sys_no']} — "
            f"{money(res['total_currency'])} × {res['rate']} = "
            f"{money(res['total_egp'])} ج.م.")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.history.refresh()
        self.load_invoices()
