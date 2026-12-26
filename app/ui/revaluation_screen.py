"""شاشة 31 — إعادة تقييم المخزون: تغيير تكلفة الكيلو والفرق على 5160."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)


from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app.errors import BusinessError
from app.money import parse_price
from app import erp
from app.services import reports
from app.services import cost_correction as cc
from app.services import revaluation as rev
from app.ui.doc_common import (HistoryPanel, date_edit, fill_combo, money, put_row,
                                status_label,
                               qty, table)

NEW_COST_COL = 5


class RevaluationScreen(QWidget):
    """قايمة اللوطات اللي ليها رصيد، وتكتب تكلفة الكيلو الجديدة جنب القديمة."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("stock_revaluation")
        self._rows = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "إعادة تقييم جديدة")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "المخزن", "سطور", "كيلو", "الفرق", "ملاحظات",
             "الحالة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("warehouse", "warehouse", None), ("lines", "lines", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("total_value", "total_value", lambda v, r: money(v)),
             ("notes", "notes", None),
             ("status", "status", lambda v, r: status_label(v))],
            ["اللوط", "الصنف", "كيلو", "التكلفة القديمة", "التكلفة الجديدة", "الفرق"],
            [("lot_no", "lot_no", None), ("product", "product", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("old_cost", "old_cost", lambda v, r: money(v)),
             ("new_cost", "new_cost", lambda v, r: money(v)),
             ("diff_value", "diff_value", lambda v, r: money(v))],
            load_docs=rev.documents, load_lines=rev.lines,
            doc_table="revaluations")
        self.tabs.addTab(self.history, "التقييمات المحفوظة")
        self.history.refresh()
        self.cc_history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "السبب", "سطور", "فرق المخزون",
             "فرق المبيعات", "الحالة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("reason", "reason", None), ("lines", "lines", None),
             ("total_inventory", "total_inventory", lambda v, r: money(v)),
             ("total_cogs", "total_cogs", lambda v, r: money(v)),
             ("status", "status", lambda v, r: status_label(v))],
            ["اللوط", "الكيلو", "المباع", "التكلفة القديمة", "التكلفة الجديدة",
             "فرق المخزون", "فرق المبيعات"],
            [("lot_no", "lot_no", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("sold", "sold_kilos", lambda v, r: qty(v)),
             ("old_cost", "old_cost", lambda v, r: money(v)),
             ("new_cost", "new_cost", lambda v, r: money(v)),
             ("inv_diff", "inv_diff", lambda v, r: money(v)),
             ("cogs_diff", "cogs_diff", lambda v, r: money(v))],
            load_docs=cc.documents, load_lines=cc.lines,
            doc_table="cost_corrections")
        self.tabs.addTab(self.cc_history, "تصحيحات التكلفة")
        self.cc_history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: (self.history.refresh() if i == 1 else
                       self.cc_history.refresh() if i == 2 else None))

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("التقييم بيمسّ الرصيد الحالي بس (مفيش تغيير في الكميات). "
                      "اكتب التكلفة الجديدة في العمود الأخير، والفرق بيتحسب لوحده: "
                      "فرق موجب مدين 1300 / دائن 5160 فروق إعادة تقييم، والسالِب بالعكس.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("المخزن"))
        self.warehouse = SearchCombo()
        self.warehouse.setMinimumWidth(150)
        fill_combo(self.warehouse, reports.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.setItemText(0, "كل المخازن")
        self.warehouse.currentIndexChanged.connect(self.refresh_lots)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("النوع"))
        self.doc_kind = SearchCombo()
        self.doc_kind.setMinimumWidth(140)
        self.doc_kind.addItem("إعادة تقييم", "revaluation")
        self.doc_kind.addItem("تصحيح تكلفة", "correction")
        self.doc_kind.setToolTip(
            "إعادة تقييم: الفرق كله على 5160 فروق إعادة تقييم.\n"
            "تصحيح تكلفة: الفرق بيتوزّع — المخزون على 1300 والمباع على 5100.")
        head.addWidget(self.doc_kind)
        self.party = SearchCombo()
        self.party.setEnabled(False)
        self.party.setToolTip("الطرف المقابل في تصحيح التكلفة")
        self.party.addItem("بدون طرف (5160)", None)
        for kind, label, rows in (("dyehouse", "مصبغة", erp.dyehouses_list()),
                                  ("supplier", "مورد", erp.suppliers_list()),
                                  ("treasury", "خزينة", erp.treasuries_list())):
            for r in rows:
                self.party.addItem(f"{label}: {r['name']}", (kind, r["id"]))
        party_row = QHBoxLayout()
        party_row.addWidget(QLabel("الطرف المقابل (لتصحيح التكلفة)"))
        self.party.setFixedWidth(220)
        party_row.addWidget(self.party)
        party_row.addStretch(1)
        self.doc_kind.currentIndexChanged.connect(self.on_kind)
        head.addWidget(QLabel("ملاحظات / السبب"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        head.addWidget(self.notes)
        btn = QPushButton("تحديث القايمة")
        btn.clicked.connect(self.refresh_lots)
        head.addWidget(btn)
        head.addStretch(1)
        lay.addLayout(head)
        lay.addLayout(party_row)

        self.grid = table(["اللوط", "الصنف", "اللون", "كيلو", "التكلفة القديمة",
                           "التكلفة الجديدة", "الفرق"])
        self.grid.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                  | QAbstractItemView.EditTrigger.SelectedClicked
                                  | QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.grid.itemChanged.connect(self.recalc)
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        tail.addStretch(1)
        self.total_lbl = QLabel("الفرق: 0")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ إعادة التقييم")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        self.refresh_lots()
        return page

    # ---------------- البيانات ----------------
    def on_kind(self, *_):
        self.party.setEnabled(self.doc_kind.currentData() == "correction")
        self.refresh_lots()

    def refresh_lots(self):
        correction = (hasattr(self, "doc_kind")
                      and self.doc_kind.currentData() == "correction")
        if hasattr(self, "party"):
            self.party.setEnabled(correction)
        source = cc.lots_for_correction if correction else rev.lots_for_revaluation
        self._rows = [dict(r) for r in source(self.warehouse.currentData())]
        self.grid.blockSignals(True)
        self.grid.setRowCount(len(self._rows))
        for i, r in enumerate(self._rows):
            old = r["cost_per_kg"] or 0
            put_row(self.grid, i, [r["lot_no"], r["product"], r["color"],
                                   qty(r["kilos"]), money(old), money(old), "0.00"])
            for j in range(self.grid.columnCount()):
                it = self.grid.item(i, j)
                if j == NEW_COST_COL:
                    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable)
                    it.setData(Qt.ItemDataRole.UserRole, r["id"])
                else:
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.grid.blockSignals(False)
        self.update_total()

    def _new_cost(self, row):
        it = self.grid.item(row, NEW_COST_COL)
        try:
            return parse_price(it.text())
        except Exception:
            return None

    def recalc(self, item):
        if item.column() != NEW_COST_COL:
            return
        row = item.row()
        if not (0 <= row < len(self._rows)):
            return
        new_cost = self._new_cost(row)
        old = Decimal(str(self._rows[row]["cost_per_kg"] or 0))
        if new_cost is None:
            QMessageBox.warning(self, "تنبيه", "اكتب رقم صحيح في التكلفة الجديدة.")
            new_cost = old
        kilos = Decimal(str(self._rows[row]["kilos"]))
        diff = (kilos * (new_cost - old)).quantize(Decimal("0.01"))
        self.grid.blockSignals(True)
        self.grid.item(row, NEW_COST_COL).setText(f"{new_cost:.2f}")
        self.grid.item(row, NEW_COST_COL + 1).setText(money(diff))
        self.grid.blockSignals(False)
        self.update_total()

    def update_total(self):
        total = Decimal("0")
        for row, r in enumerate(self._rows):
            new_cost = self._new_cost(row)
            if new_cost is None:
                continue
            old = Decimal(str(r["cost_per_kg"] or 0))
            if new_cost == old:
                continue
            total += (Decimal(str(r["kilos"])) * (new_cost - old)).quantize(
                Decimal("0.01"))
        self.total_lbl.setText(f"الفرق: {money(total)}")

    # ---------------- الحفظ ----------------
    def save(self):
        if not self.can_edit:
            return
        lines = []
        for row, r in enumerate(self._rows):
            new_cost = self._new_cost(row)
            if new_cost is None:
                QMessageBox.warning(self, "تنبيه", "فيه تكلفة مكتوبة غلط.")
                return
            if new_cost != Decimal(str(r["cost_per_kg"] or 0)):
                lines.append({"lot_id": r["id"], "new_cost": new_cost})
        if not lines:
            QMessageBox.warning(self, "تنبيه",
                                "مفيش أي لوط اتغيرت تكلفته — اكتب التكلفة الجديدة الأول.")
            return
        try:
            if self.doc_kind.currentData() == "correction":
                res = cc.create(self.date.date().toPython(),
                                self.notes.text().strip(), lines,
                                "تصحيح تكلفة",
                                *(self.party.currentData() or (None, None)))
            else:
                res = rev.create(self.date.date().toPython(),
                                 self.warehouse.currentData(),
                                 self.notes.text().strip(), lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        if self.doc_kind.currentData() == "correction":
            QMessageBox.information(
                self, "تم الحفظ",
                f"اتحفظ تصحيح التكلفة برقم آلي {res['sys_no']} — "
                f"{res['lines']} لوط: المخزون {money(res['inventory'])} "
                f"وتكلفة المبيعات {money(res['cogs'])}.")
        else:
            QMessageBox.information(
                self, "تم الحفظ",
                f"اتحفظت إعادة التقييم برقم آلي {res['sys_no']} — "
                f"{res['lines']} لوط والفرق {money(res['value'])}.")
        self.notes.clear()
        self.history.refresh()
        self.refresh_lots()
