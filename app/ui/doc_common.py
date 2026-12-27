"""أدوات مشتركة بين شاشات الحركة (8 إلى 11)."""

from decimal import Decimal

from PySide6.QtCore import QDate, QEvent, Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDateEdit, QFrame,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from app.errors import ValidationError
from app.money import (fmt_money, fmt_qty, parse_money, parse_price,
                       parse_weight)


def money(v):
    """الفلوس من مكان واحد (app.money) — خانتين و ROUND_HALF_UP."""
    if v is None:
        return "—"
    try:
        return fmt_money(v)
    except Exception:
        return "—"


def dec(v, default="0"):
    """تحويل داخلي للحساب: None (حقل مخفي للي ما يشوفش الأسعار) بيبقى صفر.
    العرض للمستخدم بيفضل من money()/qty()."""
    if v is None or v == "":
        return Decimal(default)
    if isinstance(v, Decimal):
        return v
    try:
        return Decimal(str(v))
    except Exception:
        return Decimal(default)


def qty(v):
    """الوزن من مكان واحد (app.money) — 3 خانات عشرية."""
    if v is None:
        return "—"
    try:
        return fmt_qty(v)
    except Exception:
        return "—"


class DecimalEdit(QLineEdit):
    """خانة إدخال رقم عشرية: أرقام هندية، فاصلة عربية أو إنجليزية،
    وترفض اللي أكتر من الخانات المسموحة برسالة عربية واضحة."""

    def __init__(self, places=3, width=110, label="الوزن", example="1.350"):
        super().__init__()
        self._places = places
        self._label = label
        self._example = example
        self._value = Decimal("0")
        self.setFixedWidth(width)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setText("0")
        self.editingFinished.connect(self._commit)

    def places(self):
        return self._places

    def set_places(self, places, label=None, example=None):
        self._places = places
        if label:
            self._label = label
        if example:
            self._example = example

    def _parse(self, text):
        if self._places == 3:
            return parse_weight(text, self._label)
        if self._places == 2:
            return parse_money(text, self._label)
        return parse_price(text, self._label)

    def paste(self):
        """اللصق بيتفلتر قبل ما QLineEdit يحوّل السطرين لسطر واحد.

        لصق «12⏎34» كان بيتحول لـ1234 ويتقبل كرقم؛ هنا بنقرا اللي في الحافظة
        الأول، ولو مش رقم صالح للخانة بنبلع اللصق كله.
        """
        try:
            self._parse(QApplication.clipboard().text())
        except ValidationError:
            return
        super().paste()

    def _format(self, value):
        if self._places == 3:
            return fmt_qty(value, trim=False)
        return f"{value:.{self._places}f}"

    def value(self):
        return self._value

    def setValue(self, value):
        try:
            self._value = self._parse(str(value)) if not isinstance(value, Decimal) else value
        except Exception:
            self._value = Decimal(str(value)) if value is not None else Decimal("0")
        self.setText(self._format(self._value))

    def _commit(self):
        raw = self.text()
        try:
            parsed = self._parse(raw)
        except ValidationError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            self.setText(self._format(self._value))
            self.selectAll()
            return
        self._value = parsed
        self.setText(self._format(parsed))


def closed_month_choice(parent, doc_date):
    """قرار الإلغاء في شهر مقفول: (in_open_month, رسالة رفض أو None).

    القاعدة: المستخدم العادي ما يلغيش في شهر مقفول، والمدير بس هو اللي يقدر
    يحوّل القيد العكسي لأول شهر مفتوح — فأرقام الشهر المقفول ما تتغيرش.
    """
    from app.services import context, lock
    if not doc_date or not lock.is_locked(doc_date):
        return False, None
    user = context.current_user()
    if user is None or not user.is_admin:
        return False, (f"المستند بتاريخ {doc_date} جوه شهر مقفول — إلغاؤه صلاحية "
                       "المدير بس، وهو اللي يحوّل القيد العكسي للشهر المفتوح. "
                       "كلّم المدير لو لازم يتلغي.")
    if QMessageBox.question(
            parent, "شهر مقفول",
            f"المستند بتاريخ {doc_date} جوه شهر مقفول.\n\n"
            "تحب أحوّل القيد العكسي لأول شهر مفتوح؟ أرقام الشهر المقفول "
            "هتفضل زي ما هي.") != QMessageBox.StandardButton.Yes:
        return False, "اتلغى الطلب — المستند في شهر مقفول وما اتحولش أي قيد."
    return True, None


