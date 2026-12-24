from psycopg2 import errors
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)


from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app.errors import BusinessError
from app.services import codes as codes_svc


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
        self.choices = {}
        for spec in fields:
            col, label = spec[0], spec[1]
            options = spec[2] if len(spec) > 2 else None
            if options:
                e = SearchCombo()
                e.addItem("—", "")
                for value, text in options:
                    e.addItem(text, value)
                self.choices[col] = dict(options)
            else:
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
            if isinstance(e, QLineEdit):
                e.setReadOnly(not can_edit)
                e.returnPressed.connect(self.save)
            else:
                e.setEnabled(can_edit)

        self.search = QLineEdit()
        self.search.setPlaceholderText("بحث...")
        self.search.textChanged.connect(self.fill)
        lay.addWidget(self.search)

        headers = ["الكود"] + [f[1] for f in fields] + ["الحالة"]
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
        self.rows = codes_svc.rows(self.table)
        self.fill()

    def fill(self):
        q = self.search.text().strip().lower()
        shown = [r for r in self.rows
                 if not q or q in str(r["id"])
                 or any(q in str(r[f[0]] or "").lower() for f in self.fields)]
        self.grid.blockSignals(True)
        self.grid.setRowCount(len(shown))
        for i, r in enumerate(shown):
            vals = [str(r["id"])] + [self._display(f[0], r[f[0]]) for f in self.fields] + \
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
        for spec in self.fields:
            col = spec[0]
            e = self.edits[col]
            if isinstance(e, QLineEdit):
                e.setText(r[col] or "")
            else:
                idx = e.findData(r[col] or "")
                e.setCurrentIndex(idx if idx >= 0 else 0)

    def _display(self, col, value):
        """نص العرض لحقل: للخيارات بنعرض الاسم العربي بدل الكود."""
        labels = self.choices.get(col)
        if labels:
            return labels.get(value, value or "")
        return value or ""

    def _value(self, col):
        e = self.edits[col]
        if isinstance(e, QLineEdit):
            return e.text().strip()
        return e.currentData() or ""

    def new(self):
        self.current_id = None
        self.code_lbl.setText("(جديد)")
        for e in self.edits.values():
            if isinstance(e, QLineEdit):
                e.clear()
            else:
                e.setCurrentIndex(0)
        self.grid.clearSelection()
        next(iter(self.edits.values())).setFocus()

    def save(self):
        if not self.can_edit:
            return
        vals = [self._value(f[0]) for f in self.fields]
        if not vals[0]:
            QMessageBox.warning(self, "تنبيه", f"اكتب {self.fields[0][1]}")
            return
        try:
            values = {f[0]: v for f, v in zip(self.fields, vals)}
            codes_svc.save(self.table, self.current_id, values)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        self.refresh()
        self.new()

    def toggle(self):
        if self.current_id is None:
            return
        try:
            codes_svc.toggle(self.table, self.current_id)
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        self.refresh()
        self.new()


class ProductColorScreen(QTabWidget):
    """شاشة 1: المنتج واللون منفصلين في تبويبين."""

    def __init__(self, can_edit=True):
        super().__init__()
        self.products = CodeWidget(
            "products", [("name", "اسم المنتج"),
                         ("min_kilos", "الحد الأدنى (كيلو)")], can_edit)
        self.colors = CodeWidget("colors", [("name", "اسم اللون")], can_edit)
        self.addTab(self.products, "المنتجات")
        self.addTab(self.colors, "الألوان")

    def refresh(self):
        self.products.refresh()
        self.colors.refresh()


class TreasuryWidget(CodeWidget):
    """تكويد الخزائن: الاسم + النوع (نقدية / شيكات / بنك)."""

    KINDS = [("cash", "نقدية"), ("cheques", "شيكات"), ("bank", "بنك")]

    def __init__(self, can_edit=True):
        super().__init__("treasuries",
                         [("name", "اسم الخزينة"), ("kind", "النوع", self.KINDS)],
                         can_edit)
