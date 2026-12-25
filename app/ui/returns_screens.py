"""شاشة 12 و 13 (مرتجع للمورد) وشاشة 14 (مرتجع من العميل)."""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)


from app.ui.flow import FlowLayout
from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp, returns
from app.services import sales as sales_svc
from app.ui import print_flow
from app.ui.doc_common import (HistoryPanel, code_field, date_edit, dec, fill_combo,
                               money, put_row, qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class SupplierReturnScreen(QWidget):
    """مرتجع للمورد: جاهز (13) أو خام (12)."""

    def __init__(self, kind, session):
        super().__init__()
        self.kind = kind
        self.session = session
        self.can_edit = session.can_edit("ret_supplier_ready" if kind == "ready"
                                         else "ret_supplier_raw")
        self.lines, self.lots = [], []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "مرتجع جديد")

        self.history = HistoryPanel(
            (["الرقم الآلي", "رقم الإذن", "التاريخ", "المورد", "المصبغة", "كيلو",
              "عدد", "القيمة"] if kind == "raw" else
             ["الرقم الآلي", "رقم الإذن", "التاريخ", "المورد", "المخزن", "كيلو",
              "عدد", "القيمة"]),
            ([("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
              ("doc_date", "doc_date", None), ("party", "party", None),
              ("dh", "dyehouse", lambda v, r: v or "—"),
              ("kilos", "kilos", lambda v, r: qty(v)),
              ("count", "count_tops", lambda v, r: v),
              ("total", "total", lambda v, r: money(v))] if kind == "raw" else
             [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
              ("doc_date", "doc_date", None), ("party", "party", None),
              ("wh", "warehouse", lambda v, r: v or "—"),
              ("kilos", "kilos", lambda v, r: qty(v)),
              ("count", "count_tops", lambda v, r: v),
              ("total", "total", lambda v, r: money(v))]),
            ["اللوط", "الصنف", "اللون", "كيلو", "عدد", "القيمة"],
            [("lot", "lot_no", None), ("product", "product", None),
             ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("total", "total", lambda v, r: money(v))],
            load_docs=lambda: returns.supplier_return_docs(kind),
            load_lines=returns.supplier_return_lines,
            print_title=("مرتجع مورد خام" if kind == "raw" else "مرتجع مورد جاهز"),
            doc_table="returns_supplier")
        self.tabs.addTab(self.history, "المرتجعات السابقة")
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
        head.addWidget(QLabel("المورد"))
        self.supplier = SearchCombo()
        self.supplier.setMinimumWidth(150)
        fill_combo(self.supplier, erp.suppliers_list(), lambda r: r["name"], keep_empty=True)
        self.supplier.currentIndexChanged.connect(self.on_supplier)
        head.addWidget(self.supplier)
        head.addWidget(QLabel("كود المورد"))
        self.supplier_code = code_field()
        head.addWidget(self.supplier_code)
        # الخام بيرجع من المصبغة اللي عنده، والجاهز بيخرج من مخزن
        self.dyehouse = None
        self.warehouse = None
        if self.kind == "raw":
            head.addWidget(QLabel("المصبغة اللي راجع منها"))
            self.dyehouse = SearchCombo()
            self.dyehouse.setMinimumWidth(150)
            fill_combo(self.dyehouse, [], lambda r: r["name"], keep_empty=True)
            self.dyehouse.currentIndexChanged.connect(self.load_lots)
            head.addWidget(self.dyehouse)
        else:
            head.addWidget(QLabel("المخزن اللي هتخرج منه"))
            self.warehouse = SearchCombo()
            self.warehouse.setMinimumWidth(150)
            fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                       keep_empty=True)
            self.warehouse.currentIndexChanged.connect(self.load_lots)
            head.addWidget(self.warehouse)
        head.addWidget(QLabel("رقم الإذن"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(130)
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
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("عدد"))
        self.count = count_spin()
        line.addWidget(self.count)
        # تكلفة الكيلو بتظهر في مرتجع الجاهز بس (الخام قيمته من تكلفة اللوط)
        self.price = None
        if self.kind == "ready":
            line.addWidget(QLabel("تكلفة الكيلو"))
            self.price = price_spin()
            self.price.setReadOnly(True)
            self.price.setEnabled(False)
            line.addWidget(self.price)
        self.btn_add = QPushButton("إضافة سطر")
        self.btn_add.setObjectName("Primary")
        self.btn_add.clicked.connect(self.add_line)
        line.addWidget(self.btn_add)
        line.addStretch(1)
        lay.addLayout(line)

        self.lot_hint = QLabel("اختار المورد الأول علشان تظهر لوطاته.")
        self.lot_hint.setObjectName("Hint")
        lay.addWidget(self.lot_hint)

        heads = ["#", "اللوط", "الصنف", "اللون", "كيلو", "عدد"]
        if self.kind == "ready":
            heads.append("تكلفة الكيلو")
        heads.append("القيمة")
        self.grid = table(heads)
        lay.addWidget(self.grid, 1)

        foot = FlowLayout()
        self.btn_del = QPushButton("حذف السطر المحدد")
        self.btn_del.clicked.connect(self.del_line)
        foot.addWidget(self.btn_del)
        foot.addStretch(1)
        self.total_lbl = QLabel("قيمة المرتجع: 0.00 ج.م")
        self.total_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        foot.addWidget(self.total_lbl)
        self.btn_save = QPushButton("حفظ المرتجع")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(self.btn_save)
        lay.addLayout(foot)

        hint = QLabel(
            "المرتجع بيتقيّم بتكلفة اللوط نفسه، وما ينفعش يزيد عن المتاح في المخزن "
            "اللي اخترته. اللوط بيفضل هو هو بنفس رقمه، والخصم بيتسجل على رصيده في "
            "المخزن ده، ولو اللوط ليه رصيد في مخزن تاني الرصيد ده ما بيتغيرش."
            if self.kind == "ready" else
            "المرتجع الخام بيخرج من الكمية اللي لسه عند المصبغة (مش من المخزن)، "
            "وبتقلل اللي ينفع تستلمه بعد كده. التقييم بتكلفة الخام في اللوط.")
        hint.setObjectName("Note")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        if not self.can_edit:
            for w in (self.btn_add, self.btn_save, self.btn_del):
                w.setEnabled(False)
        return page

    def on_supplier(self):
        sid = self.supplier.currentData()
        self.supplier_code.setText(str(sid) if sid else "")
        if self.dyehouse is not None:
            self.load_dyehouses(sid)
        self.load_lots()

    def load_dyehouses(self, supplier_id):
        rows = returns.dyehouses_with_lots(supplier_id) if supplier_id else []
        self.dyehouse.blockSignals(True)
        self.dyehouse.clear()
        fill_combo(self.dyehouse, rows, lambda r: r["name"], keep_empty=True)
        self.dyehouse.blockSignals(False)

    def place_id(self):
        if self.kind == "raw":
            return self.dyehouse.currentData() if self.dyehouse is not None else None
        return self.warehouse.currentData() if self.warehouse is not None else None

    def load_lots(self):
        sid = self.supplier.currentData()
        place = self.place_id()
        if sid and not place:
            self.lots = []
        else:
            self.lots = (returns.lots_for_supplier_return(self.kind, sid, place)
                         if sid else [])
        self.lot.blockSignals(True)
        self.lot.clear()
        for l in self.lots:
            if self.kind == "ready":
                avail_k = erp.D(l["kilos_available"])
                label = (f"{l['lot_no']} — {l['product']}"
                         f"{' / ' + l['color'] if l['color'] else ''} — متاح في "
                         f"المخزن ده {qty(avail_k)} كيلو، {l['count_available']} توب")
            else:
                label = (f"{l['lot_no']} — {l['product']}"
                         f"{' / ' + l['color'] if l['color'] else ''} — عند المصبغة "
                         f"{qty(l['sent_kilos'])} كيلو، {l['sent_count']} توب")
            self.lot.addItem(label, l["id"])
        self.lot.blockSignals(False)
        if not sid:
            self.lot_hint.setText("اختار المورد الأول علشان تظهر لوطاته.")
        elif self.kind == "raw" and not place:
            self.lot_hint.setText("اختار المصبغة الأول علشان تظهر اللوطات اللي عندها.")
        elif self.kind == "ready" and not place:
            self.lot_hint.setText("اختار المخزن الأول علشان تظهر اللوطات اللي فيه.")
        elif not self.lots:
            self.lot_hint.setText("مفيش لوطات ينفع ترجع منها للمورد ده.")
        self.show_lot()

    def current_lot(self):
        lid = self.lot.currentData()
        return next((l for l in self.lots if l["id"] == lid), None)

    def show_lot(self):
        lot = self.current_lot()
        if lot:
            if self.price is not None:
                self.price.setValue(float(lot["cost_per_kg"] or 0))
            avail = (f"متاح في المخزن ده {qty(lot['kilos_available'])} كيلو، "
                     f"{lot['count_available']} توب"
                     if self.kind == "ready" else
                     f"عند المصبغة {qty(lot['sent_kilos'])} كيلو، {lot['sent_count']} توب")
            if self.kind == "ready" and lot.get("lot_total") is not None:
                total = erp.D(lot["lot_total"])
                if total != erp.D(lot["kilos_available"]):
                    avail += (f" — وإجمالي اللوط كله {qty(total)} كيلو "
                              f"على كل المخازن")
            self.lot_hint.setText(
                f"اللوط {lot['lot_no']}: {avail}، تكلفة الكيلو {money(lot['cost_per_kg'])} ج.م")

    def add_line(self):
        lot = self.current_lot()
        if not lot:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط")
            return
        k, c = self.kilos.value(), self.count.value()
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو")
            return
        self.lines.append({
            "lot_id": lot["id"], "lot_no": lot["lot_no"],
            "product": lot["product"], "color": lot["color"] or "",
            "kilos": Decimal(str(k)), "count_tops": c,
            "price": dec(lot["cost_per_kg"]),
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
            line_total = dec(ln["kilos"]) * dec(ln["price"])
            total += line_total
            vals = [i, ln["lot_no"], ln["product"], ln["color"] or "—",
                    qty(ln["kilos"]), ln["count_tops"]]
            if self.kind == "ready":
                vals.append(money(ln["price"]))
            vals.append(money(line_total))
            put_row(self.grid, i - 1, vals)
        self.lbl = self.total_lbl
        self.total_lbl.setText(f"قيمة المرتجع: {money(total)} ج.م")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = returns.create_supplier_return(
                self.kind, self.date.date().toPython(), self.supplier.currentData(),
                self.serial.text().strip(), "", self.lines,
                dyehouse_id=(self.dyehouse.currentData()
                             if self.dyehouse is not None else None),
                warehouse_id=(self.warehouse.currentData()
                              if self.warehouse is not None else None))
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ المرتجع برقم آلي {res['sys_no']} بقيمة {money(res['total'])} ج.م.")
        offer_print(self, res, "supplier")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        if self.dyehouse is not None:
            self.load_dyehouses(self.supplier.currentData())
        self.load_lots()
        self.history.refresh()

    def refresh(self):
        self.history.refresh()
        self.load_lots()


class CustomerReturnScreen(QWidget):
    """مرتجع من العميل: بيرجع لنفس اللوط."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("ret_customer")
        self.lines, self.lots = [], []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "مرتجع جديد")

        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم الإذن", "التاريخ", "العميل", "المخزن", "المندوب",
             "كيلو", "عدد", "القيمة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("party", "party", None),
             ("wh", "warehouse", lambda v, r: v or "—"),
             ("rep", "rep", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("total", "total", lambda v, r: money(v))],
            ["اللوط", "الصنف", "اللون", "كيلو", "عدد", "السعر", "القيمة"],
            [("lot", "lot_no", None), ("product", "product", None),
             ("color", "color", lambda v, r: v or "—"),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("count", "count_tops", lambda v, r: v),
             ("price", "price", lambda v, r: money(v)),
             ("total", "total", lambda v, r: money(v))],
            load_docs=returns.customer_return_docs,
            load_lines=returns.customer_return_lines,
            print_title="مرتجع عميل", doc_table="returns_customer")
        self.tabs.addTab(self.history, "المرتجعات السابقة")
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
        head.addWidget(QLabel("العميل"))
        # العميل: تختار من القايمة أو تكتب اسم جديد — الجديد بيتسجل وقت الحفظ
        self.customer = SearchCombo(allow_new=True,
                                    placeholder="اختار أو اكتب اسم عميل جديد")
        self.customer.setMinimumWidth(150)
        fill_combo(self.customer, erp.customers_list(), lambda r: r["name"], keep_empty=True)
        self.customer.currentIndexChanged.connect(self.on_customer)
        self.customer.lineEdit().textEdited.connect(self.on_customer_typed)
        head.addWidget(self.customer)
        head.addWidget(QLabel("كود العميل"))
        self.customer_code = QLineEdit()
        self.customer_code.setMaximumWidth(90)
        self.customer_code.setPlaceholderText("الكود")
        head.addWidget(self.customer_code)
        # المرتجع بضاعة جاهزة بترجع لمخزن، فبيتختار المخزن اللي هتدخل فيه
        head.addWidget(QLabel("المخزن اللي هيرجع فيه"))
        self.warehouse = SearchCombo()
        self.warehouse.setMinimumWidth(150)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        self.warehouse.currentIndexChanged.connect(self.load_lots)
        head.addWidget(self.warehouse)
        head.addStretch(1)
        lay.addLayout(head)

        head2 = FlowLayout()
        head2.setSpacing(8)
        head2.addWidget(QLabel("المندوب"))
        self.rep = SearchCombo()
        self.rep.setMinimumWidth(150)
        fill_combo(self.rep, erp.reps_list(), lambda r: r["name"], keep_empty=True)
        head2.addWidget(self.rep)
        head2.addWidget(QLabel("رقم الإذن"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(150)
        head2.addWidget(self.serial)
        head2.addStretch(1)
        lay.addLayout(head2)

        line = FlowLayout()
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

        self.lot_hint = QLabel("اختار العميل الأول علشان تظهر اللوطات اللي اشتراها.")
        self.lot_hint.setObjectName("Hint")
        lay.addWidget(self.lot_hint)

        self.grid = table(["#", "اللوط", "الصنف", "اللون", "كيلو", "عدد",
                           "السعر", "القيمة"])
        lay.addWidget(self.grid, 1)

        foot = FlowLayout()
        self.btn_del = QPushButton("حذف السطر المحدد")
        self.btn_del.clicked.connect(self.del_line)
        foot.addWidget(self.btn_del)
        foot.addStretch(1)
        self.total_lbl = QLabel("قيمة المرتجع: 0.00 ج.م")
        self.total_lbl.setStyleSheet("font-size:15px; font-weight:700;")
        foot.addWidget(self.total_lbl)
        self.btn_save = QPushButton("حفظ المرتجع")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(self.btn_save)
        lay.addLayout(foot)

        hint = QLabel(
            "المرتجع بيرجع لنفس اللوط بنفس تكلفته، والكمية محدودة باللي اتباع من "
            "اللوط للعميل ده ناقص اللي رجع قبل كده. البضاعة بتتحسب في المخزن اللي "
            "تختاره حتى لو غير المخزن اللي اللوط خرج منه. السعر هو سعر الفاتورة "
            "اللي العميل اشترى بيها فعلًا — مش سعر اللوط الحالي — ومش بيتكتب هنا.")
        hint.setObjectName("Note")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        if not self.can_edit:
            for w in (self.btn_add, self.btn_save, self.btn_del):
                w.setEnabled(False)
        return page

    def on_customer(self):
        cid = self.customer.currentData()
        self.customer_code.setText(str(cid) if cid else "")
        self.load_lots()

    def load_lots(self):
        cid = self.customer.currentData()
        # المخزن ما بيقصرش القايمة: العميل ممكن يرجع في أي مخزن
        self.lots = returns.lots_for_customer_return(cid) if cid else []
        self.lot.blockSignals(True)
        self.lot.clear()
        for l in self.lots:
            where = (f" — اللوط دلوقتي في {l['warehouse']}" if l["warehouse"] else "")
            self.lot.addItem(
                f"{l['lot_no']} — {l['product']}"
                f"{' / ' + l['color'] if l['color'] else ''} — ينفع يرجع "
                f"{qty(l['left_kilos'])} كيلو، {l['left_count']} توب{where}", l["id"])
        self.lot.blockSignals(False)
        if not cid:
            self.lot_hint.setText("اختار العميل الأول علشان تظهر اللوطات اللي اشتراها.")
        elif not self.lots:
            self.lot_hint.setText("مفيش لوطات لسه ينفع ترجع من العميل ده.")
        self.show_lot()

    def current_lot(self):
        lid = self.lot.currentData()
        return next((l for l in self.lots if l["id"] == lid), None)

    def show_lot(self):
        lot = self.current_lot()
        if not lot:
            return
        wh = self.warehouse.currentData()
        wh_name = self.warehouse.currentText() if wh else ""
        where = (f"اللوط دلوقتي في {lot['warehouse']}" if lot["warehouse"] else "")
        landing = (f"وهيترجع في {wh_name}" if wh else
                   "واختار المخزن اللي هيرجع فيه")
        self.lot_hint.setText(
            f"اللوط {lot['lot_no']}: الباقي للرجوع {qty(lot['left_kilos'])} كيلو، "
            f"{lot['left_count']} توب، سعر اللوط "
            f"{money(lot.get('last_sale_price') or lot.get('sale_price') or lot.get('cost_per_kg')) if (lot.get('last_sale_price') or lot.get('sale_price') or lot.get('cost_per_kg')) else '— لسه ما اتحددش سعر بيعه'} ج.م/كيلو "
            f"— {where}، {landing}")

    def add_line(self):
        lot = self.current_lot()
        if not lot:
            QMessageBox.warning(self, "تنبيه", "اختار اللوط")
            return
        k, c = self.kilos.value(), self.count.value()
        if k <= 0:
            QMessageBox.warning(self, "تنبيه", "اكتب الكيلو")
            return
        # سعر المرتجع = سعر آخر فاتورة بيع للعميل على اللوط ده (قرار 25 ديسمبر)
        lot_price = (lot.get("last_sale_price") or lot.get("sale_price")
                     or lot.get("cost_per_kg"))
        if not lot_price or Decimal(str(lot_price)) <= 0:
            QMessageBox.warning(
                self, "تنبيه",
                f"اللوط {lot['lot_no']} لسه ما اتحددش سعر بيعه. سعّره من شاشة "
                f"{sales_svc.pricing_screen_for(lot)} الأول، وبعد كده اعمله مرتجع.")
            return
        self.lines.append({
            "lot_id": lot["id"], "lot_no": lot["lot_no"],
            "product": lot["product"], "color": lot["color"] or "",
            "kilos": Decimal(str(k)), "count_tops": c,
            "price": Decimal(str(lot_price)),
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
            line_total = dec(ln["kilos"]) * dec(ln["price"])
            total += line_total
            put_row(self.grid, i - 1, [i, ln["lot_no"], ln["product"], ln["color"] or "—",
                                       qty(ln["kilos"]), ln["count_tops"],
                                       money(line_total)])
        self.total_lbl.setText(f"قيمة المرتجع: {money(total)} ج.م")

    def on_customer_typed(self, text):
        """اسم جديد مش من القايمة: كود العميل يتفضّى علشان يكتب كود العميل الجديد."""
        text = (text or "").strip()
        found = any(self.customer.itemText(i).strip() == text
                    for i in range(self.customer.count()))
        if not found:
            self.customer_code.clear()

    def resolve_customer(self):
        """كود العميل اللي المرتجع هيتحفظ عليه (الجديد بيتسجل وقت الحفظ)."""
        try:
            cid = returns.resolve_return_customer(
                self.customer.currentData(), self.customer.currentText(),
                self.customer_code.text())
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return None
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return None
        if self.customer.currentData() != cid:
            fill_combo(self.customer, erp.customers_list(), lambda r: r["name"],
                       keep_empty=True)
            idx = self.customer.findData(cid)
            if idx >= 0:
                self.customer.setCurrentIndex(idx)
            self.customer_code.setText(str(cid))
        return cid

    def save(self):
        if not self.can_edit:
            return
        cid = self.resolve_customer()
        if cid is None:
            return
        try:
            res = returns.create_customer_return(
                self.date.date().toPython(), cid,
                self.rep.currentData(), self.serial.text().strip(), "", self.lines,
                warehouse_id=self.warehouse.currentData())
        except erp.BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتحفظ مرتجع العميل برقم آلي {res['sys_no']} بقيمة {money(res['total'])} ج.م.")
        offer_print(self, res, "customer")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.load_lots()
        self.history.refresh()

    def refresh(self):
        self.history.refresh()
        self.load_lots()


def offer_print(screen, res, kind):
    """سؤال «عايز تطبع؟» بعد حفظ المرتجع (A4)."""
    if kind == "supplier":
        title = "مرتجع مورد"
        party = ("المورد", screen.supplier.currentText())
        if getattr(screen, "dyehouse", None) is not None:
            party = (party[0] + " / المصبغة",
                     party[1] + " / " + screen.dyehouse.currentText())
    else:
        title = "مرتجع عميل"
        party = ("العميل", screen.customer.currentText())
    header = [("الرقم الآلي", res["sys_no"]),
              ("التاريخ", str(screen.date.date().toPython())),
              party,
              ("المخزن", (screen.warehouse.currentText()
                          if getattr(screen, "warehouse", None) is not None else "—"))]
    rows = [[ln["product"], ln["lot_no"], ln["color"], qty(ln["kilos"]),
             ln["count_tops"], money(ln["price"])] for ln in screen.lines]
    print_flow.after_save(screen, title, header,
                          ["الصنف", "اللوط", "اللون", "كيلو", "عدد", "السعر"], rows,
                          ["الإجمالي", "", "", "", "", money(res["total"])])
