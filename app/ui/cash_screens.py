"""شاشات الخزينة: سند قبض، سند صرف، مصروف، سحب شريك، والشيكات (§5 و§5.1)."""

from decimal import Decimal

from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)


from app.ui.flow import FlowLayout
from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp
from app.errors import BusinessError
from app.services import cash as cash_svc
from app.services import codes as codes_svc
from app.ui import print_flow
from app.ui.doc_common import (DecimalEdit, HistoryPanel, date_edit, fill_combo,
                                status_label,
                               money, put_row, table)


def money_edit(width=130):
    return DecimalEdit(places=2, width=width, label="المبلغ", example="1500.00")


def treasury_combo():
    c = SearchCombo()
    c.setMinimumWidth(150)
    fill_combo(c, codes_svc.active("treasuries"), lambda r: r["name"], keep_empty=True)
    return c


def _row(lay):
    row = FlowLayout()
    lay.addLayout(row)
    return row


class ReceiptScreen(QWidget):
    """سند قبض من عميل — نقدي أو بشيك (بيتسجل في الشيكات تحت التحصيل)."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        r1 = _row(lay)
        r1.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        r1.addWidget(self.date)
        r1.addWidget(QLabel("العميل"))
        self.customer = SearchCombo()
        self.customer.setMinimumWidth(150)
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"], keep_empty=True)
        r1.addWidget(self.customer)
        r1.addWidget(QLabel("المبلغ"))
        self.amount = money_edit()
        r1.addWidget(self.amount)
        r1.addWidget(QLabel("الطريقة"))
        self.method = SearchCombo()
        self.method.addItem("نقدي", "cash")
        self.method.addItem("شيك", "cheque")
        self.method.currentIndexChanged.connect(self.toggle_cheque)
        r1.addWidget(self.method)
        r1.addWidget(QLabel("الخزينة"))
        self.treasury = treasury_combo()
        r1.addWidget(self.treasury)
        r1.addWidget(QLabel("المندوب"))
        self.rep = SearchCombo()
        self.rep.setMinimumWidth(150)
        fill_combo(self.rep, erp.reps_list(), lambda r: r["name"], keep_empty=True)
        r1.addWidget(self.rep)
        r1.addStretch(1)

        r2 = _row(lay)
        self.cheque_box = QWidget()
        cb = QHBoxLayout(self.cheque_box)
        cb.setContentsMargins(0, 0, 0, 0)
        cb.addWidget(QLabel("رقم الشيك"))
        self.cheque_no = QLineEdit()
        self.cheque_no.setFixedWidth(120)
        cb.addWidget(self.cheque_no)
        cb.addWidget(QLabel("البنك"))
        self.bank = QLineEdit()
        self.bank.setFixedWidth(150)
        cb.addWidget(self.bank)
        cb.addWidget(QLabel("تاريخ الاستلام"))
        self.received = date_edit()
        cb.addWidget(self.received)
        cb.addWidget(QLabel("تاريخ الاستحقاق"))
        self.due = date_edit()
        cb.addWidget(self.due)
        r2.addWidget(self.cheque_box)
        r2.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        r2.addWidget(self.notes)
        r2.addStretch(1)
        self.toggle_cheque()

        btns = _row(lay)
        save = QPushButton("حفظ سند القبض")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        btns.addWidget(save)
        btns.addStretch(1)

        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "العميل", "المبلغ", "الطريقة", "الخزينة", "المندوب"],
            [("sys_no", "sys_no", None), ("date", "doc_date", None),
             ("party", "party", None), ("amount", "amount", lambda v, r: money(v)),
             ("method", "method", lambda v, r: "نقدي" if v == "cash" else "شيك"),
             ("wh", "treasury", None), ("rep", "rep", None)],
            ["سطر"], [("n", "id", None)],
            load_docs=cash_svc.receipts_list,
            load_lines=lambda doc_id: [],
            print_title="سند قبض", doc_table="receipts")
        lay.addWidget(self.history, 1)
        self.history.refresh()

    def toggle_cheque(self):
        self.cheque_box.setVisible(self.method.currentData() == "cheque")

    def save(self):
        cheque = None
        if self.method.currentData() == "cheque":
            cheque = {"cheque_no": self.cheque_no.text().strip(),
                      "bank": self.bank.text().strip(),
                      "received_on": self.received.date().toPython(),
                      "due_on": self.due.date().toPython(),
                      "amount": self.amount.value()}
        try:
            res = cash_svc.create_receipt(
                self.date.date().toPython(), self.customer.currentData(),
                self.amount.value(), self.method.currentData(),
                self.treasury.currentData(), self.rep.currentData(),
                self.notes.text().strip(), cheque)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ سند القبض برقم آلي {res['sys_no']} بمبلغ {money(self.amount.value())} ج.م.")
        self.offer_print(res)
        self.amount.setValue(0)
        self.history.refresh()

    def offer_print(self, res):
        method = "نقدي" if self.method.currentData() == "cash" else "شيك"
        header = [("الرقم الآلي", res["sys_no"]),
                  ("التاريخ", str(self.date.date().toPython())),
                  ("العميل", self.customer.currentText()),
                  ("الطريقة", method),
                  ("الخزينة", self.treasury.currentText() or "—")]
        if method == "شيك":
            header += [("رقم الشيك", self.cheque_no.text().strip()),
                       ("البنك", self.bank.text().strip() or "—"),
                       ("الاستحقاق", str(self.due.date().toPython()))]
        print_flow.after_save(self, "سند قبض", header, ["البيان", "المبلغ"],
                              [["تحصيل من العميل", money(self.amount.value())]],
                              ["الإجمالي", money(self.amount.value())])

    def refresh(self):
        self.history.refresh()


class PaymentScreen(QWidget):
    """سند صرف لمورد/مصبغة/شريك — نقدي أو خصم من المورد."""

    PARTIES = [("supplier", "مورد"), ("dyehouse", "مصبغة"), ("partner", "شريك"),
               ("customer", "عميل")]

    def __init__(self, session):
        super().__init__()
        self.session = session
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        r1 = _row(lay)
        r1.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        r1.addWidget(self.date)
        r1.addWidget(QLabel("الطرف"))
        self.party_type = SearchCombo()
        for value, text in self.PARTIES:
            self.party_type.addItem(text, value)
        self.party_type.currentIndexChanged.connect(self.load_parties)
        r1.addWidget(self.party_type)
        r1.addWidget(QLabel("الاسم"))
        self.party = SearchCombo()
        self.party.setMinimumWidth(150)
        r1.addWidget(self.party)
        r1.addWidget(QLabel("المبلغ"))
        self.amount = money_edit()
        r1.addWidget(self.amount)
        r1.addWidget(QLabel("الطريقة"))
        self.method = SearchCombo()
        self.method.addItem("نقدي", "cash")
        self.method.addItem("خصم من المورد", "discount")
        r1.addWidget(self.method)
        r1.addWidget(QLabel("الخزينة"))
        self.treasury = treasury_combo()
        r1.addWidget(self.treasury)
        r1.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        r1.addWidget(self.notes)
        r1.addStretch(1)

        btns = _row(lay)
        save = QPushButton("حفظ سند الصرف")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        btns.addWidget(save)
        btns.addStretch(1)

        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "النوع", "المبلغ", "الطريقة"],
            [("sys_no", "sys_no", None), ("date", "doc_date", None),
             ("party", "party_type",
              lambda v, r: {"supplier": "مورد", "dyehouse": "مصبغة",
                            "partner": "شريك"}.get(v, v)),
             ("amount", "amount", lambda v, r: money(v)),
             ("method", "method", lambda v, r: "نقدي" if v == "cash" else "خصم")],
            ["سطر"], [("n", "id", None)],
            load_docs=cash_svc.payments_list,
            load_lines=lambda doc_id: [],
            print_title="سند صرف", doc_table="payments")
        lay.addWidget(self.history, 1)
        self.load_parties()
        self.history.refresh()

    def load_parties(self):
        kind = self.party_type.currentData()
        rows = (erp.suppliers_list() if kind == "supplier"
                else erp.dyehouses_list() if kind == "dyehouse"
                else codes_svc.active("partners"))
        fill_combo(self.party, rows, lambda r: r["name"], keep_empty=True)

    def save(self):
        try:
            res = cash_svc.create_payment(
                self.date.date().toPython(), self.party_type.currentData(),
                self.party.currentData(), self.amount.value(),
                self.method.currentData(),
                self.treasury.currentData() if self.method.currentData() == "cash" else None,
                self.notes.text().strip())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ سند الصرف برقم آلي {res['sys_no']} بمبلغ {money(self.amount.value())} ج.م.")
        self.amount.setValue(0)
        self.history.refresh()

    def refresh(self):
        self.history.refresh()


class ExpenseScreen(QWidget):
    """مصروف: نوع المصروف + خزينة + مبلغ."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        r1 = _row(lay)
        r1.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        r1.addWidget(self.date)
        r1.addWidget(QLabel("نوع المصروف"))
        self.kind = SearchCombo()
        self.kind.setMinimumWidth(150)
        fill_combo(self.kind, codes_svc.active("expense_types"), lambda r: r["name"],
                   keep_empty=True)
        r1.addWidget(self.kind)
        r1.addWidget(QLabel("الخزينة"))
        self.treasury = treasury_combo()
        r1.addWidget(self.treasury)
        r1.addWidget(QLabel("المبلغ"))
        self.amount = money_edit()
        r1.addWidget(self.amount)
        r1.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        r1.addWidget(self.notes)
        r1.addStretch(1)
        btns = _row(lay)
        save = QPushButton("حفظ المصروف")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        btns.addWidget(save)
        btns.addStretch(1)

        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "النوع", "الخزينة", "المبلغ", "ملاحظات",
             "الحالة"],
            [("sys_no", "sys_no", None), ("date", "doc_date", None),
             ("kind", "expense_type", None), ("wh", "treasury", None),
             ("amount", "amount", lambda v, r: money(v)), ("note", "notes", None),
             ("status", "status", lambda v, r: status_label(v))],
            ["سطر"], [("n", "id", None)],
            load_docs=cash_svc.expenses_list,
            load_lines=lambda doc_id: [],
            print_title="مصروف", doc_table="expenses")
        lay.addWidget(self.history, 1)
        self.history.refresh()

    def save(self):
        try:
            res = cash_svc.create_expense(
                self.date.date().toPython(), self.kind.currentData(),
                self.treasury.currentData(), self.amount.value(),
                self.notes.text().strip())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ المصروف برقم آلي {res['sys_no']} بمبلغ {money(self.amount.value())} ج.م.")
        self.amount.setValue(0)
        self.history.refresh()

    def refresh(self):
        self.history.refresh()


