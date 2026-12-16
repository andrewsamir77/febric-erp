from psycopg2 import errors
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from app import db


class CodeWidget(QWidget):
    """شاشة تكويد عامة: كود تلقائي + حقول + جدول. بتتكرر لكل الأكواد."""

    def __init__(self, table, fields, can_edit=True):
        super().__init__()
        self.table, self.fields, self.can_edit = table, fields, can_edit
        self.current_id = None
        self.rows = []
        self.edits = {}

        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.code_lbl = QLabel("(جديد)")
        form.addRow("الكود", self.code_lbl)
        for col, label in fields:
            e = QLineEdit()
            self.edits[col] = e
            form.addRow(label, e)
        lay.addLayout(form)

        btns = QHBoxLayout()
        self.btn_new = QPushButton("جديد")
        self.btn_save = QPushButton("حفظ")
        self.btn_toggle = QPushButton("إيقاف / تفعيل")
        for b in (self.btn_new, self.btn_save, self.btn_toggle):
            btns.addWidget(b)
        btns.addStretch()
        lay.addLayout(btns)
        self.btn_new.clicked.connect(self.new)
        self.btn_save.clicked.connect(self.save)
        self.btn_toggle.clicked.connect(self.toggle)
        for b in (self.btn_save, self.btn_toggle):
            b.setEnabled(can_edit)
        for e in self.edits.values():
            e.setReadOnly(not can_edit)
            e.returnPressed.connect(self.save)

        self.search = QLineEdit()
        self.search.setPlaceholderText("بحث...")
        self.search.textChanged.connect(self.fill)
        lay.addWidget(self.search)

        headers = ["الكود"] + [l for _, l in fields] + ["الحالة"]
        self.grid = QTableWidget(0, len(headers))
        self.grid.setHorizontalHeaderLabels(headers)
        self.grid.verticalHeader().setVisible(False)
        self.grid.setAlternatingRowColors(True)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid.itemSelectionChanged.connect(self.on_select)
        lay.addWidget(self.grid, 1)
        self.refresh()

    def refresh(self):
        self.rows = db.query(f"SELECT * FROM {self.table} ORDER BY id")
        self.fill()

    def fill(self):
        q = self.search.text().strip().lower()
        shown = [r for r in self.rows
                 if not q or q in str(r["id"]) or any(q in (r[c] or "").lower() for c, _ in self.fields)]
        self.grid.blockSignals(True)
        self.grid.setRowCount(len(shown))
        for i, r in enumerate(shown):
            vals = [str(r["id"])] + [r[c] or "" for c, _ in self.fields] + \
                   ["نشط" if r["active"] else "موقوف"]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, r["id"])
                if not r["active"]:
                    it.setForeground(QColor("gray"))
                self.grid.setItem(i, j, it)
        self.grid.blockSignals(False)

    def on_select(self):
        row = self.grid.currentRow()
        if row < 0 or self.grid.item(row, 0) is None:
            return
        rid = self.grid.item(row, 0).data(Qt.ItemDataRole.UserRole)
        r = next((x for x in self.rows if x["id"] == rid), None)
        if r is None:
            return
        self.current_id = rid
        self.code_lbl.setText(str(rid))
        for col, _ in self.fields:
            self.edits[col].setText(r[col] or "")

    def new(self):
        self.current_id = None
        self.code_lbl.setText("(جديد)")
        for e in self.edits.values():
            e.clear()
        self.grid.clearSelection()
        next(iter(self.edits.values())).setFocus()

    def save(self):
        if not self.can_edit:
            return
        vals = [self.edits[c].text().strip() for c, _ in self.fields]
        if not vals[0]:
            QMessageBox.warning(self, "تنبيه", f"اكتب {self.fields[0][1]}")
            return
        try:
            if self.current_id is None:
                cols = ",".join(c for c, _ in self.fields)
                ph = ",".join(["%s"] * len(vals))
                db.query(f"INSERT INTO {self.table}({cols}) VALUES ({ph})", vals)
            else:
                sets = ",".join(f"{c}=%s" for c, _ in self.fields)
                db.query(f"UPDATE {self.table} SET {sets} WHERE id=%s", vals + [self.current_id])
        except errors.UniqueViolation:
            QMessageBox.warning(self, "تنبيه", "الاسم ده موجود قبل كده")
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        self.refresh()
        self.new()

    def toggle(self):
        if self.current_id is None:
            return
        try:
            db.query(f"UPDATE {self.table} SET active = NOT active WHERE id=%s", (self.current_id,))
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        self.refresh()
        self.new()


class ProductColorScreen(QTabWidget):
    """شاشة 1: المنتج واللون منفصلين في تبويبين."""

    def __init__(self, can_edit=True):
        super().__init__()
        self.products = CodeWidget("products", [("name", "اسم المنتج")], can_edit)
        self.colors = CodeWidget("colors", [("name", "اسم اللون")], can_edit)
        self.addTab(self.products, "المنتجات")
        self.addTab(self.colors, "الألوان")

    def refresh(self):
        self.products.refresh()
        self.colors.refresh()
