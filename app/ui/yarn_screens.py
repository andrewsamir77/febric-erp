"""شاشات مخزن الخيوط (المواصفات الناقصة §3 — شاشات 19 إلى 22 + تقرير الرصيد).

19 تكويد الخيوط و20 شراء خيوط و21 صرف للتصنيع و22 مرتجع من التصنيع،
وتقرير رصيد الخيوط، وشاشة تسعير الخيوط للمحاسبة.
"""

from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTabWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from app import export
from app.errors import BusinessError
from app.services import yarn as yarn_svc
from app.ui.doc_common import (DecimalEdit, HistoryPanel, date_edit, fill_combo,
                               money, put_row, qty, table)
from app.ui.purchase_screen import count_spin, kilos_spin, price_spin


class YarnPurchaseScreen(QWidget):
    """شاشة 20 — شراء خيوط (وارد): المخزن بيسجل الكميات، والمحاسبة بتسعّر."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = session.can_edit("yarn_purchase")
        self.see_prices = bool(session.see_prices)
        self.lines = []

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(), "وارد جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "رقم المستند", "التاريخ", "المورد", "المخزن",
             "كيلو", "الكونات", "الإجمالي", "الحالة"],
            [("sys_no", "sys_no", None), ("serial", "serial", lambda v, r: v or "—"),
             ("doc_date", "doc_date", None), ("supplier", "supplier", None),
             ("warehouse", "warehouse", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("cones", "cones", lambda v, r: v),
             ("value", "value", lambda v, r: money(v)),
             ("priced", "priced", lambda v, r: "مسعّر" if v else "ناقص سعر")],
            ["النمرة", "كيلو", "كونات", "سعر الكيلو", "الإجمالي"],
            [("yarn", "yarn", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("cones", "cones", lambda v, r: v),
             ("price", "price", lambda v, r: money(v)),
             ("value", "value", lambda v, r: money(v))],
            load_docs=lambda: yarn_svc.purchase_docs(),
            load_lines=yarn_svc.purchase_lines)
        self.tabs.addTab(self.history, "الوارد السابق")
        self.history.refresh()

    def build_entry(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("المورد"))
        self.supplier = QComboBox()
        self.supplier.setMinimumWidth(210)
        from app import erp
        fill_combo(self.supplier, erp.suppliers_list(), lambda r: r["name"], keep_empty=True)
        head.addWidget(self.supplier)
        head.addWidget(QLabel("مخزن الخيوط"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(180)
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("رقم المستند"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(140)
        head.addWidget(self.serial)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(200)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("النمرة"))
        self.yarn = QComboBox()
        self.yarn.setMinimumWidth(260)
        fill_combo(self.yarn, yarn_svc.yarns(active_only=True), lambda r: r["name"],
                   keep_empty=True)
        line.addWidget(self.yarn)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("كونات"))
        self.cones = count_spin()
        line.addWidget(self.cones)
        if self.see_prices:
            line.addWidget(QLabel("سعر الكيلو"))
            self.price = price_spin()
            line.addWidget(self.price)
        else:
            self.price = None
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        hint = QLabel("لو مفيش صلاحية أسعار، السطر بيتحفظ بدون سعر والخيط مايدخلش "
                      "المخزن ولا يظهر في كشف المورد لحد ما المحاسبة تسعّره.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.grid = table(["#", "النمرة", "كيلو", "كونات", "سعر الكيلو", "الإجمالي"])
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0.00 ج.م")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ الوارد")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        return page

    # ---------- السطور ----------
    def yarn_name(self, yarn_id):
        for r in yarn_svc.yarns():
            if r["id"] == yarn_id:
                return r["name"]
        return ""

    def add_line(self):
        yarn_id = self.yarn.currentData()
        if not yarn_id:
            QMessageBox.warning(self, "تنبيه", "اختار النمرة الأول.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو لازم يكون أكبر من صفر.")
            return
        # سعر صفر أو فاضي = السطر محفوظ بدون سعر (بيدخل شاشة تسعير الخيوط)
        price = None
        if self.price is not None and self.price.value() > 0:
            price = self.price.value()
        self.lines.append({"yarn_id": yarn_id, "kilos": kilos,
                           "cones": self.cones.value(), "price": price})
        self.fill_lines()
        self.kilos.setValue(Decimal("0"))
        self.cones.setValue(0)
        if self.price is not None:
            self.price.setValue(Decimal("0"))

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            del self.lines[row]
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        total = Decimal("0")
        for i, ln in enumerate(self.lines):
            price = ln.get("price")
            value = (Decimal(str(ln["kilos"])) * Decimal(str(price))
                     if price not in (None, "") else None)
            if value is not None:
                total += value
            put_row(self.grid, i, [i + 1, self.yarn_name(ln["yarn_id"]),
                                   qty(ln["kilos"]), ln["cones"],
                                   money(price) if self.see_prices else "—",
                                   money(value) if self.see_prices else "—"])
        if self.see_prices and total > 0:
            self.total_lbl.setText(f"الإجمالي: {money(total)} ج.م")
        else:
            self.total_lbl.setText(f"عدد السطور: {len(self.lines)}")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = yarn_svc.create_purchase(
                self.date.date().toPython(), self.supplier.currentData(),
                self.warehouse.currentData(), self.serial.text().strip(),
                self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        msg = f"اتحفظ وارد الخيوط برقم آلي {res['sys_no']}."
        if not res["priced"]:
            msg += "\nالوارد بدون أسعار: الخيط مش في المخزن، والمحاسبة هتسعّره " \
                   "من شاشة تسعير الخيوط."
        QMessageBox.information(self, "تم الحفظ", msg)
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.history.refresh()


class YarnPricingScreen(QWidget):
    """تسعير الخيوط: وارد الخيوط اللي اتسجل بدون سعر — شغل المحاسبة."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_price = session.can("yarn_pricing", "add") and bool(session.see_prices)
        self.rows = []
        self.editors = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        cap = QLabel("تسعير الخيوط — وارد محفوظ بدون أسعار")
        cap.setObjectName("SectionTitle")
        lay.addWidget(cap)
        note = QLabel("أمين المخزن بيسجل الكميات، والسعر بيتحدد هنا. الخيط مايدخلش "
                      "المخزن ولا يظهر في كشف المورد إلا بعد التسعير.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        b = QPushButton("تحديث")
        b.clicked.connect(self.refresh)
        top.addWidget(b)
        top.addStretch(1)
        self.count_lbl = QLabel("")
        top.addWidget(self.count_lbl)
        lay.addLayout(top)

        self.docs = table(["الرقم الآلي", "رقم المستند", "التاريخ", "المورد",
                           "سطور ناقصة", "كل السطور"])
        self.docs.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.docs.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.docs.itemSelectionChanged.connect(self.load_lines)
        lay.addWidget(self.docs, 1)

        self.lines_lbl = QLabel("اختار مستند من القايمة.")
        self.lines_lbl.setStyleSheet("font-weight:700;")
        lay.addWidget(self.lines_lbl)
        self.lines = table(["النمرة", "كيلو", "كونات", "سعر الكيلو"])
        lay.addWidget(self.lines, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_save = QPushButton("ترحيل الأسعار")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setMinimumHeight(34)
        self.btn_save.clicked.connect(self.save)
        self.btn_save.setEnabled(self.can_price)
        btns.addWidget(self.btn_save)
        lay.addLayout(btns)
        if not self.can_price:
            note.setText(note.text() + "  (عندك صلاحية عرض بس على القايمة دي.)")
        self.refresh()

    def refresh(self):
        try:
            self.rows = yarn_svc.unpriced_docs()
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            self.rows = []
        self.docs.blockSignals(True)
        self.docs.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            put_row(self.docs, i, [r["sys_no"], r["serial"] or "—", r["doc_date"],
                                   r["supplier"], r["unpriced_lines"], r["lines"]],
                    doc_id=r["id"])
        self.docs.blockSignals(False)
        self.count_lbl.setText(f"مستندات ناقصة: {len(self.rows)}")
        self.lines.setRowCount(0)
        self.editors = []
        self.lines_lbl.setText("اختار مستند من القايمة.")

    def load_lines(self):
        row = self.docs.currentRow()
        self.editors = []
        if not (0 <= row < len(self.rows)):
            self.lines.setRowCount(0)
            return
        doc = self.rows[row]
        rows = yarn_svc.purchase_lines(doc["id"])
        self.lines.setRowCount(len(rows))
        self.lines_lbl.setText(f"سطور المستند {doc['sys_no']} — {doc['supplier']}")
        for i, ln in enumerate(rows):
            put_row(self.lines, i, [ln["yarn"], qty(ln["kilos"]), ln["cones"], ""])
            ed = price_spin()
            if ln["price"] is not None:
                ed.setValue(Decimal(str(ln["price"])))
            self.lines.setCellWidget(i, 3, ed)
            self.editors.append((ln["id"], ed))

    def save(self):
        row = self.docs.currentRow()
        if not (0 <= row < len(self.rows)):
            QMessageBox.warning(self, "تنبيه", "اختار المستند الأول.")
            return
        prices = {}
        for line_id, ed in self.editors:
            if ed.value() and ed.value() > 0:
                prices[line_id] = ed.value()
        if not prices:
            QMessageBox.warning(self, "تنبيه", "اكتب سعر لسطر واحد على الأقل.")
            return
        try:
            res = yarn_svc.set_prices(self.rows[row]["id"], prices)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        if res["unpriced"]:
            QMessageBox.information(
                self, "تم", f"اتحفظت الأسعار. فاضل {res['unpriced']} سطر بدون سعر، "
                            f"والخيط لسه ما دخلش المخزن.")
        else:
            QMessageBox.information(
                self, "تم", "اتسعّر الوارد كله ودخل مخزن الخيوط، "
                            f"والقيد اتسجل بمبلغ {money(res['total'])} ج.م.")
        self.refresh()


class YarnMoveScreen(QWidget):
    """شاشات 21 و22 — صرف خيوط للتصنيع ومرتجع من التصنيع (بدون قيد)."""

    TITLES = {"issue": ("صرف خيوط للتصنيع", "الخروج من مخزن الخيوط ودخول عهدة المصنع."),
              "return": ("مرتجع خيوط من التصنيع", "رجوع العهدة للمخزن بنفس الكلفة.")}

    def __init__(self, kind, session):
        super().__init__()
        self.kind = kind
        self.session = session
        self.key = "yarn_issue" if kind == "issue" else "yarn_return"
        self.can_edit = session.can_edit(self.key)
        self.lines = []
        title, subtitle = self.TITLES[kind]

        self.tabs = QTabWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.tabs)
        self.tabs.addTab(self.build_entry(title, subtitle),
                         "إذن جديد" if kind == "issue" else "مرتجع جديد")
        self.history = HistoryPanel(
            ["الرقم الآلي", "التاريخ", "جهة التصنيع", "المخزن", "كيلو", "كونات"],
            [("sys_no", "sys_no", None), ("doc_date", "doc_date", None),
             ("factory", "factory", None), ("warehouse", "warehouse", None),
             ("kilos", "kilos", lambda v, r: qty(v)),
             ("cones", "cones", lambda v, r: v)],
            ["النمرة", "كيلو", "كونات"],
            [("yarn", "yarn", None), ("kilos", "kilos", lambda v, r: qty(v)),
             ("cones", "cones", lambda v, r: v)],
            load_docs=lambda: yarn_svc.move_docs(kind),
            load_lines=yarn_svc.move_lines)
        self.tabs.addTab(self.history, "الحركات السابقة")
        self.history.refresh()

    def build_entry(self, title, subtitle):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        cap = QLabel(title + " — " + subtitle)
        cap.setObjectName("AppTagline")
        lay.addWidget(cap)

        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("التاريخ"))
        self.date = date_edit()
        head.addWidget(self.date)
        head.addWidget(QLabel("جهة التصنيع"))
        self.factory = QComboBox()
        self.factory.setMinimumWidth(240)
        fill_combo(self.factory, yarn_svc.factories(active_only=True, kind="weaving"),
                   lambda r: f"{r['name']}", keep_empty=True)
        head.addWidget(self.factory)
        head.addWidget(QLabel("مخزن الخيوط"))
        self.warehouse = QComboBox()
        self.warehouse.setMinimumWidth(180)
        from app import erp
        fill_combo(self.warehouse, erp.warehouses_list(), lambda r: r["name"],
                   keep_empty=True)
        head.addWidget(self.warehouse)
        head.addWidget(QLabel("رقم الإذن"))
        self.serial = QLineEdit()
        self.serial.setFixedWidth(120)
        head.addWidget(self.serial)
        head.addWidget(QLabel("ملاحظات"))
        self.notes = QLineEdit()
        self.notes.setMinimumWidth(220)
        head.addWidget(self.notes)
        head.addStretch(1)
        lay.addLayout(head)

        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(QLabel("النمرة"))
        self.yarn = QComboBox()
        self.yarn.setMinimumWidth(260)
        fill_combo(self.yarn, yarn_svc.yarns(active_only=True), lambda r: r["name"],
                   keep_empty=True)
        line.addWidget(self.yarn)
        line.addWidget(QLabel("كيلو"))
        self.kilos = kilos_spin()
        line.addWidget(self.kilos)
        line.addWidget(QLabel("كونات"))
        self.cones = count_spin()
        line.addWidget(self.cones)
        btn = QPushButton("إضافة سطر")
        btn.setObjectName("Primary")
        btn.clicked.connect(self.add_line)
        line.addWidget(btn)
        line.addStretch(1)
        lay.addLayout(line)

        note = QLabel("الحركة دي مخزنية بس — مفيش قيد محاسبي، زي التحويل بين المخازن. "
                      "الخيط مايتصرفش لجهتين في نفس الوقت.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        lay.addWidget(note)

        self.grid = table(["#", "النمرة", "كيلو", "كونات"])
        lay.addWidget(self.grid, 1)

        tail = QHBoxLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0 كيلو")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ الإذن" if self.kind == "issue" else "حفظ المرتجع")
        save.setObjectName("Primary")
        save.setMinimumHeight(34)
        save.clicked.connect(self.save)
        save.setEnabled(self.can_edit)
        tail.addWidget(save)
        lay.addLayout(tail)
        return page

    def yarn_name(self, yarn_id):
        for r in yarn_svc.yarns():
            if r["id"] == yarn_id:
                return r["name"]
        return ""

    def add_line(self):
        yarn_id = self.yarn.currentData()
        if not yarn_id:
            QMessageBox.warning(self, "تنبيه", "اختار النمرة الأول.")
            return
        kilos = self.kilos.value()
        if kilos <= 0:
            QMessageBox.warning(self, "تنبيه", "الكيلو لازم يكون أكبر من صفر.")
            return
        self.lines.append({"yarn_id": yarn_id, "kilos": kilos,
                           "cones": self.cones.value()})
        self.fill_lines()
        self.kilos.setValue(Decimal("0"))
        self.cones.setValue(0)

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            del self.lines[row]
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        total = Decimal("0")
        for i, ln in enumerate(self.lines):
            total += Decimal(str(ln["kilos"]))
            put_row(self.grid, i, [i + 1, self.yarn_name(ln["yarn_id"]),
                                   qty(ln["kilos"]), ln["cones"]])
        self.total_lbl.setText(f"الإجمالي: {qty(total)} كيلو")

    def save(self):
        if not self.can_edit:
            return
        try:
            res = yarn_svc.create_move(
                self.kind, self.date.date().toPython(), self.factory.currentData(),
                self.warehouse.currentData(), self.serial.text().strip(),
                self.notes.text().strip(), self.lines)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم الحفظ",
                               f"اتحفظ الإذن برقم آلي {res['sys_no']}.")
        self.lines = []
        self.fill_lines()
        self.serial.clear()
        self.notes.clear()
        self.history.refresh()


