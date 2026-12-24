from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFormLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout)


from app.ui.errors import show_error
from app import auth
from app.errors import BusinessError
from app.screens import APP_TAGLINE


class ChangePasswordDialog(QDialog):
    """بيظهر أول دخول (أو لما المدير يطلب من المستخدم يغيّر كلمة المرور)."""

    def __init__(self, session, forced=True):
        super().__init__()
        self.session = session
        self.forced = forced
        self.setWindowTitle("تغيير كلمة المرور")
        self.setMinimumWidth(150)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)
        msg = ("لازم تغيّر كلمة المرور قبل ما تبدأ."
               if forced else "اكتب كلمة المرور القديمة والجديدة.")
        note = QLabel(msg)
        note.setWordWrap(True)
        lay.addWidget(note)
        form = QFormLayout()
        form.setSpacing(8)
        self.old = QLineEdit()
        self.old.setEchoMode(QLineEdit.EchoMode.Password)
        self.new = QLineEdit()
        self.new.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm = QLineEdit()
        self.confirm.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("كلمة المرور الحالية", self.old)
        form.addRow("كلمة المرور الجديدة", self.new)
        form.addRow("تأكيد كلمة المرور", self.confirm)
        lay.addLayout(form)
        btn = QPushButton("حفظ")
        btn.setObjectName("Primary")
        btn.setMinimumHeight(34)
        btn.setDefault(True)
        btn.clicked.connect(self.save)
        lay.addWidget(btn)
        self.old.setFocus()

    def save(self):
        try:
            auth.change_password(self.session.user_id, self.old.text(),
                                 self.new.text(), self.confirm.text())
        except BusinessError as ex:
            QMessageBox.warning(self, "تنبيه", str(ex))
            return
        except Exception as ex:
            show_error(self, "خطأ", ex)
            return
        self.session.must_change_password = False
        QMessageBox.information(self, "تم", "كلمة المرور اتغيرت.")
        self.accept()

    def reject(self):
        """ما ينفعش يقفل النافذة لو إجبارية — لازم يغيّر أو يقفل البرنامج."""
        if self.forced:
            return
        super().reject()


class LoginDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("تسجيل الدخول")
        self.setMinimumWidth(150)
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
            show_error(self, "تعذر الاتصال بقاعدة البيانات", ex)
            return
        if s is None:
            QMessageBox.warning(self, "خطأ", "اسم المستخدم أو كلمة المرور غير صحيحة")
            return
        self.session = s
        if s.must_change_password:
            dlg = ChangePasswordDialog(s, forced=True)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                self.session = None
                return
        self.accept()
