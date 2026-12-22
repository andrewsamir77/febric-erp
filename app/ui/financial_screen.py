"""القوائم المالية (§7.5): ميزان المراجعة، قائمة الدخل، الميزانية — مع تصدير Excel."""

import os
import tempfile
from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)

from app import export
from app.services import financials
from app.ui.doc_common import date_edit, money, put_row, table


def _year_range(date_from, date_to):
    """الافتراضي: من أول السنة لتاريخ اليوم — عشان الشاشة ما تفتحش فاضية."""
    today = QDate.currentDate()
    date_from.setDate(QDate(today.year(), 1, 1))
    date_to.setDate(today)


def _export(parent, title, headers, rows, totals=None):
    msg = export.blocked_message()
    if msg:
        QMessageBox.information(parent, "تنبيه", msg)
        return
    path, _ = QFileDialog.getSaveFileName(parent, "احفظ ملف Excel", f"{title}.xlsx",
                                          "Excel (*.xlsx)")
    if not path:
        return
    export.write_sheet(path, headers, rows, title=title, totals=totals)
    QMessageBox.information(parent, "تم", f"الملف اتحفظ في:\n{path}")


class TrialBalanceTab(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(QLabel("من"))
        self.date_from = date_edit()
        top.addWidget(self.date_from)
        top.addWidget(QLabel("إلى"))
        self.date_to = date_edit()
        top.addWidget(self.date_to)
        _year_range(self.date_from, self.date_to)
        show = QPushButton("اعرض")
        show.setObjectName("Primary")
        show.clicked.connect(self.refresh)
        top.addWidget(show)
        top.addStretch(1)
        exp = QPushButton("تصدير Excel")
        exp.clicked.connect(self.export)
        top.addWidget(exp)
        lay.addLayout(top)
        self.grid = table(["الكود", "الحساب", "مدين", "دائن", "الرصيد"])
        lay.addWidget(self.grid, 1)
        self.rows = []

    def refresh(self):
        try:
            self.rows = financials.trial_balance(self.date_from.date().toPython(),
                                                 self.date_to.date().toPython())
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        self.grid.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            put_row(self.grid, i, [r["code"], r["name"], money(r["debit"]),
                                   money(r["credit"]), money(r["balance"])])

    def export(self):
        _export(self, "ميزان المراجعة", ["الكود", "الحساب", "مدين", "دائن", "الرصيد"],
                [[r["code"], r["name"], str(r["debit"]), str(r["credit"]),
                  str(r["balance"])] for r in self.rows])


class IncomeTab(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(QLabel("من"))
        self.date_from = date_edit()
        top.addWidget(self.date_from)
        top.addWidget(QLabel("إلى"))
        self.date_to = date_edit()
        top.addWidget(self.date_to)
        _year_range(self.date_from, self.date_to)
        show = QPushButton("اعرض")
        show.setObjectName("Primary")
        show.clicked.connect(self.refresh)
        top.addWidget(show)
        top.addStretch(1)
        exp = QPushButton("تصدير Excel")
        exp.clicked.connect(self.export)
        top.addWidget(exp)
        lay.addLayout(top)
        self.summary = QLabel("")
        self.summary.setObjectName("SectionTitle")
        lay.addWidget(self.summary)
        self.grid = table(["الكود", "الحساب", "النوع", "الرصيد"])
        lay.addWidget(self.grid, 1)
        self.rows = []

    def refresh(self):
        try:
            data = financials.income_statement(self.date_from.date().toPython(),
                                               self.date_to.date().toPython())
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        self.rows = data["rows"]
        self.grid.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            is_revenue = r["kind"] == "revenue"
            # الإيراد رصيده دائن (سالب في القيد) — بنعرضه موجب في قائمة الدخل
            shown = -r["balance"] if is_revenue else r["balance"]
            put_row(self.grid, i, [r["code"], r["name"],
                                   "إيراد" if is_revenue else "مصروف", money(shown)])
        self.summary.setText(
            f"الإيرادات: {money(data['revenue'])} ج.م — المصروفات: "
            f"{money(data['expense'])} ج.م — صافي الربح: {money(data['profit'])} ج.م")

    def export(self):
        _export(self, "قائمة الدخل", ["الكود", "الحساب", "النوع", "الرصيد"],
                [[r["code"], r["name"], r["kind"],
                  str(-r["balance"] if r["kind"] == "revenue" else r["balance"])]
                 for r in self.rows])


class BalanceSheetTab(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(QLabel("الميزانية في تاريخ"))
        self.as_of = date_edit()
        top.addWidget(self.as_of)
        self.as_of.setDate(QDate.currentDate())
        show = QPushButton("اعرض")
        show.setObjectName("Primary")
        show.clicked.connect(self.refresh)
        top.addWidget(show)
        top.addStretch(1)
        lay.addLayout(top)
        self.grid = table(["البند", "المبلغ"])
        lay.addWidget(self.grid, 1)
        self.summary = QLabel("")
        self.summary.setObjectName("SectionTitle")
        lay.addWidget(self.summary)

    def refresh(self):
        try:
            bs = financials.balance_sheet(self.as_of.date().toPython())
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        rows = [["الأصول", money(bs["assets"])],
                ["الخصوم", money(bs["liabilities"])],
                ["حقوق الملكية", money(bs["equity"])],
                ["ربح الفترة", money(bs["profit"])],
                ["إجمالي الخصوم + حقوق الملكية", money(bs["total_side"])]]
        self.grid.setRowCount(len(rows))
        for i, r in enumerate(rows):
            put_row(self.grid, i, r)
        self.summary.setText("الميزانية متوازنة" if bs["balanced"]
                             else "الميزانية مش متوازنة — راجع القيود")


class FinancialScreen(QWidget):
    """شاشة القوائم المالية بثلاث تبويبات."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.trial = TrialBalanceTab()
        self.income = IncomeTab()
        self.balance = BalanceSheetTab()
        self.tabs.addTab(self.trial, "ميزان المراجعة")
        self.tabs.addTab(self.income, "قائمة الدخل")
        self.tabs.addTab(self.balance, "الميزانية")
        lay.addWidget(self.tabs)
        self.refresh()

    def refresh(self):
        self.trial.refresh()
        self.income.refresh()
        self.balance.refresh()
