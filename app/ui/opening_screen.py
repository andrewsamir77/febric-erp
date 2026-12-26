"""شاشة الأرصدة الافتتاحية (§5.3) وشاشة الاستيراد من Excel (§11)."""

import os
from decimal import Decimal

from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)


from app.ui.flow import FlowLayout
from app.ui.search_combo import SearchCombo
from app.ui.errors import show_error
from app import erp
from app.errors import BusinessError
from app.services import codes as codes_svc
from app.services import importer, opening
from app.services import opening as opening_svc  # noqa: F401
from app.ui.doc_common import (DecimalEdit, date_edit, fill_combo, money, put_row,
                               qty, table)


def _combo(rows):
    c = SearchCombo()
    c.setMinimumWidth(150)
    fill_combo(c, rows, lambda r: r["name"], keep_empty=True)
    return c


class OpeningTab(QWidget):
    """تبويب نوع واحد من الأرصدة الافتتاحية."""

    def __init__(self, kind, session):
        super().__init__()
        self.kind, self.session = kind, session
        self.lines = []
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        top = FlowLayout()
        top.addWidget(QLabel("تاريخ بدء التشغيل"))
        self.date = date_edit()
        top.addWidget(self.date)
        top.addStretch(1)
        lay.addLayout(top)

        row = FlowLayout()
        self.inputs = {}
        if kind in opening.LEGACY_STOCK_KINDS:
            row.addWidget(QLabel("رقم اللوط"))
            self.inputs["lot_no"] = QLineEdit()
            self.inputs["lot_no"].setFixedWidth(120)
            row.addWidget(self.inputs["lot_no"])
            row.addWidget(QLabel("الصنف"))
            self.inputs["product_id"] = _combo(erp.products_list())
            row.addWidget(self.inputs["product_id"])
            row.addWidget(QLabel("اللون"))
            self.inputs["color_id"] = _combo(erp.colors_list())
            if kind == "raw_stock":
                # الخام مالوش لون: بيتحدد بعد رجوعه من المصبغة
                self.inputs["color_id"].setEnabled(False)
            row.addWidget(self.inputs["color_id"])
            if kind != "raw_at_dyers":
                row.addWidget(QLabel("المخزن"))
                self.inputs["warehouse_id"] = _combo(erp.warehouses_list())
                row.addWidget(self.inputs["warehouse_id"])
            else:
                row.addWidget(QLabel("المصبغة"))
                self.inputs["dyehouse_id"] = _combo(erp.dyehouses_list())
                row.addWidget(self.inputs["dyehouse_id"])
                move = QPushButton("حوّل خام المخازن القديم للمصبغة دي")
                move.clicked.connect(self.move_raw)
                row.addWidget(move)
            row.addWidget(QLabel("كيلو"))
            self.inputs["kilos"] = DecimalEdit(places=3, width=110, label="الكيلو",
                                               example="100.000")
            row.addWidget(self.inputs["kilos"])
            row.addWidget(QLabel("عدد"))
            self.inputs["count_tops"] = DecimalEdit(places=0, width=80, label="العدد",
                                                    example="10")
            row.addWidget(self.inputs["count_tops"])
            row.addWidget(QLabel("تكلفة الكيلو"))
            self.inputs["cost_per_kg"] = DecimalEdit(places=2, width=110,
                                                     label="التكلفة", example="80.00")
            row.addWidget(self.inputs["cost_per_kg"])
        else:
            party = {"customers": "customers", "suppliers": "suppliers",
                     "dyehouses": "dyehouses", "partners": "partners",
                     "treasuries": "treasuries"}[kind]
            row.addWidget(QLabel("الطرف"))
            rows = (codes_svc.active(party) if party in
                    ("treasuries", "partners") else
                    {"customers": erp.customers_list, "suppliers": erp.suppliers_list,
                     "dyehouses": erp.dyehouses_list}[party]())
            self.inputs["ref_id"] = _combo(rows)
            row.addWidget(self.inputs["ref_id"])
            row.addWidget(QLabel("المبلغ"))
            self.inputs["amount"] = DecimalEdit(places=2, width=130, label="المبلغ",
                                                example="5000.00")
            row.addWidget(self.inputs["amount"])
        add = QPushButton("إضافة سطر")
        add.setObjectName("Primary")
        add.clicked.connect(self.add_line)
        row.addWidget(add)
        row.addStretch(1)
        lay.addLayout(row)

        if kind in opening.LEGACY_STOCK_KINDS:
            headers = (["اللوط", "الصنف", "اللون",
                        "المصبغة" if kind == "raw_at_dyers" else "المخزن",
                        "كيلو", "عدد", "تكلفة الكيلو", "القيمة"])
        else:
            headers = ["الطرف", "المبلغ"]
        self.grid = table(headers)
        lay.addWidget(self.grid, 1)

        tail = FlowLayout()
        rm = QPushButton("حذف السطر المحدد")
        rm.clicked.connect(self.del_line)
        tail.addWidget(rm)
        tail.addStretch(1)
        self.total_lbl = QLabel("الإجمالي: 0.00 ج.م")
        self.total_lbl.setObjectName("SectionTitle")
        tail.addWidget(self.total_lbl)
        save = QPushButton("حفظ الرصيد الافتتاحي")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        tail.addWidget(save)
        self.b_add = QPushButton("إضافة لوط منسي")
        self.b_add.setToolTip("لوط موجود في المخزن واتنسي وقت الرصيد الافتتاحي — "
                              "بيتسجل كمستند إضافي بقيده، والرصيد الأساسي ما بيتغيرش")
        self.b_add.clicked.connect(self.add_forgotten)
        self.b_add.setEnabled(kind in opening.STOCK_KINDS)
        tail.addWidget(self.b_add)
        self.b_cancel = QPushButton("إلغاء الرصيد الافتتاحي")
        self.b_cancel.setToolTip("إلغاء بعكس: القيد العكسي بيتسجل، والرصيد يفضل "
                                 "في السجل بحالة ملغي")
        self.b_cancel.clicked.connect(self.cancel_opening)
        self.b_cancel.setEnabled(False)
        tail.addWidget(self.b_cancel)
        lay.addLayout(tail)

        self.status = QLabel("")
        self.status.setObjectName("Hint")
        lay.addWidget(self.status)
        self.load_existing()

    # ---------- السطور ----------
    def _label(self, key):
        widget = self.inputs[key]
        if isinstance(widget, QComboBox):
            return widget.currentText() or "—"
        return None

    def move_raw(self):
        """الخام اللي اتسجل زمان في مخزن: بيتحول لمصبغة مختارة بدل ما يفضل معلق."""
        dh = self.inputs["dyehouse_id"].currentData()
        if not dh:
            QMessageBox.warning(self, "تنبيه", "اختار المصبغة الأول.")
            return
        rows = opening_svc.raw_in_warehouses()
        if not rows:
            QMessageBox.information(self, "تمام", "مفيش خام متسجل في مخزن.")
            return
        ans = QMessageBox.question(
            self, "تحويل خام المخازن",
            f"فيه {len(rows)} لوط خام في مخزن. هيتحولوا للمصبغة المختارة "
            "بنفس أرقامهم وتكلفتهم، ويبقوا خام عند المصبغة. نكمل؟")
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            res = opening_svc.move_raw_to_dyehouse(dh)
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(self, "تم", f"اتحول {res['moved']} لوط خام للمصبغة.")

    def add_line(self):
        if self.kind in ("ready_stock", "raw_at_dyers"):
            lot_no = self.inputs["lot_no"].text().strip()
            kilos = self.inputs["kilos"].value()
            cost = self.inputs["cost_per_kg"].value()
            if not lot_no:
                QMessageBox.warning(self, "تنبيه", "اكتب رقم اللوط.")
                return
            if kilos <= 0:
                QMessageBox.warning(self, "تنبيه", "اكتب الكيلو.")
                return
            line = {"lot_no": lot_no,
                    "product_id": self.inputs["product_id"].currentData(),
                    "color_id": (None if self.kind in ("raw_stock", "raw_at_dyers")
                                 else self.inputs["color_id"].currentData()),
                    "kilos": kilos,
                    "count_tops": int(self.inputs["count_tops"].value()),
                    "cost_per_kg": cost}
            if self.kind != "raw_at_dyers":
                line["warehouse_id"] = self.inputs["warehouse_id"].currentData()
            else:
                line["dyehouse_id"] = self.inputs["dyehouse_id"].currentData()
            line["_text"] = [lot_no, self._label("product_id"), self._label("color_id"),
                             self._label("dyehouse_id" if self.kind == "raw_at_dyers"
                                         else "warehouse_id"),
                             qty(kilos), int(line["count_tops"]), money(cost),
                             money(kilos * cost)]
            self.inputs["lot_no"].clear()
            self.inputs["kilos"].setValue(0)
            self.inputs["count_tops"].setValue(0)
        else:
            ref = self.inputs["ref_id"].currentData()
            amount = self.inputs["amount"].value()
            if not ref:
                QMessageBox.warning(self, "تنبيه", "اختار الطرف.")
                return
            if amount <= 0:
                QMessageBox.warning(self, "تنبيه", "اكتب المبلغ.")
                return
            line = {"ref_id": ref, "amount": amount,
                    "_text": [self._label("ref_id"), money(amount)]}
            self.inputs["amount"].setValue(0)
        self.lines.append(line)
        self.fill_lines()

    def del_line(self):
        row = self.grid.currentRow()
        if 0 <= row < len(self.lines):
            self.lines.pop(row)
            self.fill_lines()

    def fill_lines(self):
        self.grid.setRowCount(len(self.lines))
        total = Decimal("0")
        for i, ln in enumerate(self.lines):
            put_row(self.grid, i, ln["_text"])
            total += (ln["kilos"] * ln["cost_per_kg"]
                      if "cost_per_kg" in ln else Decimal(str(ln["amount"])))
        self.total_lbl.setText(f"الإجمالي: {money(total)} ج.م")

    # ---------- الحفظ والعرض ----------
    def save(self):
        if not self.lines:
            QMessageBox.warning(self, "تنبيه", "ضيف سطر واحد على الأقل.")
            return
        payload = [{k: v for k, v in ln.items() if not k.startswith("_")}
                   for ln in self.lines]
        try:
            res = opening.save_opening(self.kind, self.date.date().toPython(), payload,
                                       "رصيد افتتاحي")
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم الحفظ",
            f"اتسجل الرصيد الافتتاحي بإجمالي {money(res['total'])} ج.م.")
        self.lines = []
        self.fill_lines()
        self.load_existing()

    def cancel_opening(self):
        """إلغاء الرصيد الافتتاحي المسجل: عكس القيد، والمستند يفضل في السجل."""
        doc = opening.existing(self.kind)
        if not doc:
            QMessageBox.warning(self, "تنبيه", "مفيش رصيد افتتاحي مسجل للنوع ده.")
            return
        from app.services import documents
        if not documents.can("opening", "cancel"):
            QMessageBox.warning(self, "تنبيه",
                                "مش مسموح لك بإلغاء الرصيد الافتتاحي.")
            return
        if QMessageBox.question(
                self, "تأكيد الإلغاء",
                "الرصيد هيفضل في السجل بحالة «ملغي»، والقيد بتاعه هيتعكس. "
                "تحب تكمل؟") != QMessageBox.StandardButton.Yes:
            return
        reason, ok = QInputDialog.getText(self, "سبب الإلغاء", "اكتب سبب الإلغاء:")
        if not ok:
            return
        from app.ui.doc_common import closed_month_choice
        in_open_month, stop = closed_month_choice(self, doc.get("doc_date"))
        if stop:
            QMessageBox.warning(self, "تنبيه", stop)
            return
        try:
            documents.cancel_document("opening", doc["id"], reason,
                                      in_open_month=in_open_month)
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        QMessageBox.information(
            self, "تم",
            "الرصيد الافتتاحي اتلغى وأثره اتعكس." if not in_open_month else
            "الرصيد الافتتاحي اتلغى، والقيد العكسي اتسجل في أول شهر مفتوح.")
        self.load_existing()

    def add_forgotten(self):
        """لوط منسي: مستند افتتاحي إضافي بنفس قيد الافتتاحي."""
        if not self.lines:
            QMessageBox.warning(self, "تنبيه", "ضيف سطر اللوط المنسي الأول.")
            return
        payload = [{k: v for k, v in ln.items() if not k.startswith("_")}
                   for ln in self.lines]
        try:
            res = opening.add_forgotten_lots(
                self.kind, self.date.date().toPython(), payload, "لوط منسي")
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(
            self, "تم",
            f"اللوط المنسي اتسجل بإجمالي {money(res['total'])} ج.م في مستند "
            f"افتتاحي إضافي رقم {res['sys_no']}.")
        self.lines = []
        self.fill_lines()
        self.load_existing()

    def load_existing(self):
        doc = opening.existing(self.kind)
        rows = opening.opening_lines(self.kind)
        adds = opening.additions(self.kind) if self.kind in opening.STOCK_KINDS else []
        self.b_cancel.setEnabled(bool(doc) and doc.get("status") == "posted")
        if doc and doc.get("status") == "cancelled":
            self.status.setText(
                "الرصيد الافتتاحي للنوع ده ملغي — القيد بتاعه اتعكس واتسجل في "
                "سجل التدقيق. تقدر تسجّل رصيد جديد للنوع ده، أو تضيف لوط منسي.")
        elif doc:
            extra = (f" وفيه {len(adds)} مستند إضافة (لوط منسي)." if adds else "")
            self.status.setText(
                f"النوع ده مسجل ({len(rows)} سطر) — التعديل للأدمن بس، "
                f"وأرصدة المخزون مالهاش تعديل.{extra}")
        elif rows:
            self.status.setText(f"النوع ده فيه {len(rows)} سطر مسجل.")
        else:
            self.status.setText("لسه ما اتسجلش رصيد افتتاحي للنوع ده.")

    def refresh(self):
        self.load_existing()


