"""شاشة كشوف الحساب والمخازن: موردين، مصابغ، عملاء، مناديب، مخازن."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from app.ui.search_combo import SearchCombo
from app import erp, returns
from app.ui.doc_common import fill_combo, money, put_row, qty, table


def _pay(payment):
    return {"cash": "نقدي", "credit": "آجل", "return": "مرتجع",
            "opening": "افتتاحي"}.get(payment, payment or "—")


class _Statement(QWidget):
    """تبويب كشف واحد: اختيار الطرف + جدول + ملخص."""

    def __init__(self, party_label, load_parties):
        super().__init__()
        self.load_parties = load_parties
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 12, 4, 0)
        self.lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        lab = QLabel(party_label)
        lab.setMinimumWidth(lab.fontMetrics().horizontalAdvance(party_label) + 12)
        top.addWidget(lab)
        self.party = SearchCombo()
        self.party.setMinimumWidth(150)
        self.party.setMinimumHeight(34)
        top.addWidget(self.party)
        btn = QPushButton("عرض الكشف")
        btn.setMinimumHeight(34)
        btn.clicked.connect(self.refresh)
        top.addWidget(btn)
        top.addStretch(1)
        self.lay.addLayout(top)

        self.summary = QLabel("")
        self.summary.setStyleSheet("font-weight:700; font-size:13px;")
        self.summary.setWordWrap(True)
        self.summary.setWordWrap(True)

        self.tables = []

    def finish(self):
        """ملخص الكشف بيتحط في الاخر بعد الجداول، على عرض التبويب كله."""
        self.summary.setWordWrap(True)
        self.lay.addWidget(self.summary)

    def add_table(self, headers, stretch=1, min_height=120):
        t = table(headers)
        t.setMinimumHeight(min_height)
        self.lay.addWidget(t, stretch)
        self.tables.append(t)
        return t

    def reload_parties(self):
        current = self.party.currentData()
        rows = self.load_parties()
        self.party.blockSignals(True)
        fill_combo(self.party, rows, lambda r: r["name"], keep_empty=True)
        # fill_combo بيرجّع الإشارات في الآخر، فنمنعها تاني قبل ما نغيّر الاختيار
        # (تغيير الاختيار بيفتح refresh تاني ويدخل في لوب لا نهائي)
        self.party.blockSignals(True)
        idx = self.party.findData(current) if current is not None else -1
        if idx >= 0:
            self.party.setCurrentIndex(idx)
        elif self.party.count() > 1:
            self.party.setCurrentIndex(1)   # أول طرف في القايمة
        self.party.blockSignals(False)

    def clear_tables(self):
        for t in self.tables:
            t.setRowCount(0)


class SuppliersTab(_Statement):
    def __init__(self):
        super().__init__("المورد", erp.suppliers_list)
        self.grid = self.add_table(
            ["التاريخ", "الرقم الآلي", "رقم الفاتورة", "النوع", "الوجهة",
             "كيلو", "عدد", "القيمة", "الرصيد"])
        self.finish()
        self.reload_parties()
        self.party.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.reload_parties()
        sid = self.party.currentData()
        self.clear_tables()
        if not sid:
            self.summary.setText("")
            return
        rows = erp.supplier_statement(sid)
        self.grid.setRowCount(len(rows))
        bought = Decimal("0")
        balance = Decimal("0")
        for i, r in enumerate(rows):
            amount = Decimal(str(r["amount"] or 0))
            if r["kind"] in ("شراء", "مرتجع للمورد"):
                bought += amount
            balance = Decimal(str(r["balance"] or 0))
            put_row(self.grid, i, [
                r["doc_date"], r["sys_no"], r["serial"] or "—", r["kind"],
                r["dest"] or "—", qty(r["kilos"]), r["count_tops"],
                money(amount), money(balance)])
        self.summary.setText(
            f"إجمالي المشتريات: {money(bought)} ج.م — رصيد المورد: {money(balance)} ج.م")


class DyehousesTab(_Statement):
    def __init__(self):
        super().__init__("المصبغة", erp.dyehouses_list)
        cap1 = QLabel("الخام المرسل للمصبغة")
        cap1.setObjectName("SectionTitle")
        self.lay.addWidget(cap1)
        self.sent = self.add_table(
            ["التاريخ", "الرقم الآلي", "رقم الفاتورة", "اللوط", "الصنف", "اللون",
             "كيلو مرسل", "عدد", "الحالة"], min_height=90)
        cap2 = QLabel("الاستلام والمصاريف")
        cap2.setObjectName("SectionTitle")
        self.lay.addWidget(cap2)
        self.recv = self.add_table(
            ["التاريخ", "الرقم الآلي", "اللوط", "الصنف", "كيلو خام", "كيلو نهائي",
             "عدد", "صباغة", "تعبئة", "التكلفة", "سعر الكيلو", "المخزن"],
            min_height=90)
        cap3 = QLabel("تحويلات المصابغ")
        cap3.setObjectName("SectionTitle")
        self.lay.addWidget(cap3)
        self.trn = self.add_table(
            ["التاريخ", "الرقم الآلي", "من مصبغة", "إلى مصبغة", "اللوط", "الصنف",
             "اللون", "كيلو", "عدد"], min_height=90)
        cap4 = QLabel("حساب المصبغة (من القيود)")
        cap4.setObjectName("SectionTitle")
        self.lay.addWidget(cap4)
        self.account = self.add_table(
            ["التاريخ", "الرقم الآلي", "رقم المستند", "الحركة", "البيان",
             "مدين", "دائن", "الرصيد"], min_height=90)
        self.finish()
        self.reload_parties()
        self.party.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.reload_parties()
        did = self.party.currentData()
        self.clear_tables()
        if not did:
            self.summary.setText("")
            return
        sent, recv, pending = erp.dyehouse_statement(did)
        self.sent.setRowCount(len(sent))
        for i, r in enumerate(sent):
            if r["received"]:
                state = "اتستلم"
            elif r["cur_dh"] != did:
                state = "اتحول لمصبغة تانية"
            else:
                state = "مستني"
            put_row(self.sent, i, [r["doc_date"], r["sys_no"], r["serial"] or "—",
                                   r["lot_no"], r["product"], r["color"] or "—",
                                   qty(r["kilos"]), r["count_tops"], state])
        self.recv.setRowCount(len(recv))
        total = Decimal("0")
        dye_total = Decimal("0")
        for i, r in enumerate(recv):
            total += Decimal(str(r["total_cost"] or 0))
            dye_total += Decimal(str(r["raw_kilos"] or 0)) * Decimal(str(r["dye_price"] or 0))
            put_row(self.recv, i, [r["doc_date"], r["sys_no"], r["lot_no"],
                                   r["product"], qty(r["raw_kilos"]),
                                   qty(r["finished_kilos"]), r["count_tops"],
                                   money(r["dye_price"]), money(r["pack_price"]),
                                   money(r["total_cost"]), money(r["cost_per_kg"]),
                                   r["warehouse"]])
        trn = returns.dye_transfers_for(did)
        self.trn.setRowCount(len(trn))
        for i, r in enumerate(trn):
            put_row(self.trn, i, [r["doc_date"], r["sys_no"], r["from_dh"],
                                  r["to_dh"], r["lot_no"], r["product"],
                                  r["color"] or "—", qty(r["kilos"]),
                                  r["count_tops"]])
        account = erp.dyehouse_account(did)
        self.account.setRowCount(len(account))
        balance = Decimal("0")
        for i, r in enumerate(account):
            balance = Decimal(str(r["balance"] or 0))
            put_row(self.account, i, [r["doc_date"], r["sys_no"], r["serial"] or "—",
                                      r["kind"], r["dest"], money(r["debit"]),
                                      money(r["credit"]), money(balance)])
        p_k = sum(Decimal(str(r["kilos"] or 0)) for r in pending)
        p_t = sum(int(r["count_tops"] or 0) for r in pending)
        self.summary.setText(
            f"صباغة: {money(dye_total)} ج.م — إجمالي التكلفة: {money(total)} ج.م — "
            f"رصيد المصبغة: {money(balance)} ج.م — "
            f"مستني استلام: {len(pending)} لوط ({qty(p_k)} كيلو، {p_t} توب)")


class CustomersTab(_Statement):
    def __init__(self):
        super().__init__("العميل", erp.customers_list)
        self.grid = self.add_table(
            ["التاريخ", "الرقم الآلي", "رقم الفاتورة", "المندوب", "الدفع",
             "كيلو", "عدد", "القيمة", "الرصيد"])
        self.finish()
        self.reload_parties()
        self.party.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.reload_parties()
        cid = self.party.currentData()
        self.clear_tables()
        if not cid:
            self.summary.setText("")
            return
        rows = erp.customer_statement(cid)
        self.grid.setRowCount(len(rows))
        total = Decimal("0")
        balance = Decimal("0")
        for i, r in enumerate(rows):
            amount = Decimal(str(r["amount"] or 0))
            if r["kind"] == "فاتورة بيع":
                total += amount
            balance = Decimal(str(r["balance"] or 0))
            put_row(self.grid, i, [r["doc_date"], r["sys_no"], r["serial"] or "—",
                                   r["rep"], _pay(r["payment"]),
                                   qty(r["kilos"]), r["count_tops"], money(amount),
                                   money(balance)])
        self.summary.setText(
            f"إجمالي المبيعات: {money(total)} ج.م — رصيد العميل: {money(balance)} ج.م")


class RepsTab(_Statement):
    def __init__(self):
        super().__init__("المندوب", erp.reps_list)
        self.grid = self.add_table(
            ["التاريخ", "الرقم الآلي", "العميل", "الدفع", "كيلو", "عدد",
             "الإجمالي", "تراكمي"])
        self.finish()
        self.reload_parties()
        self.party.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.reload_parties()
        rid = self.party.currentData()
        self.clear_tables()
        if not rid:
            self.summary.setText("")
            return
        rows = erp.rep_statement(rid)
        self.grid.setRowCount(len(rows))
        total = Decimal("0")
        for i, r in enumerate(rows):
            amount = Decimal(str(r["total"] or 0))
            total += amount
            put_row(self.grid, i, [r["doc_date"], r["sys_no"], r["customer"],
                                   _pay(r["payment"]), qty(r["kilos"]),
                                   r["count_tops"], money(amount), money(total)])
        self.summary.setText(f"إجمالي مبيعات المندوب: {money(total)} ج.م")


class WarehousesTab(_Statement):
    def __init__(self):
        super().__init__("المخزن", erp.warehouses_list)
        cap1 = QLabel("حركة المخزن")
        cap1.setObjectName("SectionTitle")
        self.lay.addWidget(cap1)
        self.grid = self.add_table(
            ["التاريخ", "الحركة", "الرقم الآلي", "اللوط", "الصنف", "اللون",
             "داخل كيلو", "خارج كيلو", "رصيد كيلو", "داخل عدد", "خارج عدد",
             "رصيد عدد"])
        cap2 = QLabel("الأرصدة الحالية باللوط")
        cap2.setObjectName("SectionTitle")
        self.lay.addWidget(cap2)
        self.stock = self.add_table(
            ["اللوط", "الصنف", "اللون", "الحالة", "كيلو متاح", "عدد متاح",
             "سعر الكيلو", "القيمة"])
        self.finish()
        self.reload_parties()
        self.party.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.reload_parties()
        wid = self.party.currentData()
        self.clear_tables()
        if not wid:
            self.summary.setText("")
            return
        rows = erp.warehouse_movements(wid)
        self.grid.setRowCount(len(rows))
        bk = Decimal("0")
        bt = 0
        for i, r in enumerate(rows):
            bk += Decimal(str(r["k_in"] or 0)) - Decimal(str(r["k_out"] or 0))
            bt += int(r["t_in"] or 0) - int(r["t_out"] or 0)
            put_row(self.grid, i, [r["doc_date"], r["kind"], r["sys_no"],
                                   r["lot_no"], r["product"], r["color"] or "—",
                                   qty(r["k_in"]), qty(r["k_out"]), qty(bk),
                                   r["t_in"], r["t_out"], bt])
        stock = erp.warehouse_stock(wid)
        self.stock.setRowCount(len(stock))
        value = Decimal("0")
        for i, r in enumerate(stock):
            value += Decimal(str(r["value"] or 0))
            put_row(self.stock, i, [r["lot_no"], r["product"], r["color"] or "—",
                                    "جاهز" if r["stage"] == "ready" else "مصبوغ",
                                    qty(r["kilos_available"]),
                                    r["count_available"], money(r["cost_per_kg"]),
                                    money(r["value"])])
        self.summary.setText(
            f"رصيد المخزن: {qty(bk)} كيلو / {bt} توب — قيمة المخزون: {money(value)} ج.م")


class ReportsScreen(QTabWidget):
    def __init__(self):
        super().__init__()
        self.tabs = [SuppliersTab(), DyehousesTab(), CustomersTab(), RepsTab(),
                     WarehousesTab()]
        for t, name in zip(self.tabs,
                           ["الموردين", "المصابغ", "العملاء", "مناديب البيع", "المخازن"]):
            self.addTab(t, name)

    def refresh(self):
        for t in self.tabs:
            t.refresh()
