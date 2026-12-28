"""شاشة 10: استلام من المصبغة."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)


from app.ui.flow import FlowLayout
from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp
from app.services import dye
from app.services import codes as codes_svc
from app.ui import print_flow
from app.ui.doc_common import (HistoryPanel, date_edit, dec, fill_combo, money,
                               put_row, qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class DyeReceiptScreen(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("dye_receipt")
        self.lines = []
        self.lots = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "استلام جديد")

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الإذن", "التاريخ", "المصبغة", "المخزن",
             "كيلو خام", "كيلو نهائي", "عدد", "التكلفة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("dest", "dest", None), ("raw", "raw_kilos", lambda v, r: qty(v)),
             ("fin", "finished_kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("total", "total", lambda v, r: money(v))],
            ["اللوط", "الصنف", "اللون", "خام", "نهائي", "عدد", "صباغة/كيلو",
             "تعبئة/توب", "التكلفة", "سعر الكيلو بعد الهدر"],
            [("lot", "lot_no", None), ("product", "product", None),
             ("color", "color", lambda v, r: v or "—"),
             ("raw", "raw_kilos", lambda v, r: qty(v)),
             ("fin", "finished_kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("dye", "dye_price", lambda v, r: money(v)),
             ("pack", "pack_price", lambda v, r: money(v)),
             ("total", "total_cost", lambda v, r: money(v)),
             ("cpk", "cost_per_kg", lambda v, r: money(v))],
            load_docs=erp.dye_docs,
            load_lines=erp.dye_lines,
            print_title="إذن استلام من المصبغة", doc_table="dye_receipts")
        self.tabs.addTab(self.history, "الإذون السابقة")
        self.history.refresh()

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        head = FlowLayout()
        head.setSpacing(8)
        self.date = date_edit()
        head.addWidget(QLabel("التاريخ"))
        head.addWidget(self.date)

        head.addWidget(QLabel("المصبغة"))
        self.dyehouse = SearchCombo()
        self.dyehouse.setMinimumWidth(150)
        fill_combo(self.dyehouse, erp.dyehouses_list(), lambda r: r["name"], keep_empty=True)
        self.dyehouse.currentIndexChanged.connect(self.on_dyehouse)
        head.addWidget(self.dyehouse)

        head.addWidget(QLabel("المخزن"))
        self.warehouse = SearchCombo()
        self.warehouse.setMinimumWidth(150)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.warehouse)

        head.addWidget(QLabel("الاستلام على"))
        self.basis = SearchCombo()
        self.basis.addItem("الجاهز (بعد الصباغة)", "ready")
        self.basis.addItem("الخام (قبل الصباغة)", "raw")
        self.basis.currentIndexChanged.connect(self.on_basis)
        head.addWidget(self.basis)

        head.addWidget(QLabel("رقم الإذن"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(140)
        head.addWidget(self.serial)
        head.addStretch(1)
        lay.addLayout(head)

        line = FlowLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("اللوط"))
        self.lot = SearchCombo()
        self.lot.setMinimumWidth(150)
        self.lot.currentIndexChanged.connect(self.show_lot)
        line.addWidget(self.lot)
        line.addWidget(QLabel("اللون بعد الصباغة"))
        self.new_color = SearchCombo()
        self.new_color.setMinimumWidth(120)
        fill_combo(self.new_color, codes_svc.active("colors"),
                   lambda r: r["name"], keep_empty=True)
        line.addWidget(self.new_color)
        line.addWidget(QLabel("كيلو خام"))
        self.raw = kilos_spin()
        self.raw.editingFinished.connect(self.on_raw_changed)
        line.addWidget(self.raw)
        line.addWidget(QLabel("كيلو نهائي"))
        self.fin = kilos_spin()
        line.addWidget(self.fin)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        line.addStretch(1)
        lay.addLayout(line)

        line2 = FlowLayout()
        line2.setSpacing(8)
        line2.addWidget(QLabel("صباغة/كيلو"))
        self.dye_price = price_spin()
        line2.addWidget(self.dye_price)
        line2.addWidget(QLabel("تعبئة/توب"))
        self.pack_price = price_spin()
        line2.addWidget(self.pack_price)
        self.btn_add = QPushButton("إضافة سطر")
        self.btn_add.setObjectName("Primary")
        self.btn_add.clicked.connect(self.add_line)
        line2.addWidget(self.btn_add)
        line2.addStretch(1)
        lay.addLayout(line2)

        self.lot_hint = QLabel("اختار المصبغة الأول علشان تظهر اللوطات اللي عندها.")
        self.lot_hint.setObjectName("Hint")
        lay.addWidget(self.lot_hint)

        self.grid = table(["#", "اللوط", "الصنف", "اللون", "خام", "نهائي", "عدد",
                           "صباغة/كيلو", "تعبئة/توب", "التكلفة", "سعر الكيلو"])
        lay.addWidget(self.grid, 1)

        foot = FlowLayout()
        self.btn_del = QPushButton("حذف السطر المحدد")
        self.btn_del.clicked.connect(self.del_line)
        foot.addWidget(self.btn_del)
        foot.addStretch(1)
        self.total_lbl = QLabel("إجمالي تكلفة الاستلام: 0.00 ج.م")
        self.total_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        foot.addWidget(self.total_lbl)
        self.btn_save = QPushButton("حفظ الإذن")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(self.btn_save)
        lay.addLayout(foot)

        hint = QLabel(
            "التكلفة بعد الهدر = (تكلفة الخام كله + الصباغة + التعبئة) ÷ الكيلو النهائي. "
            "الصباغة = الكيلو الجاهز أو الخام حسب أساس المصبغة × سعر الصباغة، والتعبئة = العدد × سعر التوب. "
            "الكيلو الخام ما ينفعش يزيد عن اللي اتبعت للمصبغة.")
        hint.setObjectName("Note")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        if not self.can_edit:
            for w in (self.btn_add, self.btn_save, self.btn_del):
                w.setEnabled(False)
        return page

    def on_dyehouse(self):
        """أساس الأجر بييجي من المصبغة المختارة — ويتغيّر لو المستخدم عدّله."""
        did = self.dyehouse.currentData()
        if did:
            b = dye.dyehouse_basis(did)
            idx = self.basis.findData(b)
            if idx >= 0:
                self.basis.blockSignals(True)
                self.basis.setCurrentIndex(idx)
                self.basis.blockSignals(False)
                self.on_basis()
        self.load_lots()

    def on_basis(self):
        """على الخام: الكيلو النهائي بيتساوى بالخام افتراضيًا — والخانة بتفضل مفتوحة.

        العميل جرّب يدوس على «كيلو نهائي» وهو مختار «الخام» فمالقاهاش بتفتح،
        فبقينا نسيبها مفتوحة على الحالتين. لو كتب كيلو نهائي أقل من الخام،
        البرنامج بيحسب الهالك زي حالة «الجاهز» بدل ما يتجاهل اللي كتبه.
        """
        if self.basis.currentData() == "raw":
            self.fin.setValue(self.raw.value())
            self.lot_hint.setText(
                "استلام على الخام: الكيلو النهائي = الكيلو الخام افتراضيًا. "
                "لو عندك كيلو نهائي أقل بعد الصباغة اكتبه هنا والبرنامج "
                "بيحسب الهالك.")
        else:
            self.lot_hint.setText("استلام على الجاهز: اكتب الكيلو النهائي بعد "
                                  "الصباغة، والتكلفة بتتوزع عليه.")

    def on_raw_changed(self):
        """على «الخام»: الكيلو النهائي بيتساوى بالخام طول ما المستخدم ما كتبش رقم."""
        if self.basis.currentData() == "raw" and self.fin.value() == 0:
            self.fin.setValue(self.raw.value())

    def load_lots(self):
        did = self.dyehouse.currentData()
        self.lots = erp.raw_lots_for_dyehouse(did) if did else []
        self.lot.blockSignals(True)
        self.lot.clear()
        for l in self.lots:
            label = (f"{l['lot_no']} — {l['product']}"
                     f"{' / ' + l['color'] if l['color'] else ''}"
                     f" — اتبعت {qty(l['kilos'])} كيلو، {l['count_tops']} توب")
            self.lot.addItem(label, l["id"])
        self.lot.blockSignals(False)
        if not did:
            self.lot_hint.setText("اختار المصبغة الأول علشان تظهر اللوطات اللي عندها.")
        elif not self.lots:
            self.lot_hint.setText("مفيش لوطات خام مستنية عند المصبغة دي.")
        else:
            self.lot_hint.setText(f"عند المصبغة {len(self.lots)} لوط مستني استلام.")
        self.show_lot()

    def current_lot(self):
        lid = self.lot.currentData()
        return next((l for l in self.lots if l["id"] == lid), None)

    def show_lot(self):
        lot = self.current_lot()
        if lot:
            self.lot_hint.setText(
                f"اللوط {lot['lot_no']}: اتبعت {qty(lot['kilos'])} كيلو، "
                f"{lot['count_tops']} توب، سعر الخام {money(lot['cost_per_kg'])} ج.م/كيلو")

    def add_line(self):
        lot = self.current_lot()
        if not lot:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط")
            return
        raw = self.raw.value()
        # الخانة مفتوحة على الحالتين — بناخد اللي مكتوب فيها زي ما هو،
        # ولو سايبها فاضية على «الخام» بنعتبرها مساوية للخام
        fin = self.fin.value()
        if fin == 0 and self.basis.currentData() == "raw":
            fin = raw
        count = self.count.value()
        if raw <= 0 or fin <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو الخام والكيلو النهائي")
            return
        if Decimal(str(raw)) > Decimal(str(lot["kilos"])):
            QMessageBox.warning(
                self, "تنبيه",
                f"الكيلو الخام أكبر من اللي اتبعت للمصبغة ({qty(lot['kilos'])} كيلو)")
            return
        color_id = self.new_color.currentData()
        self.lines.append({
            "lot_id": lot["id"], "lot_no": lot["lot_no"],
            "product": lot["product"],
            "color_id": color_id,
            "color": (self.new_color.currentText() if color_id
                      else (lot["color"] or "")),
            "raw_kilos": Decimal(str(raw)), "finished_kilos": Decimal(str(fin)),
            "count_tops": count,
            # صفر = لسه ما اتحددش: الأجور بتتدخل بعدين من قايمة التسعير
            "dye_price": (None if self.dye_price.value() == 0
                          else Decimal(str(self.dye_price.value()))),
            "pack_price": (None if self.pack_price.value() == 0
                           else Decimal(str(self.pack_price.value()))),
            "lot_kilos": Decimal(str(lot["kilos"])),
            "lot_cpk": dec(lot["cost_per_kg"]),
        })
        # لو كتب كيلو نهائي أقل من الخام، الإذن هيتحسب استلام على الجاهز —
        # بنخلي الاختيار يبان مطابق لللي هيتحفظ
        if self.basis.currentData() == "raw" and fin != raw:
            self.basis.blockSignals(True)
            self.basis.setCurrentIndex(self.basis.findData("ready"))
            self.basis.blockSignals(False)
            self.lot_hint.setText(
                "الكيلو النهائي أقل من الخام — الإذن هيتحسب استلام على الجاهز "
                "(فيه هالك في الصباغة).")
        self.raw.setValue(0)
        self.fin.setValue(0)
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
            # نفس حساب الحفظ: تكلفة الخام كله + الصباغة + التعبئة
            raw_cost = ln["raw_kilos"] * ln["lot_cpk"]
            dye_cost = ln["raw_kilos"] * dec(ln["dye_price"])
            pack_cost = Decimal(ln["count_tops"]) * dec(ln["pack_price"])
            line_total = raw_cost + dye_cost + pack_cost
            total += line_total
            cpk = (line_total / ln["finished_kilos"]) if ln["finished_kilos"] else Decimal(0)
            put_row(self.grid, i - 1,
                    [i, ln["lot_no"], ln["product"], ln["color"] or "—",
                     qty(ln["raw_kilos"]), qty(ln["finished_kilos"]),
                     ln["count_tops"], money(ln["dye_price"]),
                     money(ln["pack_price"]), money(line_total), money(cpk)])
        self.total_lbl.setText(f"إجمالي تكلفة الاستلام: {money(total)} ج.م")

    def effective_basis(self):
        """«raw» بس لو كل السطور كيلوها النهائي = الخام؛ غير كده «ready»."""
        if self.basis.currentData() != "raw":
            return "ready"
        if any(ln["finished_kilos"] != ln["raw_kilos"] for ln in self.lines):
            return "ready"
        return "raw"

    def save(self):
        if not self.can_edit:
            return
        try:
            res = erp.create_dye_receipt(
                self.date.date().toPython(), self.dyehouse.currentData(),
                self.warehouse.currentData(), self.serial.text().strip(),
                "", self.lines, self.effective_basis())
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        msg = f"اتحفظ إذن الاستلام برقم آلي {res['sys_no']}."
        left = res.get("remainders") or []
        if left:
            msg += ("\n\nالباقي لسه عند المصبغة:\n" +
                    "\n".join(f"  لوط {r['lot_no']} — {qty(r['kilos'])} كيلو"
                              for r in left) +
                    "\nاللوط الفرعي ده بيظهر تاني في «استلام من المصبغة» لما ترجع "
                    "باقي الكمية.")
        QMessageBox.information(self, "تم الحفظ", msg)
        offer_print(self, res)
        self.lines = []
        self.fill_lines()
        self.new_color.setCurrentIndex(0)
        self.serial.clear()
        self.load_lots()
        self.history.refresh()

    def refresh(self):
        self.history.refresh()
        self.load_lots()


def offer_print(screen, res):
    """سؤال «عايز تطبع؟» بعد حفظ إذن الاستلام (A4)."""
    raw = sum((ln["raw_kilos"] for ln in screen.lines), Decimal("0"))
    fin = sum((ln["finished_kilos"] for ln in screen.lines), Decimal("0"))
    tops = sum((ln["count_tops"] for ln in screen.lines), 0)
    header = [("الرقم الآلي", res["sys_no"]),
              ("التاريخ", str(screen.date.date().toPython())),
              ("المصبغة", screen.dyehouse.currentText()),
              ("المخزن", screen.warehouse.currentText())]
    rows = [[ln["product"], ln["color"], qty(ln["raw_kilos"]),
             qty(ln["finished_kilos"]), ln["count_tops"]] for ln in screen.lines]
    print_flow.after_save(screen, "إذن استلام من المصبغة", header,
                          ["الصنف", "اللون", "كيلو خام", "كيلو جاهز", "عدد"], rows,
                          ["الإجمالي", "", qty(raw), qty(fin), tops])