def status_label(v):
    """حالة المستند في القايمة: مرحّل ولا ملغي (الإلغاء بيعكس الأثر ويسيب المستند)."""
    return "ملغي" if v == "cancelled" else "مرحّل"


def date_edit():
    e = QDateEdit()
    e.setCalendarPopup(True)
    e.setDisplayFormat("yyyy-MM-dd")
    e.setDate(QDate.currentDate())
    e.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    e.setFixedWidth(130)
    return e


def fill_combo(combo, rows, label_fn, keep_empty=False):
    """rows: قايمة dict فيها id. بيرجع عدد العناصر."""
    combo.blockSignals(True)
    combo.clear()
    if keep_empty:
        combo.addItem("—", None)
    for r in rows:
        combo.addItem(label_fn(r), r["id"])
    combo.blockSignals(False)
    return combo.count()


def code_field():
    e = QLineEdit()
    e.setReadOnly(True)
    e.setMaximumWidth(90)
    e.setPlaceholderText("الكود")
    return e


def table(headers, stretch_last=False):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    # الشريط الأفقي ظاهر دايمًا: الجداول العريضة بتتزحلق بدل ما يتهيأ إن فيه عمود ناقص
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
    t.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    return t


def put_row(t, row, values, doc_id=None):
    for j, v in enumerate(values):
        text = "—" if v is None else str(v)
        if text.startswith("-"):
            text = "\u200e" + text
        it = QTableWidgetItem(text)
        if j == 0:
            it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        else:
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if doc_id is not None:
            it.setData(Qt.ItemDataRole.UserRole, doc_id)
        t.setItem(row, j, it)


