from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFormLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout)

from app import auth
from app.screens import APP_TAGLINE


class LoginDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("تسجيل الدخول")
        self.setMinimumWidth(380)
        self.session = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)

        logo = QLabel("أ")
        logo.setObjectName("Logo")
        logo.setFixedSize(46, 46)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)

        title = QLabel("نظام تجارة الأقمشة بالجملة")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size:17px; font-weight:bold; padding:2px;")
        lay.addWidget(title)

        sub = QLabel(APP_TAGLINE)
        sub.setObjectName("AppTagline")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(sub)

        form = QFormLayout()
        form.setSpacing(8)
        self.user = QLineEdit()
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("اسم المستخدم", self.user)
        form.addRow("كلمة المرور", self.pw)
        lay.addSpacing(6)
        lay.addLayout(form)

        btn = QPushButton("دخول")
        btn.setObjectName("Primary")
        btn.setDefault(True)
        btn.setMinimumHeight(34)
        btn.clicked.connect(self.try_login)
        lay.addWidget(btn)
        self.pw.returnPressed.connect(self.try_login)
        self.user.setFocus()

    def try_login(self):
        try:
            s = auth.login(self.user.text().strip(), self.pw.text())
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", f"تعذر الاتصال بقاعدة البيانات:\n{ex}")
            return
        if s is None:
            QMessageBox.warning(self, "خطأ", "اسم المستخدم أو كلمة المرور غير صحيحة")
            return
        self.session = s
        self.accept()
