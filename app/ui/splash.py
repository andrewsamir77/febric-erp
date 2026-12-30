"""شاشة انتظار بتظهر فورًا وقت تجهيز قاعدة البيانات.

أول تشغيل البرنامج بيعمل قاعدة البيانات المحلية (initdb)، وبعد كده كل تشغيل
بيشغّل السيرفر ويطبّق الترقيات — على ويندوز ده بياخد وقت (قرص + مضاد فيروسات)،
وقبل كده كان المستخدم بيشوف شاشة فاضية ومش عارف البرنامج فاتح ولا واقف.

الشاشة دي بتتعرض قبل أي شغل تقيل، وبتتحدّث بالنص اللي بيحصل، وبتتقفل قبل
شاشة الدخول. أي فشل فيها بيتجاهل — البرنامج بيفتح عادي من غيرها.
"""

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QLabel, QProgressBar,
                               QVBoxLayout)

from app.ui import theme

WIDTH = 470
HEIGHT = 290
LOGO = os.path.join(theme.ASSETS, "logo_geheny_mark.png")


class Splash(QFrame):
    """إطار صغير في نص الشاشة: اللوجو واسم البرنامج وحالة التشغيل."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.SplashScreen
                         | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("splash")
        self.setFixedSize(WIDTH, HEIGHT)
        self.setStyleSheet(
            "#splash { background: #ffffff; border: 1px solid %s; }" % theme.LINE)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(10)

        if os.path.exists(LOGO):
            logo = QLabel()
            pix = QPixmap(LOGO)
            if not pix.isNull():
                logo.setPixmap(pix.scaledToHeight(
                    104, Qt.TransformationMode.SmoothTransformation))
            logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(logo)

        name = QLabel("نظام تجارة الأقمشة")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(
            "font-size: 15pt; font-weight: 600; color: %s;" % theme.INK)
        lay.addWidget(name)

        self._status = QLabel("جاري التشغيل...")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status.setWordWrap(True)
        self._status.setStyleSheet("font-size: 11pt; color: %s;" % theme.MUTED)
        lay.addWidget(self._status)

        self._bar = QProgressBar()
        self._bar.setRange(0, 0)  # حركة مستمرة: مش عارفين النسبة
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(6)
        self._bar.setStyleSheet(
            "QProgressBar { background: %s; border: none; border-radius: 3px; }"
            "QProgressBar::chunk { background: %s; border-radius: 3px; }"
            % (theme.LINE, theme.GOLD))
        lay.addWidget(self._bar)

        self._center()

    def _center(self):
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(geo.center().x() - WIDTH // 2, geo.center().y() - HEIGHT // 2)

    def status(self, text):
        """بيغيّر النص ويرسمه فورًا (الشغل اللي بعده بيقفل حلقة الأحداث)."""
        self._status.setText(text)
        self.repaint()
        QApplication.processEvents()

    def text(self):
        return self._status.text()


def show():
    """بيعرض الشاشة. بيرجع None لو حصل أي خطأ — البرنامج بيكمّل من غيره."""
    try:
        splash = Splash()
        splash.show()
        QApplication.processEvents()
        return splash
    except Exception:
        return None


def say(splash, text):
    if splash is None:
        return
    try:
        splash.status(text)
    except Exception:
        pass


def close(splash):
    if splash is None:
        return
    try:
        splash.close()
        splash.deleteLater()
        QApplication.processEvents()
    except Exception:
        pass