class HistoryPanel(QWidget):
    """قايمة المستندات السابقة + سطور المستند اللي بتختاره."""

    def __init__(self, doc_headers, doc_cols, line_headers, line_cols,
                 load_docs, load_lines, print_title=None, doc_table=None,
                 on_edit=None):
        super().__init__()
        self.load_docs, self.load_lines = load_docs, load_lines
        self.print_title = print_title
        self.doc_table = doc_table
        self.on_edit = on_edit
        self.line_headers = line_headers
        self.doc_headers = doc_headers
        self._doc_rows, self._line_rows = [], []
        self.doc_cols, self.line_cols = doc_cols, line_cols
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        cap = QLabel("المستندات المحفوظة")
        cap.setObjectName("SectionTitle")
        top.addWidget(cap)
        top.addStretch(1)
        if self.print_title:
            pbtn = QPushButton("طباعة المستند")
            pbtn.setToolTip("إعادة طباعة المستند اللي مختاره في القايمة")
            pbtn.clicked.connect(self.print_selected)
            top.addWidget(pbtn)
        if self.doc_table:
            self.b_edit = QPushButton("تعديل المستند")
            self.b_edit.setToolTip("تفتح المستند في تاب الإدخال وتعدله")
            self.b_edit.clicked.connect(self.edit_selected)
            self.b_edit.setEnabled(False)
            top.addWidget(self.b_edit)
            self.b_cancel = QPushButton("إلغاء المستند")
            self.b_cancel.setToolTip("إلغاء المستند مع سبب — القيد والمخزون بيتعكسوا")
            self.b_cancel.clicked.connect(self.cancel_selected)
            self.b_cancel.setEnabled(False)
            top.addWidget(self.b_cancel)
        btn = QPushButton("تحديث")
        btn.clicked.connect(self.refresh)
        top.addWidget(btn)
        lay.addLayout(top)

        self.docs = table(doc_headers)
        self.docs.itemSelectionChanged.connect(self.show_lines)
        lay.addWidget(self.docs, 3)

        cap2 = QLabel("سطور المستند")
        cap2.setObjectName("SectionTitle")
        lay.addWidget(cap2)
        self.lines = table(line_headers)
        lay.addWidget(self.lines, 2)

    def print_selected(self):
        """إعادة طباعة مستند محفوظ: الهيدر والسطور زي ما هما في القايمة."""
        row = self.docs.currentRow()
        if row < 0 or row >= len(self._doc_rows):
            QMessageBox.warning(self, "تنبيه", "اختار المستند الأول من القايمة.")
            return
        from app.ui import print_flow
        doc = self._doc_rows[row]
        header = []
        for label, (_, key, fmt) in zip(self.doc_headers, self.doc_cols):
            v = doc.get(key)
            if v is None:
                continue
            header.append((label, fmt(v, doc) if fmt else str(v)))
        columns = list(self.line_headers)
        rows = []
        for r in self._line_rows:
            vals = []
            for _, key, fmt in self.line_cols:
                v = r.get(key)
                vals.append("—" if v is None else (fmt(v, r) if fmt else str(v)))
            rows.append(vals)
        totals = None
        for label, key, fmt in self.doc_cols:
            if key in ("total", "value"):
                v = doc.get(key)
                if v is not None:
                    totals = [label] + [""] * (len(columns) - 1)
                    totals[-1] = fmt(v, doc) if fmt else str(v)
                break
        print_flow.reprint(self, self.print_title, header, columns, rows, totals)

    def selected_doc(self):
        row = self.docs.currentRow()
        if row < 0 or row >= len(self._doc_rows):
            return None
        return self._doc_rows[row]

    def _sync_buttons(self):
        if not self.doc_table:
            return
        from app.services import documents
        doc = self.selected_doc()
        self.b_edit.setEnabled(bool(doc) and self.on_edit is not None
                               and documents.can(self.doc_table, "edit"))
        self.b_cancel.setEnabled(bool(doc)
                                 and documents.can(self.doc_table, "cancel"))

    def edit_selected(self):
        doc = self.selected_doc()
        if not doc or not self.on_edit:
            return
        from app.services import documents
        if not documents.can(self.doc_table, "edit"):
            QMessageBox.warning(self, "تنبيه", "مش مسموح لك بتعديل المستند ده.")
            return
        self.on_edit(doc["id"])

    def cancel_selected(self):
        doc = self.selected_doc()
        if not doc:
            QMessageBox.warning(self, "تنبيه", "اختار المستند الأول من القايمة.")
            return
        from app.services import documents
        if not documents.can(self.doc_table, "cancel"):
            QMessageBox.warning(self, "تنبيه", "مش مسموح لك بإلغاء المستند ده.")
            return
        if QMessageBox.question(
                self, "تأكيد الإلغاء",
                "المستند هيفضل في القايمة بحالة «ملغي»، وأثره على المخزون والقيود "
                "هيتعكس. تحب تكمل؟") != QMessageBox.StandardButton.Yes:
            return
        reason, ok = QInputDialog.getText(self, "سبب الإلغاء", "اكتب سبب الإلغاء:")
        if not ok:
            return
        in_open_month, stop = closed_month_choice(self, doc.get("doc_date"))
        if stop:
            QMessageBox.warning(self, "تنبيه", stop)
            return
        try:
            documents.cancel_document(self.doc_table, doc["id"], reason,
                                      in_open_month=in_open_month)
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        msg = ("المستند اتلغى وأثره اتعكس."
               if not in_open_month else
               "المستند اتلغى، والقيد العكسي اتسجل في أول شهر مفتوح.")
        QMessageBox.information(self, "تم", msg)
        self.refresh()

    def refresh(self):
        rows = self.load_docs()
        self._doc_rows = rows
        self._line_rows = []
        self.docs.blockSignals(True)
        self.docs.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = []
            for _, key, fmt in self.doc_cols:
                v = r.get(key)
                vals.append(fmt(v, r) if fmt else v)
            put_row(self.docs, i, vals, doc_id=r["id"])
        self.docs.blockSignals(False)
        self.lines.setRowCount(0)
        self._sync_buttons()

    def show_lines(self):
        self._sync_buttons()
        row = self.docs.currentRow()
        if row < 0 or self.docs.item(row, 0) is None:
            return
        doc_id = self.docs.item(row, 0).data(Qt.ItemDataRole.UserRole)
        rows = self.load_lines(doc_id)
        self._line_rows = rows
        self.lines.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = []
            for _, key, fmt in self.line_cols:
                v = r.get(key)
                vals.append(fmt(v, r) if fmt else v)
            put_row(self.lines, i, vals)