class PartnerWithdrawalScreen(QWidget):
    """سحب شريك من خزينة."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        r1 = _row(lay)
        r1.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        r1.addWidget(self.date)
        r1.addWidget(QLabel("الشريك"))
        self.partner = SearchCombo()
        self.partner.setMinimumWidth(150)
        fill_combo(self.partner, codes_svc.active("partners"), lambda r: r["name"],
                   keep_empty=True)
        r1.addWidget(self.partner)
        r1.addWidget(QLabel("الخزينة"))
        self.treasury = treasury_combo()
        r1.addWidget(self.treasury)
        r1.addWidget(QLabel("المبلغ"))
        self.amount = money_edit()
        r1.addWidget(self.amount)
        r1.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        r1.addWidget(self.notes)
        r1.addStretch(1)
        btns = _row(lay)
        save = QPushButton("حفظ السحب")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        btns.addWidget(save)
        btns.addStretch(1)

        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "الشريك", "الخزينة", "المبلغ", "الحالة"],
            [("sys_no", "sys_no", None), ("date", "doc_date", None),
             ("partner", "partner", None), ("wh", "treasury", None),
             ("amount", "amount", lambda v, r: money(v)),
             ("status", "status", lambda v, r: status_label(v))],
            ["سطر"], [("n", "id", None)],
            load_docs=cash_svc.partner_withdrawals_list,
            load_lines=lambda doc_id: [],
            print_title="سحب شريك", doc_table="partner_withdrawals")
        lay.addWidget(self.history, 1)
        self.history.refresh()

    def save(self):
        try:
            res = cash_svc.create_partner_withdrawal(
                self.date.date().toPython(), self.partner.currentData(),
                self.treasury.currentData(), self.amount.value(),
                self.notes.text().strip())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ السحب برقم آلي {res['sys_no']} بمبلغ {money(self.amount.value())} ج.م.")
        self.amount.setValue(0)
        self.history.refresh()

    def refresh(self):
        self.history.refresh()


class ChequesScreen(QWidget):
    """متابعة الشيكات: تحصيل / تظهير لمورد / ارتداد."""

    STATUS = {"in_treasury": "في الخزينة", "collected": "محصّل",
              "bounced": "مرتد", "endorsed": "مظهَّر لمورد"}

    def __init__(self, session):
        super().__init__()
        self.session = session
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        r1 = _row(lay)
        r1.addWidget(QLabel("اعرض"))
        self.filter = SearchCombo()
        self.filter.addItem("كل الشيكات", None)
        for value, text in self.STATUS.items():
            self.filter.addItem(text, value)
        self.filter.currentIndexChanged.connect(self.refresh)
        r1.addWidget(self.filter)
        r1.addWidget(QLabel("خزينة التحصيل"))
        self.treasury = treasury_combo()
        r1.addWidget(self.treasury)
        r1.addWidget(QLabel("المورد للتظهير"))
        self.supplier = SearchCombo()
        self.supplier.setMinimumWidth(150)
        fill_combo(self.supplier, erp.suppliers_list(), lambda r: r["name"], keep_empty=True)
        r1.addWidget(self.supplier)
        r1.addStretch(1)

        r2 = _row(lay)
        b1 = QPushButton("تحصيل الشيك")
        b1.clicked.connect(self.collect)
        b2 = QPushButton("تظهير لمورد")
        b2.clicked.connect(self.endorse)
        b3 = QPushButton("ارتداد الشيك")
        b3.clicked.connect(self.bounce)
        for b in (b1, b2, b3):
            r2.addWidget(b)
        r2.addStretch(1)

        self.grid = table(["الرقم", "رقم الشيك", "البنك", "العميل", "المورد",
                           "الاستحقاق", "المبلغ", "الحالة"])
        lay.addWidget(self.grid, 1)
        self.rows = []
        self.refresh()

    def refresh(self):
        self.rows = cash_svc.cheques_list(self.filter.currentData())
        self.grid.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            put_row(self.grid, i, [r["sys_no"], r["cheque_no"], r["bank"] or "—",
                                   r["customer"], r["supplier"] or "—", r["due_on"],
                                   money(r["amount"]),
                                   self.STATUS.get(r["status"], r["status"])],
                    doc_id=r["id"])

    def current(self):
        row = self.grid.currentRow()
        if row < 0 or row >= len(self.rows):
            QMessageBox.warning(self, "تنبيه", "اختار الشيك من القايمة الأول.")
            return None
        return self.rows[row]

    @staticmethod
    def today():
        from datetime import date
        return date.today()

    def collect(self):
        ch = self.current()
        if not ch:
            return
        if not self.treasury.currentData():
            QMessageBox.warning(self, "تنبيه", "اختار خزينة التحصيل.")
            return
        try:
            cash_svc.collect_cheque(ch["id"], self.treasury.currentData(), self.today())
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        QMessageBox.information(self, "تم", "الشيك اتحصّل ودخل الخزينة.")
        self.refresh()

    def endorse(self):
        ch = self.current()
        if not ch:
            return
        if not self.supplier.currentData():
            QMessageBox.warning(self, "تنبيه", "اختار المورد اللي هياخد الشيك.")
            return
        try:
            cash_svc.endorse_cheque(ch["id"], self.supplier.currentData(), self.today())
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        QMessageBox.information(self, "تم", "الشيك اتظهّر للمورد كدفعة.")
        self.refresh()

    def bounce(self):
        ch = self.current()
        if not ch:
            return
        try:
            cash_svc.bounce_cheque(ch["id"], self.today())
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        QMessageBox.information(self, "تم", "الشيك اتردّ ورجعت المديونية على العميل.")
        self.refresh()


class CashTabs(QWidget):
    """كل حركات الخزينة في شاشة واحدة بتبويبات."""

    def __init__(self, session):
        super().__init__()
        tabs = QTabWidget()
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        self.receipts = ReceiptScreen(session)
        self.payments = PaymentScreen(session)
        self.expenses = ExpenseScreen(session)
        self.withdrawals = PartnerWithdrawalScreen(session)
        self.cheques = ChequesScreen(session)
        tabs.addTab(self.receipts, "سند قبض")
        tabs.addTab(self.payments, "سند صرف")
        tabs.addTab(self.expenses, "مصروفات")
        tabs.addTab(self.withdrawals, "سحب شركاء")
        tabs.addTab(self.cheques, "الشيكات")

    def refresh(self):
        for w in (self.receipts, self.payments, self.expenses, self.withdrawals,
                  self.cheques):
            w.refresh()
