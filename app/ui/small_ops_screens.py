"""شاشات العمليات الصغيرة: تحديث الإضافات والتجهيز (35) وتحديث بيانات لوط (36)."""

from decimal import Decimal

from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)


from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp
from app.errors import BusinessError
from app.services import small_ops as ops
from app.ui.doc_common import (HistoryPanel, date_edit, fill_combo, money, put_row,
                                status_label,
                               qty, table)
from app.ui.purchase_screen import kilos_spin, price_spin


class DyeUpdateScreen(QWidget):
    """شاشة 35 — تحديث الإضافات والتجهيز على استلام مصبغة اتسعّر خلاص."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("dye_update")
        self.items = []
        self._receipts = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "تحديث جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "إذن الاستلام", "المصبغة", "بنود", "المبلغ",
             "ملاحظات", "الحالة"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("receipt_no", "receipt_no", None), ("dyehouse", "dyehouse", None),
             ("items", "items", None),
             ("added_total", "added_total", lambda v, r: money(v)),
             ("notes", "notes", None),
             ("status", "status", lambda v, r: status_label(v))],
            ["النوع", "المبلغ", "الكيلو"],
            [("kind", "kind", lambda v, r: ops.kind_label(v)),
             ("amount", "amount", lambda v, r: money(v)),
             ("kilos", "kilos", lambda v, r: qty(v))],
            load_docs=ops.updates, load_lines=ops.update_items,
            doc_table="dye_updates")
        self.tabs.addTab(self.history, "التحديثات المحفوظة")
        self.history.refresh()
        self.tabs.currentChanged.connect(
            lambda i: self.history.refresh() if i == 1 else None)

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("التحديث بيضيف بنود تكلفة (تعبئة / إضافات / تجهيز) على استلام "
                      "مصبغة اتسعّر خلاص. القيد القديم بيتعكس ويتكتب قيد جديد بالتكلفة "
                      "المعدلة في نفس المعاملة، والتكلفة الجديدة بتتوزع على كيلو اللوط "
                      "وطبقاته الفرعية. حصة الكيلو اللي اتباع خلاص بتتحمل على تكلفة "
                      "المبيعات، والباقي على المخزون — والطرف اللي التكلفة عليه هو اللي "
                      "بتختاره هنا.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("إذن الاستلام المسعّر"))
        self.receipt = SearchCombo()
        self.receipt.setMinimumWidth(150)
        self.receipt.currentIndexChanged.connect(self.show_receipt)
        head.addWidget(self.receipt)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        # العنوان فوق الخانات مش جانبها: العنوان طويل، ولما يبقى في نفس السطر
        # مع الخانات بيتقص آخره على الشاشات الضيقة.
        lay.addWidget(QLabel("الطرف المستحق على التكلفة"))
        party_row = QHBoxLayout()
        party_row.setSpacing(8)
        self.party_type = SearchCombo()
        self.party_type.setFixedWidth(100)
        for code, label in ops.PARTY_TYPES:
            self.party_type.addItem(label, code)
        self.party_type.currentIndexChanged.connect(self.load_parties)
        party_row.addWidget(self.party_type)
        self.party = SearchCombo()
        self.party.setFixedWidth(170)
        party_row.addWidget(self.party)
        party_row.addStretch(1)
        lay.addLayout(party_row)

        self.info = QLabel("اختار الإذن علشان تشوف سطوره وتكلفته الحالية.")
        self.info.setObjectName("Hint")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("نوع التكلفة"))
        self.kind = SearchCombo()
        for code, label in ops.ITEM_KINDS:
            self.kind.addItem(label, code)
        line.addWidget(self.kind)
        line.addWidget(QLabel("المبلغ"))
        self.amount = price_spin()
        line.addWidget(self.amount)
        line.addWidget(QLabel("الكيلو (اختياري)"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        btn = QPushButton("إضافة بند")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_item)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.grid = table(["#", "النوع", "المبلغ", "الكيلو"])
        lay.addWidget(self.grid, 1)

        foot = QHBoxLayout()
        rm = QPushButton("حذف البند المحدد")
        rm.clicked.connect(self.del_item)
        foot.addWidget(rm)
        foot.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0.00")
        self.total_lbl.setObjectName("SectionTitle")
        foot.addWidget(self.total_lbl)
        save = QPushButton("حفظ التحديث")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        foot.addWidget(save)
        lay.addLayout(foot)
        self.load_parties()
        self.load_receipts()
        return page

    def load_parties(self):
        """قايمة الطرف المستحق على التكلفة المضافة (مصابغ / موردين / خزائن)."""
        kind = self.party_type.currentData()
        rows = (erp.dyehouses_list() if kind == "dyehouse"
                else erp.suppliers_list() if kind == "supplier"
                else erp.treasuries_list())
        fill_combo(self.party, rows, lambda r: r["name"], keep_empty=True)

    def load_receipts(self):
        self._receipts = ops.priced_receipts()
        fill_combo(self.receipt, self._receipts,
                   lambda r: (f"{r['sys_no']} — {r['doc_date']} — {r['dyehouse']} — "
                              f"{qty(r['kilos'])} كيلو — {money(r['total'])}"),
                   keep_empty=True)
        self.show_receipt()

    def current_receipt(self):
        idx = self.receipt.currentIndex()
        return self._receipts[idx - 1] if 1 <= idx <= len(self._receipts) else None

    def show_receipt(self):
        r = self.current_receipt()
        if r is None:
            self.info.setText("اختار الإذن علشان تشوف سطوره وتكلفته الحالية.")
            return
        rows = ops.receipt_lines(r["id"])
        parts = [f"{x['lot_no']}: {qty(x['finished_kilos'])} كيلو بتكلفة "
                 f"{money(x['cost_per_kg'])}/كيلو" for x in rows]
        self.info.setText("سطور الإذن — " + " | ".join(parts))
        # الافتراضي: مصبغة الإذن نفسها
        if self.party_type.currentData() == "dyehouse" and r.get("dyehouse_id"):
            idx = self.party.findData(r["dyehouse_id"])
            if idx >= 0:
                self.party.setCurrentIndex(idx)

    def add_item(self):
        amount = self.amount.value()
        if amount <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب مبلغ أكبر من صفر.")
            return
        self.items.append({"kind": self.kind.currentData(), "amount": amount,
                           "kilos": self.kilos.value()})
        self.fill_items()
        self.amount.setValue(Decimal("0"))
        self.kilos.setValue(Decimal("0"))

    def del_item(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.items):
            del self.items[row]
            self.fill_items()

    def fill_items(self):
        self.grid.setRowCount(len(self.items))
        total = Decimal("0")
        for i, it in enumerate(self.items):
            total += Decimal(str(it["amount"]))
            put_row(self.grid, i, [i + 1, ops.kind_label(it["kind"]),
                                   money(it["amount"]), qty(it["kilos"])])
        self.total_lbl.setText(f"الإجمالي: {money(total)}")

    def save(self):
        if not self.can_edit:
            return
        r = self.current_receipt()
        if r is None:
            QMessageBox.warning(self, "تنبيه", "اختار إذن الاستلام الأول.")
            return
        try:
            res = ops.add_costs(self.date.date().toPython(), r["id"],
                                self.notes.text().strip(), self.items,
                                party_type=self.party_type.currentData(),
                                party_id=self.party.currentData())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ التحديث برقم آلي {res['sys_no']} — إجمالي الإضافات "
            f"{money(res['added'])} واتوزّعت على تكلفة اللوط، وحصة المباع منها "
            f"اتحملت على تكلفة المبيعات.")
        self.items = []
        self.fill_items()
        self.notes.clear()
        self.history.refresh()
        self.load_receipts()


class LotEditScreen(QWidget):
    """شاشة 36 — تحديث بيانات لوط: اللون والملاحظات والوصف الداخلي بس."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("lot_edit")
        self._lots = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        note = QLabel("بتعدّل اللون والملاحظات والوصف الداخلي بس — الكميات والتكلفة "
                      "مش بتتغير من هنا، وكل تعديل بيتسجل في سجل التدقيق بالقديم والجديد.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(QLabel("دور على اللوط"))
        self.search = QLineEdit()
        self.search.setFixedWidth(180)
        self.search.setPlaceholderText("رقم اللوط")
        self.search.returnPressed.connect(self.load_lots)
        top.addWidget(self.search)
        btn = QPushButton("بحث")
        btn.clicked.connect(self.load_lots)
        top.addWidget(btn)
        top.addWidget(QLabel("اللوط"))
        self.lot = SearchCombo()
        self.lot.setMinimumWidth(150)
        self.lot.currentIndexChanged.connect(self.show_lot)
        top.addWidget(self.lot)
        top.addStretch(1)
        lay.addLayout(top)

        form = QHBoxLayout()
        form.setSpacing(8)
        form.addWidget(QLabel("اللون"))
        self.color = SearchCombo()
        self.color.setMinimumWidth(150)
        fill_combo(self.color, erp.colors_list(), lambda r: r["name"], keep_empty=True)
        form.addWidget(self.color)
        self.color_note = QLabel("اللون بيتحدد بعد رجوع اللوط من المصبغة.")
        self.color_note.setObjectName("Hint")
        self.color_note.setVisible(False)
        form.addWidget(self.color_note)
        form.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        form.addWidget(self.notes)
        form.addWidget(QLabel("وصف داخلي"))
        self.desc = QLineEdit()
        self.desc.setMinimumWidth(150)
        form.addWidget(self.desc)
        save = QPushButton("حفظ التعديل")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        form.addWidget(save)
        lay.addLayout(form)

        self.info = QLabel("")
        self.info.setObjectName("Hint")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        lay.addStretch(1)
        self.load_lots()

    def load_lots(self):
        self._lots = ops.lots_for_edit(self.search.text())
        fill_combo(self.lot, self._lots,
                   lambda r: f"{r['lot_no']} — {r['product']}"
                             f"{' / ' + r['color'] if r['color'] else ''}", keep_empty=True)
        self.show_lot()

    def current_lot(self):
        idx = self.lot.currentIndex()
        return self._lots[idx - 1] if 1 <= idx <= len(self._lots) else None

    def show_lot(self):
        lot = self.current_lot()
        if lot is None:
            self.info.setText("اختار اللوط.")
            return
        idx = self.color.findData(lot["color_id"])
        self.color.setCurrentIndex(idx if idx >= 0 else 0)
        # اللوط الخام مالوش لون: الخانة مقفولة ومكتوب جنبها السبب
        raw = lot["stage"] == "raw"
        self.color.setEnabled(not raw and self.can_edit)
        self.color_note.setVisible(raw)
        self.notes.setText(lot["notes"] or "")
        self.desc.setText(lot["internal_desc"] or "")
        self.info.setText(f"اللوط {lot['lot_no']} — {lot['product']} — المرحلة "
                          f"{lot['stage']}")

    def save(self):
        if not self.can_edit:
            return
        lot = self.current_lot()
        if lot is None:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط.")
            return
        try:
            res = ops.update_lot(lot["id"], self.color.currentData(),
                                 self.notes.text().strip(), self.desc.text().strip())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(self, "تم", f"اتحدّث اللوط {res['lot_no']}:\n"
                                            + "\n".join(res["changes"]))
        self.load_lots()