class YarnBalanceScreen(QWidget):
    """تقرير رصيد الخيوط: المخزن، عهدة جهات التصنيع، والقيمة، مع تصدير Excel."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.see_prices = bool(session.see_prices)
        self.rows = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        cap = QLabel("رصيد الخيوط")
        cap.setObjectName("SectionTitle")
        lay.addWidget(cap)
        note = QLabel("لكل نمرة: الرصيد في مخزن الخيوط، الرصيد عند جهات التصنيع، "
                      "ومتوسط التكلفة والقيمة.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        top = QHBoxLayout()
        b = QPushButton("تحديث")
        b.clicked.connect(self.refresh)
        top.addWidget(b)
        exp = QPushButton("تصدير Excel")
        exp.clicked.connect(self.export_excel)
        top.addWidget(exp)
        top.addStretch(1)
        self.total_lbl = QLabel("")
        self.total_lbl.setObjectName("SectionTitle")
        top.addWidget(self.total_lbl)
        lay.addLayout(top)

        headers = ["النمرة", "النوع", "كيلو المخزن", "كونات المخزن",
                   "كيلو العهدة", "كونات العهدة", "إجمالي الكيلو"]
        if self.see_prices:
            headers += ["متوسط التكلفة", "القيمة"]
        self.grid = table(headers)
        lay.addWidget(self.grid, 1)

        self.places = table(["النمرة", "المكان", "النوع", "كيلو", "كونات"])
        lay.addWidget(self.places, 1)
        self.refresh()

    def refresh(self):
        try:
            self.rows = yarn_svc.balances()
            places = yarn_svc.balances_by_place()
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            self.rows, places = [], []
        self.grid.setRowCount(len(self.rows))
        total_k = Decimal("0")
        total_value = Decimal("0")
        for i, r in enumerate(self.rows):
            vals = [r["name"], r["kind"] or "—", qty(r["warehouse_kilos"]),
                    r["warehouse_cones"], qty(r["factory_kilos"]),
                    r["factory_cones"], qty(r["total_kilos"])]
            if self.see_prices:
                vals += [money(r["avg_cost"]), money(r["value"])]
                total_value += Decimal(str(r["value"] or 0))
            put_row(self.grid, i, vals)
            total_k += Decimal(str(r["total_kilos"] or 0))
        self.total_lbl.setText(
            f"إجمالي الكيلو: {qty(total_k)}"
            + (f" — القيمة: {money(total_value)} ج.م" if self.see_prices else ""))
        self.places.setRowCount(len(places))
        for i, p in enumerate(places):
            put_row(self.places, i, [p["yarn"],
                                     p["place"] or "—",
                                     "مخزن" if p["place_type"] == "warehouse" else "عهدة",
                                     qty(p["kilos"]), p["cones"]])

    def export_excel(self):
        if not self.rows:
            QMessageBox.information(self, "تمام", "مفيش بيانات تتصدّر.")
            return None
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "رصيد الخيوط.xlsx",
                                              "Excel (*.xlsx)")
        if not path:
            return None
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        return self.write_excel(path)

    def write_excel(self, path):
        headers = ["النمرة", "النوع", "كيلو المخزن", "كونات المخزن", "كيلو العهدة",
                   "كونات العهدة", "إجمالي الكيلو"]
        if self.see_prices:
            headers += ["متوسط التكلفة", "القيمة"]
        rows, total_k, total_v = [], Decimal("0"), Decimal("0")
        for r in self.rows:
            row = [r["name"], r["kind"] or "", r["warehouse_kilos"],
                   r["warehouse_cones"], r["factory_kilos"], r["factory_cones"],
                   r["total_kilos"]]
            if self.see_prices:
                row += [r["avg_cost"], r["value"]]
                total_v += Decimal(str(r["value"] or 0))
            total_k += Decimal(str(r["total_kilos"] or 0))
            rows.append(row)
        totals = ["الإجمالي", "", "", "", "", "", total_k]
        if self.see_prices:
            totals += ["", total_v]
        export.write_sheet(path, headers, rows, title="رصيد الخيوط", totals=totals)
        QMessageBox.information(self, "تم", f"اتصدّر إلى {path}")
        return path
