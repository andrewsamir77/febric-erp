import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from app import db
from app.ui import theme
from app.ui.login import LoginDialog
from app.ui.main_window import MainWindow


class App:
    """يدير الدخول والخروج: يقدر المستخدم يخرج ويدخل بمستخدم تاني من غير ما يقفل البرنامج."""

    def __init__(self, qt):
        self.qt = qt
        self.win = None

    def start(self):
        return self.login()

    def login(self):
        dlg = LoginDialog()
        if dlg.exec() != QDialog.DialogCode.Accepted:
            self.qt.quit()
            return False
        self.open_window(dlg.session)
        return True

    def open_window(self, session):
        self.win = MainWindow(session)
        self.win.logout_requested.connect(self.on_logout)
        self.win.showMaximized()

    def on_logout(self):
        if self.win is not None:
            self.win.close()
            self.win.deleteLater()
            self.win = None
        self.login()


def main():
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    qt.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    font = QFont()
    font.setFamilies(theme.FONT_FAMILIES)
    font.setPointSize(11)
    qt.setFont(font)
    qt.setStyleSheet(theme.qss())
    try:
        db.init_schema()
    except Exception as ex:
        QMessageBox.critical(None, "تعذر الاتصال بالسيرفر",
                             f"راجع ملف config.ini وتأكد إن الجهاز الرئيسي شغال.\n\n{ex}")
        return 1
    app = App(qt)
    app.start()
    return qt.exec()


if __name__ == "__main__":
    sys.exit(main())
