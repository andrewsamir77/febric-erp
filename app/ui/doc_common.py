"""أدوات مشتركة بين شاشات الحركة (8 إلى 11)."""

from decimal import Decimal

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)


def money(v):
    if v is None:
        return "—"
    try:
        d = Decimal(str(v))
    except Exception:
        return "—"
    # العلامة السالبة على الشمال حتى في الاتجاه العربي
    return ("\u200e" if d < 0 else "") + f"{d:,.2f}"


def qty(v):
    if v is None:
        return "—"
    try:
        d = Decimal(str(v))
    except Exception:
        return "—"
    s = f"{d:,.3f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return ("\u200e" if d < 0 else "") + s


def date_edit():
    e = QDateEdit()
    e.setCalendarPopup(True)
    e.setDisplayFormat("yyyy-MM-dd")
    e.setDate(QDate.currentDate())
    e.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    e.setFixedWidth(130)
    return e


def fill_combo(combo, rows, label_fn, keep_empty=False):
    """rows: قايمة dict فيها id. بيرجع عدد العناصر."""
    combo.blockSignals(True)
    combo.clear()
    if keep_empty:
        combo.addItem("—", None)
    for r in rows:
        combo.addItem(label_fn(r), r["id"])
    combo.blockSignals(False)
    return combo.count()


def code_field():
    e = QLineEdit()
    e.setReadOnly(True)
    e.setMaximumWidth(90)
    e.setPlaceholderText("الكود")
    return e


def table(headers, stretch_last=False):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return t


def put_row(t, row, values, doc_id=None):
    for j, v in enumerate(values):
        text = str(v)
        if text.startswith("-"):
            text = "\u200e" + text
        it = QTableWidgetItem(text)
        if j == 0:
            it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        else:
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if doc_id is not None:
            it.setData(Qt.ItemDataRole.UserRole, doc_id)
        t.setItem(row, j, it)


class HistoryPanel(QWidget):
    """قايمة المستندات السابقة + سطور المستند اللي بتختاره."""

    def __init__(self, doc_headers, doc_cols, line_headers, line_cols,
                 load_docs, load_lines):
        super().__init__()
        self.load_docs, self.load_lines = load_docs, load_lines
        self.doc_cols, self.line_cols = doc_cols, line_cols
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        cap = QLabel("المستندات المحفوظة")
        cap.setObjectName("SectionTitle")
        top.addWidget(cap)
        top.addStretch(1)
        btn = QPushButton("تحديث")
        btn.clicked.connect(self.refresh)
        top.addWidget(btn)
        lay.addLayout(top)

        self.docs = table(doc_headers)
        self.docs.itemSelectionChanged.connect(self.show_lines)
        lay.addWidget(self.docs, 3)

        cap2 = QLabel("سطور المستند")
        cap2.setObjectName("SectionTitle")
        lay.addWidget(cap2)
        self.lines = table(line_headers)
        lay.addWidget(self.lines, 2)

    def refresh(self):
        rows = self.load_docs()
        self.docs.blockSignals(True)
        self.docs.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = []
            for _, key, fmt in self.doc_cols:
                v = r.get(key)
                vals.append(fmt(v, r) if fmt else v)
            put_row(self.docs, i, vals, doc_id=r["id"])
        self.docs.blockSignals(False)
        self.lines.setRowCount(0)

    def show_lines(self):
        row = self.docs.currentRow()
        if row < 0 or self.docs.item(row, 0) is None:
            return
        doc_id = self.docs.item(row, 0).data(Qt.ItemDataRole.UserRole)
        rows = self.load_lines(doc_id)
        self.lines.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = []
            for _, key, fmt in self.line_cols:
                v = r.get(key)
                vals.append(fmt(v, r) if fmt else v)
            put_row(self.lines, i, vals)
