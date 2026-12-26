"""شاشة العينات (§5.2): العينة من لوط، بتتخصم كيلو/عدد، وتتسجل تكلفة عينات."""

from decimal import Decimal

from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)


from app.ui.flow import FlowLayout
from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp
from app.errors import BusinessError
from app.services import samples as samples_svc
from app.ui import print_flow
from app.ui.doc_common import (HistoryPanel, date_edit, dec, fill_combo, money,
                                status_label,
                               put_row, qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin


class SampleScreen(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.lines = []
        self.lots = []
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        head = FlowLayout()
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("المخزن اللي العينة هتخرج منه"))
        self.warehouse = SearchCombo()
        self.warehouse.setMinimumWidth(150)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"], keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.load_lots)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("العميل اللي واخد العينة (اختياري)"))
        self.customer = SearchCombo()
        self.customer.setMinimumWidth(150)
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.customer)
        head.addWidget(QLabel("رقم الإذن"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(110)
        head.addWidget(self.serial)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(150)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        line = FlowLayout()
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
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        self.lot_hint = QLabel("")
        self.lot_hint.setObjectName("Hint")
        lay.addWidget(self.lot_hint)

        self.grid = table(["#", "اللوط", "الصنف", "اللون", "كيلو", "عدد", "التكلفة"])
        lay.addWidget(self.grid, 1)

        tail = FlowLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0.00 ج.م")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ العينة")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        tail.addWidget(save)
        lay.addLayout(tail)

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الإذن", "التاريخ", "العميل", "المخزن", "كيلو", "عدد",
             "الحالة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("wh", "warehouse", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("status", "status", lambda v, r: status_label(v))],
            ["اللوط", "الصنف", "اللون", "كيلو", "عدد"],
            [("lot", "lot_no", None), ("product", "product", None),
             ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v)],
            load_docs=samples_svc.sample_docs,
            load_lines=samples_svc.sample_lines,
            print_title="إذن عينة", doc_table="samples")
        lay.addWidget(self.history, 1)
        self.history.refresh()

    # ---------- اللوط ----------
    def load_lots(self):
        wid = self.warehouse.currentData()
        self.lots = samples_svc.lots_for_sample(wid) if wid else []
        self.lot.clear()
        for l in self.lots:
            label = (f"{l['lot_no']} — {l['product']}"
                     f"{' / ' + l['color'] if l['color'] else ''}"
                     f" — متاح {qty(l['kilos_available'])} كيلو، "
                     f"{l['count_available']} توب")
            self.lot.addItem(label, l["id"])
        if not wid:
            self.lot_hint.setText("اختار المخزن الأول علشان تظهر اللوطات اللي فيه.")
        elif not self.lots:
            self.lot_hint.setText("مفيش لوطات متاحة في المخزن ده.")
        else:
            self.show_lot()

    def current_lot(self):
        lid = self.lot.currentData()
        return next((l for l in self.lots if l["id"] == lid), None)

    def show_lot(self):
        lot = self.current_lot()
        if lot:
            self.lot_hint.setText(
                f"المتاح في اللوط {lot['lot_no']}: {qty(lot['kilos_available'])} كيلو، "
                f"{lot['count_available']} توب، التكلفة {money(lot['cost_per_kg'])} ج.م/كيلو")

    def add_line(self):
        lot = self.current_lot()
        if lot is None:
            QMessageBox.warning(self, "تنبيه", "العينة لازم تطلع من لوط — اختار اللوط.")
            return
        k = self.kilos.value()
        c = int(self.count.value())
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو (بالجرام لو تحب).")
            return
        self.lines.append({"lot_id": lot["id"], "lot_no": lot["lot_no"],
                           "product": lot["product"], "color": lot["color"] or "",
                           "kilos": Decimal(str(k)), "count_tops": c,
                           "cost_per_kg": dec(lot["cost_per_kg"])})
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
            cost = ln["kilos"] * ln["cost_per_kg"]
            total += cost
            put_row(self.grid, i - 1, [i, ln["lot_no"], ln["product"],
                                       ln["color"] or "—", qty(ln["kilos"]),
                                       ln["count_tops"], money(cost)])
        self.total_lbl.setText(f"الإجمالي: {money(total)} ج.م")

    # ---------- الحفظ ----------
    def save(self):
        if not self.lines:
            QMessageBox.warning(self, "تنبيه", "ضيف سطر واحد على الأقل.")
            return
        try:
            res = samples_svc.create_sample(
                self.date.date().toPython(), self.customer.currentData(),
                self.warehouse.currentData(), self.serial.text().strip(),
                self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظت العينة برقم آلي {res['sys_no']} بتكلفة {money(res['cost'])} ج.م.")
        offer_print(self, res)
        self.lines = []
        self.fill_lines()
        self.load_lots()
        self.history.refresh()

    def refresh(self):
        self.history.refresh()


def offer_print(screen, res):
    """سؤال «عايز تطبع؟» بعد حفظ العينة (A4)."""
    header = [("الرقم الآلي", res["sys_no"]),
              ("التاريخ", str(screen.date.date().toPython())),
              ("العميل", screen.customer.currentText() or "—"),
              ("المخزن", screen.warehouse.currentText())]
    rows = [[ln["lot_no"], ln["product"], ln["color"] or "—", qty(ln["kilos"]),
             ln["count_tops"], money(ln["kilos"] * ln["cost_per_kg"])]
            for ln in screen.lines]
    print_flow.after_save(screen, "إذن عينة", header,
                          ["اللوط", "الصنف", "اللون", "كيلو", "عدد", "التكلفة"], rows,
                          ["الإجمالي", "", "", "", "", money(res["cost"])])