class OpeningScreen(QWidget):
    """كل أنواع الأرصدة الافتتاحية في تبويبات."""

    def __init__(self, session):
        super().__init__()
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)
        self.pages = {}
        for kind, title in opening.KINDS.items():
            if kind == "raw_stock":
                # قرار العميل: الخام ما يدخلش مخزن — التبويب اتشال
                continue
            page = OpeningTab(kind, session)
            self.pages[kind] = page
            self.tabs.addTab(page, title)

    def refresh(self):
        for page in self.pages.values():
            page.refresh()


class ImportScreen(QWidget):
    """الاستيراد من Excel: قالب ← معاينة وفحص ← تأكيد."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.path = None
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        top = FlowLayout()
        top.addWidget(QLabel("نوع الاستيراد"))
        self.kind = SearchCombo()
        for key, label in importer.LABELS.items():
            self.kind.addItem(label, key)
        self.kind.setMinimumWidth(150)
        self.kind.currentIndexChanged.connect(self.reset)
        top.addWidget(self.kind)
        tpl = QPushButton("تنزيل القالب")
        tpl.clicked.connect(self.download_template)
        top.addWidget(tpl)
        top.addWidget(QLabel("تاريخ الأرصدة (للافتتاحي)"))
        self.date = date_edit()
        top.addWidget(self.date)
        top.addStretch(1)
        lay.addLayout(top)

        mid = FlowLayout()
        pick = QPushButton("اختار ملف Excel")
        pick.setObjectName("Primary")
        pick.clicked.connect(self.choose_file)
        mid.addWidget(pick)
        self.file_lbl = QLabel("مفيش ملف مختار")
        mid.addWidget(self.file_lbl)
        mid.addStretch(1)
        lay.addLayout(mid)

        self.preview_grid = table(["#", "السطر"])
        lay.addWidget(self.preview_grid, 1)

        tail = FlowLayout()
        self.status = QLabel("")
        self.status.setObjectName("Hint")
        tail.addWidget(self.status, 1)
        self.confirm = QPushButton("تأكيد الاستيراد")
        self.confirm.setObjectName("Primary")
        self.confirm.setEnabled(False)
        self.confirm.clicked.connect(self.do_import)
        tail.addWidget(self.confirm)
        lay.addLayout(tail)
        self.parsed = []

    def reset(self):
        self.path = None
        self.parsed = []
        self.preview_grid.setRowCount(0)
        self.file_lbl.setText("مفيش ملف مختار")
        self.status.setText("")
        self.confirm.setEnabled(False)

    def download_template(self):
        kind = self.kind.currentData()
        path, _ = QFileDialog.getSaveFileName(self, "احفظ القالب",
                                              f"{kind}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        try:
            with open(path, "wb") as f:
                f.write(importer.template_bytes(kind))
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(self, "تم", f"القالب اتحفظ في:\n{path}")

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختار ملف Excel", "",
                                              "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        kind = self.kind.currentData()
        try:
            parsed, errors = importer.preview(kind, path)
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        self.path = path
        self.parsed = parsed
        self.file_lbl.setText(os.path.basename(path))
        self.preview_grid.setRowCount(len(parsed))
        for i, (row_no, values) in enumerate(parsed):
            put_row(self.preview_grid, i, [row_no, " | ".join(
                "" if v is None else str(v) for v in values)])
        if errors:
            self.status.setText(
                "فيه أخطاء: " + "; ".join(f"سطر {r}: {m}" for r, m in errors[:5]))
            self.confirm.setEnabled(False)
        else:
            self.status.setText(f"{len(parsed)} سطر جاهز للاستيراد — راجعه وبعدين أكّد.")
            self.confirm.setEnabled(True)

    def do_import(self):
        if not self.path:
            return
        kind = self.kind.currentData()
        try:
            res = importer.import_file(kind, self.path, self.date.date().toPython(),
                                       os.path.basename(self.path))
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        QMessageBox.information(self, "تم", f"اتستورد {res['rows']} سطر.")
        self.reset()

    def refresh(self):
        pass
