"""نافذة خطأ التشغيل: بتظهر لو قاعدة البيانات ما اشتغلتش، بدل ما البرنامج يفضل مخفي.

الهدف: العميل يشوف رسالة فيها التفاصيل، ويقدر يبعتها، ويعيد المحاولة من غير ما
يقفل البرنامج.
"""

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from app import startup_log


class StartupErrorDialog(QDialog):
    """خطأ قبل ما البرنامج يفتح — بتقفل بـ Accepted يعني «جرب تاني»."""

    def __init__(self, title, detail, parent=None):
        super().__init__(parent)
        self.detail = detail
        self.setWindowTitle(title)
        self.setMinimumWidth(660)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)

        head = QLabel(title)
        head.setObjectName("PageTitle")
        head.setWordWrap(True)
        lay.addWidget(head)

        note = QLabel("البرنامج فتح، بس قاعدة البيانات المحلية ما اشتغلتش. "
                      "التفاصيل تحت — ابعت الصورة أو انسخ النص لصاحب البرنامج.")
        note.setWordWrap(True)
        note.setObjectName("Note")
        lay.addWidget(note)

        self.box = QPlainTextEdit()
        self.box.setPlainText(detail)
        self.box.setReadOnly(True)
        self.box.setMinimumHeight(220)
        self.box.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        lay.addWidget(self.box)

        path = QLabel(f"سجل التشغيل: {startup_log.path()}")
        path.setObjectName("Hint")
        path.setWordWrap(True)
        lay.addWidget(path)

        btns = QHBoxLayout()
        retry = QPushButton("إعادة المحاولة")
        retry.setObjectName("Primary")
        retry.setMinimumHeight(36)
        retry.clicked.connect(self.accept)
        btns.addWidget(retry)

        copy = QPushButton("نسخ التفاصيل")
        copy.clicked.connect(self.copy)
        btns.addWidget(copy)

        folder = QPushButton("فتح مجلد السجل")
        folder.clicked.connect(self.open_folder)
        btns.addWidget(folder)

        btns.addStretch(1)
        close = QPushButton("خروج")
        close.setMinimumHeight(36)
        close.clicked.connect(self.reject)
        btns.addWidget(close)
        lay.addLayout(btns)

    def copy(self):
        QGuiApplication.clipboard().setText(self.detail)
        QMessageBox.information(self, "تم", "التفاصيل اتنسخت.")

    def open_folder(self):
        folder = os.path.dirname(startup_log.path())
        try:
            os.makedirs(folder, exist_ok=True)
            if os.name == "nt":
                os.startfile(folder)  # noqa: S606
            elif sys.platform == "darwin":
                os.system(f'open "{folder}"')
            else:
                os.system(f'xdg-open "{folder}"')
        except Exception as ex:
            QMessageBox.warning(self, "تنبيه", f"مش قادر أفتح المجلد:\n{folder}\n{ex}")
