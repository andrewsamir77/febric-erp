import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from app import db, startup_log, trial
from app.ui import splash as splash_ui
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


def prepare_database(splash=None):
    """تشغيل قاعدة البيانات + الجداول + البيانات التجريبية. بيرجع نص الخطأ أو None.

    splash اختياري: شاشة الانتظار اللي بتتحدّث بالنص اللي بيحصل دلوقتي.
    """
    from app import embedded_db
    try:
        splash_ui.say(splash, "جاري تجهيز قاعدة البيانات...")
        startup_log.step("3) تشغيل قاعدة البيانات...")
        embedded_db.ensure_started()
        startup_log.step("4) قاعدة البيانات شغالة")
    except Exception as ex:
        startup_log.write("خطأ في تشغيل قاعدة البيانات: " + repr(ex))
        return ("تشغيل قاعدة البيانات المحلية فشل.\n\n"
                f"{type(ex).__name__}: {ex}")
    try:
        splash_ui.say(splash, "جاري تجهيز الجداول...")
        startup_log.step("5) تجهيز الجداول...")
        db.init_schema()
        startup_log.step("6) الجداول جاهزة")
        from app import demo_seed
        # بيانات العرض للنسخة التجريبية بس. النسخة المسلّمة للعميل بتفتح فاضية.
        if trial.is_trial():
            splash_ui.say(splash, "جاري تحميل بيانات العرض...")
            startup_log.step("7) البيانات التجريبية...")
            demo_seed.seed()
            startup_log.step("8) البيانات التجريبية جاهزة")
    except Exception as ex:
        startup_log.write("خطأ في الجداول/البيانات: " + repr(ex))
        return ("الاتصال بقاعدة البيانات فشل بعد التشغيل.\n\n"
                f"{type(ex).__name__}: {ex}")
    return None


def main():
    startup_log.install()
    startup_log.watchdog()
    startup_log.step("1) بداية التشغيل")
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    qt.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    font = QFont()
    font.setFamilies(theme.FONT_FAMILIES)
    font.setPointSize(11)
    qt.setFont(font)
    qt.setStyleSheet(theme.qss())
    startup_log.step("2) الواجهة جاهزة (QApplication)")
    if trial.is_trial():
        st = trial.state()
        if st["expired"] or st["tampered"]:
            QMessageBox.critical(None, "النسخة التجريبية", trial.message(st))
            return 1
    # شاشة انتظار فورية: تجهيز قاعدة البيانات بياخد وقت على ويندوز، وقبل كده
    # كان المستخدم بيشوف شاشة فاضية ومش عارف البرنامج فاتح ولا واقف.
    splash = splash_ui.show()

    while True:
        err = prepare_database(splash)
        if err is None:
            break
        splash_ui.close(splash)
        from app.ui.db_error import StartupErrorDialog
        dlg = StartupErrorDialog("تعذر تشغيل قاعدة البيانات المحلية", err)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            startup_log.write("المستخدم قفل البرنامج بعد فشل قاعدة البيانات")
            return 1
        startup_log.step("إعادة المحاولة بعد فشل قاعدة البيانات")
        splash = splash_ui.show()

    splash_ui.close(splash)
    startup_log.step("9) فتح شاشة الدخول")
    app = App(qt)
    app.start()
    startup_log.step("10) الحلقة الرئيسية للواجهة")
    return qt.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException:
        import traceback as _tb
        startup_log.write("CRASH:\n" + _tb.format_exc())
        raise
