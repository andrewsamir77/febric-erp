"""شاشة إعدادات البرنامج (للمدير): اسم الشركة، العملة، سياسة الشيك المرتجع،
المخزن الافتراضي، وتاريخ القفل. القيم محفوظة في جدول settings."""

import datetime

from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from app.ui.search_combo import SearchCombo
from app.services import codes, settings


class SettingsScreen(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.can_edit = bool(session.is_admin)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        cap = QLabel("إعدادات البرنامج")
        cap.setObjectName("SectionTitle")
        lay.addWidget(cap)
        note = QLabel("القيم دي بتتسجل في سجل التغييرات، والوزن ثابت على 3 خانات "
                      "(كيلو وجرام) زي ما المواصفات بتقول.")
        note.setObjectName("AppTagline")
        note.setWordWrap(True)
        lay.addWidget(note)

        form = QFormLayout()
        form.setSpacing(8)
        self.company = QLineEdit()
        self.company.setPlaceholderText("اسم الشركة اللي بيظهر في التقارير")
        self.currency = QLineEdit()
        self.currency.setFixedWidth(90)
        self.warehouse = SearchCombo()
        self.bounced = QCheckBox("الشيك المرتجع يرجع الدين على العميل")
        self.lock_date = QLineEdit()
        self.lock_date.setPlaceholderText("yyyy-mm-dd — سيبها فاضية لو مفيش قفل")
        self.lock_date.setFixedWidth(200)
        self.decimals = QLabel("3 خانات (ثابتة)")
        form.addRow("اسم الشركة", self.company)
        form.addRow("العملة", self.currency)
        form.addRow("المخزن الافتراضي", self.warehouse)
        form.addRow("", self.bounced)
        form.addRow("تاريخ القفل", self.lock_date)
        form.addRow("خانات الوزن", self.decimals)
        lay.addLayout(form)

        btns = QHBoxLayout()
        b_save = QPushButton("حفظ")
        b_reload = QPushButton("إعادة تحميل")
        b_save.clicked.connect(self.save)
        b_reload.clicked.connect(self.refresh)
        btns.addWidget(b_save)
        btns.addWidget(b_reload)
        btns.addStretch(1)
        lay.addLayout(btns)
        lay.addStretch(1)

        for w in (self.company, self.currency, self.lock_date, self.bounced,
                  self.warehouse):
            w.setEnabled(self.can_edit)
        b_save.setEnabled(self.can_edit)
        self.refresh()

    def refresh(self):
        self.warehouse.clear()
        self.warehouse.addItem("—", "")
        for w in codes.active("warehouses"):
            self.warehouse.addItem(w["name"], str(w["id"]))
        self.company.setText(settings.get("company_name"))
        self.currency.setText(settings.get("currency", "ج.م"))
        self.bounced.setChecked(settings.get_bool("bounced_cheque_to_customer", True))
        self.lock_date.setText(settings.get("lock_date"))
        wid = settings.get("default_warehouse_id")
        idx = self.warehouse.findData(wid) if wid else 0
        self.warehouse.setCurrentIndex(idx if idx >= 0 else 0)

    def save(self):
        if not self.can_edit:
            return
        lock = self.lock_date.text().strip()
        if lock and not self._valid_date(lock):
            QMessageBox.warning(self, "تنبيه", "تاريخ القفل لازم يكون بالشكل yyyy-mm-dd")
            return
        try:
            settings.set("company_name", self.company.text().strip())
            settings.set("currency", self.currency.text().strip() or "ج.م")
            settings.set("bounced_cheque_to_customer",
                         "1" if self.bounced.isChecked() else "0")
            settings.set("default_warehouse_id", self.warehouse.currentData() or "")
            settings.set("lock_date", lock)
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        QMessageBox.information(self, "تم", "الإعدادات اتحفظت.")
        self.refresh()

    @staticmethod
    def _valid_date(text):
        try:
            datetime.date.fromisoformat(text)
            return True
        except ValueError:
            return False
