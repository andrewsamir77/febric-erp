"""شاشة 30 — تسوية مخزون (زيادة أو نقص)."""

from decimal import Decimal

from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)


from app.ui.flow import FlowLayout
from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app.errors import BusinessError
from app.services import adjustment as adj
from app.services import reports
from app.ui.doc_common import (HistoryPanel, date_edit, fill_combo, money, put_row,
                                status_label,
                               qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class AdjustmentScreen(QWidget):
    """تسوية المخزون: نوع (زيادة/نقص) + سبب إجباري، والحركة والقيد أوتوماتيك."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("stock_adjustment")
        self.lines = []
        self._lot_rows = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "تسوية جديدة")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "المخزن", "النوع", "السبب", "كيلو", "عدد",
             "القيمة", "الحالة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("warehouse", "warehouse", None),
             ("kind", "kind", lambda v, r: adj.KIND_LABEL.get(v, v)),
             ("reason_code", "reason_code", lambda v, r: adj.reason_label(v)),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("total_value", "total_value", lambda v, r: money(v)),
             ("status", "status", lambda v, r: status_label(v))],
            ["اللوط", "الصنف", "اللون", "كيلو", "عدد", "سعر الكيلو", "القيمة"],
            [("lot_no", "lot_no", None), ("product", "product", None),
             ("color", "color", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count_tops", "count_tops", lambda v, r: v),
             ("cost_per_kg", "cost_per_kg", lambda v, r: money(v)),
             ("value", "value", lambda v, r: money(v))],
            load_docs=adj.documents, load_lines=adj.lines,
            doc_table="adjustments")
        self.tabs.addTab(self.history, "التسويات المحفوظة")
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("التسوية بتسجّل الفرق بين الرصيد المسجل والجرد الفعلي. النقص "
                      "بيروح على 5150 تسويات مخزون مدين / 1300 مخزون جاهز دائن، "
                      "والزيادة بالعكس وبتتقيّم بتكلفة اللوط نفسه. السبب إجباري، "
                      "والنقص مايزيدش عن المتاح.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = FlowLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("المخزن"))
        self.warehouse = SearchCombo()
        self.warehouse.setMinimumWidth(150)
        fill_combo(self.warehouse, reports.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.reload_lots)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("نوع التسوية"))
        self.kind = SearchCombo()
        self.kind.addItem("نقص (الجرد أقل من المسجل)", "decrease")
        self.kind.addItem("زيادة (الجرد أكبر من المسجل)", "increase")
        self.kind.currentIndexChanged.connect(self.kind_changed)
        head.addWidget(self.kind)
        head.addWidget(QLabel("السبب"))
        self.reason = SearchCombo()
        for r in adj.reasons():
            self.reason.addItem(r["label"], r["code"])
        head.addWidget(self.reason)
        head.addWidget(QLabel("تفاصيل السبب"))
        self.reason_text = QLineEdit()
        self.reason_text.setPlaceholderText("تفاصيل السبب (إجباري لو «أخرى»)")
        self.reason_text.setMinimumWidth(210)
        head.addWidget(self.reason_text)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setPlaceholderText("ملاحظات")
        self.notes.setMinimumWidth(240)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        line = FlowLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("اللوط"))
        self.lot = SearchCombo()
        self.lot.setMinimumWidth(150)
        self.lot.currentIndexChanged.connect(self.lot_changed)
        line.addWidget(self.lot)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        line.addWidget(QLabel("تكلفة الكيلو (من اللوط)"))
        self.cost = price_spin()
        line.addWidget(self.cost)
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "اللوط", "الصنف", "اللون", "كيلو", "عدد",
                           "سعر الكيلو", "القيمة"])
        lay.addWidget(self.grid, 1)

        tail = FlowLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("كيلو: 0")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ التسوية")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        self.kind_changed()
        return page

    # ---------------- البيانات ----------------
    def kind_changed(self):
        """تكلفة الكيلو للعرض بس: النقص والزيادة الاتنين بيتقيّموا بتكلفة اللوط."""
        self.cost.setEnabled(False)
        self.lot_changed()

    def reload_lots(self):
        rows = adj.lots_in_warehouse(self.warehouse.currentData())
        self._lot_rows = rows
        fill_combo(self.lot, rows,
                   lambda r: f"{r['lot_no']} — {r['product']} (متاح {qty(r['kilos'])})",
                   keep_empty=True)
        self.lot_changed()

    def _lot(self):
        lot_id = self.lot.currentData()
        for r in self._lot_rows:
            if r["id"] == lot_id:
                return r
        return None

    def lot_changed(self):
        lot = self._lot()
        if lot is None:
            self.cost.setValue(Decimal("0"))
            return
        self.cost.setValue(Decimal(str(lot["cost_per_kg"] or 0)))

    # ---------------- السطور ----------------
    def add_line(self):
        lot = self._lot()
        if lot is None:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو لازم يكون أكبر من صفر.")
            return
        cost = Decimal(str(lot["cost_per_kg"] or 0))
        if cost <= 0:
            QMessageBox.warning(self, "تنبيه", "اللوط لسه من غير تكلفة — سعّره الأول.")
            return
        self.lines.append({"lot_id": lot["id"], "lot_no": lot["lot_no"],
                           "product": lot["product"], "color": lot["color"],
                           "kilos": kilos, "count_tops": self.count.value(),
                           "cost_per_kg": cost})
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
        value = Decimal("0")
        for i, ln in enumerate(self.lines):
            v = (Decimal(str(ln["kilos"])) * Decimal(str(ln["cost_per_kg"]))
                 ).quantize(Decimal("0.01"))
            total += Decimal(str(ln["kilos"]))
            value += v
            put_row(self.grid, i, [i + 1, ln["lot_no"], ln["product"], ln["color"],
                                   qty(ln["kilos"]), ln["count_tops"],
                                   money(ln["cost_per_kg"]), money(v)])
        self.total_lbl.setText(f"كيلو: {qty(total)} — القيمة: {money(value)}")

    # ---------------- الحفظ ----------------
    def save(self):
        if not self.can_edit:
            return
        try:
            res = adj.create(self.date.date().toPython(),
                             self.warehouse.currentData(),
                             self.kind.currentData(),
                             self.reason.currentData(),
                             self.reason_text.text(),
                             self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظت التسوية برقم آلي {res['sys_no']} — "
            f"{qty(res['kilos'])} كيلو بقيمة {money(res['value'])}.")
        self.lines = []
        self.fill_lines()
        self.reason_text.clear()
        self.notes.clear()
        self.history.refresh()
        self.reload_lots()
