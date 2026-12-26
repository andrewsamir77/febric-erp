"""شاشة 15 (تحويل بين المخازن) وشاشة 16 (تحويل بين المصابغ)."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)


from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp, returns
from app.ui import print_flow
from app.ui.doc_common import (HistoryPanel, date_edit, dec, fill_combo, money,
                                status_label,
                               put_row, qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin


class WarehouseTransferScreen(QWidget):
    def __init__(self, session, title="تحويل بين المخازن",
                 subtitle="نقل لوط أو جزء منه بين مخزنين بنفس التكلفة"):
        super().__init__()
        self.session = session
        self.title, self.subtitle = title, subtitle
        self.can_edit = session.can_edit("transfer_wh")
        self.lines, self.lots = [], []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "تحويل جديد")

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الإذن", "التاريخ", "من مخزن", "إلى مخزن", "كيلو", "عدد",
             "الحالة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("dest", "dest", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("status", "status", lambda v, r: status_label(v))],
            ["اللوط", "اللوط بعد التحويل", "الصنف", "اللون", "كيلو", "عدد", "سعر الكيلو"],
            [("from", "lot_from", None), ("to", "lot_to", None),
             ("product", "product", None), ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("cpk", "cost_per_kg", lambda v, r: money(v))],
            load_docs=returns.transfer_docs,
            load_lines=returns.transfer_lines,
            print_title=self.title, doc_table="transfers")
        self.tabs.addTab(self.history, "التحويلات السابقة")
        self.history.refresh()

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        head = QLabel(self.title)
        head.setObjectName("PageTitle")
        lay.addWidget(head)
        sub = QLabel(self.subtitle)
        sub.setObjectName("Hint")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.date = date_edit()
        head.addWidget(QLabel("التاريخ"))
        head.addWidget(self.date)
        head.addWidget(QLabel("من مخزن"))
        self.from_wh = SearchCombo()
        self.from_wh.setMinimumWidth(150)
        fill_combo(self.from_wh, erp.warehouses_list(), lambda r: r["name"], keep_empty=True)
        self.from_wh.currentIndexChanged.connect(self.load_lots)
        head.addWidget(self.from_wh)
        head.addWidget(QLabel("إلى مخزن"))
        self.to_wh = SearchCombo()
        self.to_wh.setMinimumWidth(150)
        fill_combo(self.to_wh, erp.warehouses_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.to_wh)
        head.addWidget(QLabel("رقم الإذن"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(120)
        head.addWidget(self.serial)
        head.addStretch(1)
        lay.addLayout(head)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("اللوط"))
        self.lot = SearchCombo()
        self.lot.setMinimumWidth(150)
        self.lot.currentIndexChanged.connect(self.show_lot)
        line.addWidget(self.lot)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        self.btn_add = QPushButton("إضافة سطر")
        self.btn_add.setObjectName("Primary")
        self.btn_add.clicked.connect(self.add_line)
        line.addWidget(self.btn_add)
        line.addStretch(1)
        lay.addLayout(line)

        self.lot_hint = QLabel("اختار المخزن اللي منه علشان تظهر اللوطات اللي فيه.")
        self.lot_hint.setObjectName("Hint")
        lay.addWidget(self.lot_hint)

        self.grid = table(["#", "اللوط", "الصنف", "اللون", "كيلو", "عدد", "سعر الكيلو"])
        lay.addWidget(self.grid, 1)

        foot = QHBoxLayout()
        self.btn_del = QPushButton("حذف السطر المحدد")
        self.btn_del.clicked.connect(self.del_line)
        foot.addWidget(self.btn_del)
        foot.addStretch(1)
        self.total_lbl = QLabel("إجمالي الكيلو: 0")
        self.total_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        foot.addWidget(self.total_lbl)
        self.btn_save = QPushButton("حفظ التحويل")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(self.btn_save)
        lay.addLayout(foot)

        hint = QLabel(
            "التحويل بيحافظ على اللوط وتكلفته. لو نقلت اللوط كله بياخد نفس رقمه، "
            "ولو نقلت جزء بس بيعمل لوط فرعي برقم الأصل + # بنفس اللون والتكلفة، "
            "والاتنين بيظهروا في الأرصدة كل واحد في مخزنه.")
        hint.setObjectName("Note")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        if not self.can_edit:
            for w in (self.btn_add, self.btn_save, self.btn_del):
                w.setEnabled(False)
        return page

    def load_lots(self):
        wid = self.from_wh.currentData()
        self.lots = returns.lots_in_warehouse(wid) if wid else []
        self.lot.blockSignals(True)
        self.lot.clear()
        for l in self.lots:
            self.lot.addItem(
                f"{l['lot_no']} — {l['product']}"
                f"{' / ' + l['color'] if l['color'] else ''} — متاح "
                f"{qty(l['kilos_available'])} كيلو، {l['count_available']} توب", l["id"])
        self.lot.blockSignals(False)
        if not wid:
            self.lot_hint.setText("اختار المخزن اللي منه علشان تظهر اللوطات اللي فيه.")
        elif not self.lots:
            self.lot_hint.setText("المخزن ده مفيهوش لوطات متاحة.")
        self.show_lot()

    def current_lot(self):
        lid = self.lot.currentData()
        return next((l for l in self.lots if l["id"] == lid), None)

    def show_lot(self):
        lot = self.current_lot()
        if lot:
            self.lot_hint.setText(
                f"اللوط {lot['lot_no']}: متاح {qty(lot['kilos_available'])} كيلو، "
                f"{lot['count_available']} توب، التكلفة {money(lot['cost_per_kg'])} ج.م/كيلو")

    def add_line(self):
        lot = self.current_lot()
        if not lot:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط")
            return
        k, c = self.kilos.value(), self.count.value()
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو")
            return
        if Decimal(str(k)) > Decimal(str(lot["kilos_available"])):
            QMessageBox.warning(
                self, "تنبيه",
                f"المتاح في اللوط {lot['lot_no']} هو {qty(lot['kilos_available'])} كيلو بس")
            return
        self.lines.append({
            "lot_id": lot["id"], "lot_no": lot["lot_no"],
            "product": lot["product"], "color": lot["color"] or "",
            "kilos": Decimal(str(k)), "count_tops": c,
            "cost_per_kg": dec(lot["cost_per_kg"]),
        })
        self.kilos.setValue(0)
        self.count.setValue(0)
        self.fill_lines()

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            self.lines.pop(row)
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        total = Decimal("0")
        for i, ln in enumerate(self.lines, 1):
            total += ln["kilos"]
            put_row(self.grid, i - 1, [i, ln["lot_no"], ln["product"],
                                       ln["color"] or "—", qty(ln["kilos"]),
                                       ln["count_tops"], money(ln["cost_per_kg"])])
        self.total_lbl.setText(f"إجمالي الكيلو: {qty(total)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = returns.create_warehouse_transfer(
                self.date.date().toPython(), self.from_wh.currentData(),
                self.to_wh.currentData(), self.serial.text().strip(), "", self.lines)
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(self, "تم الحفظ",
                                f"اتحفظ التحويل برقم آلي {res['sys_no']}.")
        offer_print(self, res, "warehouse")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.load_lots()
        self.history.refresh()

    def refresh(self):
        self.history.refresh()
        self.load_lots()


class DyeTransferScreen(QWidget):
    def __init__(self, session, title="تحويل بين المصابغ",
                 subtitle="نقل لوط خام من مصبغة لمصبغة قبل الاستلام"):
        super().__init__()
        self.session = session
        self.title, self.subtitle = title, subtitle
        self.can_edit = session.can_edit("transfer_dye")
        self.lines, self.lots = [], []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "تحويل جديد")

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الإذن", "التاريخ", "من مصبغة", "إلى مصبغة", "كيلو", "عدد",
             "الحالة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("dest", "dest", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("status", "status", lambda v, r: status_label(v))],
            ["اللوط", "الصنف", "اللون", "كيلو", "عدد"],
            [("lot", "lot_no", None), ("product", "product", None),
             ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v)],
            load_docs=returns.dye_transfer_docs,
            load_lines=returns.dye_transfer_lines,
            print_title=self.title, doc_table="dye_transfers")
        self.tabs.addTab(self.history, "التحويلات السابقة")
        self.history.refresh()

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        head = QLabel(self.title)
        head.setObjectName("PageTitle")
        lay.addWidget(head)
        sub = QLabel(self.subtitle)
        sub.setObjectName("Hint")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.date = date_edit()
        head.addWidget(QLabel("التاريخ"))
        head.addWidget(self.date)
        head.addWidget(QLabel("من مصبغة"))
        self.from_dh = SearchCombo()
        self.from_dh.setMinimumWidth(150)
        fill_combo(self.from_dh, erp.dyehouses_list(), lambda r: r["name"], keep_empty=True)
        self.from_dh.currentIndexChanged.connect(self.load_lots)
        head.addWidget(self.from_dh)
        head.addWidget(QLabel("إلى مصبغة"))
        self.to_dh = SearchCombo()
        self.to_dh.setMinimumWidth(150)
        fill_combo(self.to_dh, erp.dyehouses_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.to_dh)
        head.addWidget(QLabel("رقم الإذن"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(120)
        head.addWidget(self.serial)
        head.addStretch(1)
        lay.addLayout(head)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("اللوط"))
        self.lot = SearchCombo()
        self.lot.setMinimumWidth(150)
        self.lot.currentIndexChanged.connect(self.show_lot)
        line.addWidget(self.lot)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        self.kilos.setMinimumWidth(110)
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        self.btn_add = QPushButton("إضافة سطر")
        self.btn_add.setObjectName("Primary")
        self.btn_add.clicked.connect(self.add_line)
        line.addWidget(self.btn_add)
        line.addStretch(1)
        lay.addLayout(line)

        self.lot_hint = QLabel(
            "التحويل بين المصابغ للخام اللي لسه ما اتصبغش وما اتستلمش. تقدر تحوّل "
            "اللوط كله أو جزء منه: الجزء بيتحول لوط فرعي برقم الأصل + # عند المصبغة "
            "الجديدة، والباقي بيفضل مكانه. التكلفة ما بتتغيرش.")
        self.lot_hint.setObjectName("Note")
        self.lot_hint.setWordWrap(True)
        lay.addWidget(self.lot_hint)

        self.grid = table(["#", "اللوط", "الصنف", "اللون", "كيلو", "عدد"])
        lay.addWidget(self.grid, 1)

        foot = QHBoxLayout()
        self.btn_del = QPushButton("حذف السطر المحدد")
        self.btn_del.clicked.connect(self.del_line)
        foot.addWidget(self.btn_del)
        foot.addStretch(1)
        self.total_lbl = QLabel("إجمالي الكيلو: 0")
        self.total_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        foot.addWidget(self.total_lbl)
        self.btn_save = QPushButton("حفظ التحويل")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(self.btn_save)
        lay.addLayout(foot)

        if not self.can_edit:
            for w in (self.btn_add, self.btn_save, self.btn_del):
                w.setEnabled(False)
        return page

    def load_lots(self):
        did = self.from_dh.currentData()
        self.lots = returns.raw_lots_at_dyehouse(did) if did else []
        self.lot.blockSignals(True)
        self.lot.clear()
        for l in self.lots:
            self.lot.addItem(
                f"{l['lot_no']} — {l['product']}"
                f"{' / ' + l['color'] if l['color'] else ''} — "
                f"{qty(l['kilos'])} كيلو، {l['count_tops']} توب", l["id"])
        self.lot.blockSignals(False)
        if not did:
            self.lot_hint.setText("اختار المصبغة اللي منها علشان تظهر لوطاتها الخام.")
        elif not self.lots:
            self.lot_hint.setText("مفيش لوطات خام مستنية عند المصبغة دي.")
        self.show_lot()

    def current_lot(self):
        lid = self.lot.currentData()
        return next((l for l in self.lots if l["id"] == lid), None)

    def show_lot(self):
        """لما يختار لوط: الكيلو والعدد بيتفتحوا على اللي عند المصبغة، وهو يعدّل."""
        lot = self.current_lot()
        if not lot:
            return
        self.kilos.setValue(float(lot["kilos"]))
        self.count.setValue(int(lot["count_tops"]))
        self.lot_hint.setText(
            f"اللوط {lot['lot_no']}: عند المصبغة {qty(lot['kilos'])} كيلو، "
            f"{lot['count_tops']} توب — تقدر تحوّل الكل أو جزء.")

    def add_line(self):
        lot = self.current_lot()
        if not lot:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط")
            return
        k = Decimal(str(self.kilos.value()))
        c = int(self.count.value())
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو")
            return
        already = sum((x["kilos"] for x in self.lines if x["lot_id"] == lot["id"]),
                      Decimal("0"))
        left = Decimal(str(lot["kilos"])) - already
        if k > left:
            QMessageBox.warning(
                self, "تنبيه",
                f"المتاح في اللوط {lot['lot_no']} عند المصبغة {qty(left)} كيلو بس")
            return
        self.lines.append({
            "lot_id": lot["id"], "lot_no": lot["lot_no"], "product": lot["product"],
            "color": lot["color"] or "", "kilos": k, "count_tops": c,
        })
        self.kilos.setValue(0)
        self.count.setValue(0)
        self.fill_lines()

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            self.lines.pop(row)
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        total = Decimal("0")
        for i, ln in enumerate(self.lines, 1):
            total += ln["kilos"]
            put_row(self.grid, i - 1, [i, ln["lot_no"], ln["product"],
                                       ln["color"] or "—", qty(ln["kilos"]),
                                       ln["count_tops"]])
        self.total_lbl.setText(f"إجمالي الكيلو: {qty(total)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = returns.create_dye_transfer(
                self.date.date().toPython(), self.from_dh.currentData(),
                self.to_dh.currentData(), self.serial.text().strip(), "", self.lines)
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(self, "تم الحفظ",
                                f"اتحفظ تحويل المصبغة برقم آلي {res['sys_no']}.")
        offer_print(self, res, "dyehouse")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.kilos.setValue(0)
        self.count.setValue(0)
        self.load_lots()
        self.history.refresh()

    def refresh(self):
        self.history.refresh()
        self.load_lots()


def offer_print(screen, res, kind):
    """سؤال «عايز تطبع؟» بعد حفظ التحويل (A4)."""
    if kind == "warehouse":
        title = "تحويل بين المخازن"
        move = [("من مخزن", screen.from_wh.currentText()),
                ("إلى مخزن", screen.to_wh.currentText())]
    else:
        title = "تحويل بين المصابغ"
        move = [("من مصبغة", screen.from_dh.currentText()),
                ("إلى مصبغة", screen.to_dh.currentText())]
    header = [("الرقم الآلي", res["sys_no"]),
              ("التاريخ", str(screen.date.date().toPython()))] + move
    rows = [[ln["product"], ln["lot_no"], ln["color"], qty(ln["kilos"]),
             ln["count_tops"]] for ln in screen.lines]
    kilos = sum((ln["kilos"] for ln in screen.lines), Decimal("0"))
    tops = sum((ln["count_tops"] for ln in screen.lines), 0)
    print_flow.after_save(screen, title, header,
                          ["الصنف", "اللوط", "اللون", "كيلو", "عدد"], rows,
                          ["الإجمالي", "", "", qty(kilos), tops])
