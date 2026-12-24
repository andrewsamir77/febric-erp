"""قايمة التسعير (شاشة المحاسبة): كل المستندات المحفوظة بدون أسعار.

الموظف اللي بيكتب المستند بيسجل الكميات بس، والقايمة دي بتجمع الناقص من
أوامر الشراء (جاهز وخام) وأذون استلام المصبغة، وتقرأ من قاعدة البيانات
المشتركة، فاللي بيسعّر ممكن يكون على جهاز تاني خالص.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from app.services import pricing
from app.ui.doc_common import money, qty, table
from app.ui.purchase_screen import price_spin


TITLES = {
    "raw": ("تسعير الخام", "أوامر شراء الخام اللي وصلت ولسه ما اتسعرتش."),
    "ready": ("تسعير الجاهز", "الجاهز اللي دخل المخزن ولسه ما اتسعرش."),
    "dye": ("تسعير المصابغ", "الشغل اللي رجع من المصبغة ولسه ما اتسعرش."),
}


class PricingScreen(QWidget):
    def __init__(self, kind, session):
        super().__init__()
        self.kind = kind
        self.session = session
        self.screen_key = pricing.screen_of(kind)
        self.can_price = session.can(self.screen_key, "add") and bool(session.see_prices)
        self.rows = []
        self.editors = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        title, subtitle = TITLES[kind]
        cap = QLabel(title)
        cap.setObjectName("PageTitle")
        lay.addWidget(cap)
        note = QLabel(subtitle + " — اختار المستند من القايمة اللي تحت، وحدد كمية "
                      "كل لوط وسعره. المستند مش بيتسعّر غير لما تحفظ.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        b_reload = QPushButton("تحديث")
        b_reload.clicked.connect(self.refresh)
        top.addWidget(b_reload)
        top.addStretch(1)
        self.count_lbl = QLabel("")
        top.addWidget(self.count_lbl)
        lay.addLayout(top)

        self.docs = table(["النوع", "الرقم الآلي", "رقم المستند", "التاريخ",
                           "الطرف", "الوجهة", "كيلو", "عدد"])
        self.docs.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.docs.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.docs.itemSelectionChanged.connect(self.load_lines)
        lay.addWidget(self.docs, 1)

        self.lines_lbl = QLabel("اختار مستند من القايمة.")
        self.lines_lbl.setStyleSheet("font-weight:700;")
        lay.addWidget(self.lines_lbl)
        self.lines = table(["الصنف", "اللوط", "كيلو", "عدد", "سعر الكيلو"])
        lay.addWidget(self.lines, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_save = QPushButton("ترحيل الأسعار")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        btns.addWidget(self.btn_save)
        lay.addLayout(btns)

        self.btn_save.setEnabled(self.can_price)
        if not self.can_price:
            note.setText(note.text() + "  (عندك صلاحية عرض بس على القايمة دي.)")
        self.refresh()

    def refresh(self):
        try:
            self.rows = pricing.queue(self.kind)
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            self.rows = []
        self.docs.blockSignals(True)
        self.docs.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            vals = [r["type_label"], r["sys_no"], r["serial"] or "—", r["doc_date"],
                    r["party"], r["dest"] or "—", qty(r.get("kilos")), r.get("count_tops")]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setData(Qt.ItemDataRole.UserRole, (r["doc_type"], r["doc_id"]))
                self.docs.setItem(i, j, it)
        self.docs.blockSignals(False)
        self.count_lbl.setText(f"مستندات ناقصة: {len(self.rows)}")
        self.lines.setRowCount(0)
        self.editors = []
        self.lines_lbl.setText("اختار مستند من القايمة.")

    def current(self):
        row = self.docs.currentRow()
        if 0 <= row < len(self.rows):
            return self.rows[row]
        return None

    def load_lines(self):
        doc = self.current()
        self.editors = []
        if not doc:
            self.lines.setRowCount(0)
            return
        rows = pricing.lines(doc["doc_type"], doc["doc_id"])
        is_dye = doc["doc_type"] == "dye"
        is_lot = doc["doc_type"] == "lot"
        headers = (["الصنف", "اللوط", "كيلو خام", "كيلو نهائي", "عدد",
                    "أجر الصباغة", "أجر التعبئة"] if is_dye else
                   (["الصنف", "اللوط", "كيلو", "عدد", "التكلفة (محسوبة)",
                     "سعر البيع (إنت اللي بتحدده)"]
                    if doc["doc_type"] in ("ready", "lot") else
                    ["الصنف", "اللوط", "كيلو", "عدد", "التكلفة (محسوبة)"]))
        self.lines.setColumnCount(len(headers))
        self.lines.setHorizontalHeaderLabels(headers)
        self.lines.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.lines.setRowCount(len(rows))
        for i, r in enumerate(rows):
            if is_dye:
                vals = [r["product"], r["lot_no"], qty(r["raw_kilos"]),
                        qty(r["finished_kilos"]), r["count_tops"]]
                dye_ed, pack_ed = price_spin(), price_spin()
                if r["dye_price"] is not None:
                    dye_ed.setValue(r["dye_price"])
                if r["pack_price"] is not None:
                    pack_ed.setValue(r["pack_price"])
                self.lines.setCellWidget(i, 5, dye_ed)
                self.lines.setCellWidget(i, 6, pack_ed)
                self.editors.append((r["id"], {"dye_price": dye_ed, "pack_price": pack_ed}))
            elif is_lot:
                # اللوط جاي من الصباغة أو من رصيد افتتاحي: التكلفة محسوبة خلاص،
                # اللي ناقص هو سعر البيع بس.
                vals = [r["product"], r["lot_no"], qty(r["kilos"]), r["count_tops"],
                        money(r["cost_per_kg"] or 0)]
                sale_ed = price_spin()
                if r.get("sale_price") is not None:
                    sale_ed.setValue(r["sale_price"])
                self.lines.setCellWidget(i, 5, sale_ed)
                self.editors.append((r["id"], {"sale_price": sale_ed}))
            else:
                vals = [r["product"], r["lot_no"] or "—", qty(r["kilos"]),
                        r["count_tops"]]
                ed = price_spin()
                if r["price"] is not None:
                    ed.setValue(r["price"])
                self.lines.setCellWidget(i, 4, ed)
                eds = {"price": ed}
                if doc["doc_type"] == "ready":
                    sale_ed = price_spin()
                    if r.get("sale_price") is not None:
                        sale_ed.setValue(r["sale_price"])
                    self.lines.setCellWidget(i, 5, sale_ed)
                    eds["sale_price"] = sale_ed
                self.editors.append((r["id"], eds))
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                it.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.lines.setItem(i, j, it)
        self.lines_lbl.setText(
            f"{doc['type_label']} — {doc['sys_no']} / {doc['serial'] or '—'} "
            f"({doc['party']})")

    def save(self):
        doc = self.current()
        if not doc or not self.can_price:
            return
        prices, sale_prices = {}, {}
        for line_id, eds in self.editors:
            if "sale_price" in eds:
                sv = eds["sale_price"].value()
                if sv and sv > 0:
                    sale_prices[line_id] = sv
            if "price" in eds:
                value = eds["price"].value()
                if value and value > 0:
                    prices[line_id] = value
            else:
                dye_v = eds["dye_price"].value()
                pack_v = eds["pack_price"].value()
                if (dye_v is not None) or (pack_v is not None):
                    prices[line_id] = {"dye_price": dye_v, "pack_price": pack_v}
        if not prices and not sale_prices:
            QMessageBox.warning(self, "تنبيه", "اكتب الأسعار الأول")
            return
        try:
            res = pricing.set_prices(doc["doc_type"], doc["doc_id"], prices,
                                     sale_prices or None)
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        left = res.get("unpriced_lines", 0) if isinstance(res, dict) else 0
        msg = "الأسعار اترحّلت."
        if left:
            msg += f"\nفاضل {left} سطر من غير سعر في نفس المستند."
        QMessageBox.information(self, "تم", msg)
        self.refresh()
