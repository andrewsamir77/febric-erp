"""شاشة «تكويد»: مدخل واحد فيه كل شاشات التكويد (أصناف، عملاء، موردين، مخازن…).

قبل كده كانوا 12 شاشة في القايمة الجانبية بياكلوا نص الشاشة. دلوقتي القايمة فيها
«تكويد» بس، وجواها اختيار الشاشة اللي عايزها.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QStackedWidget, QVBoxLayout, QWidget)

from app.screens import BY_KEY, CODE_SCREENS


class CodesHome(QWidget):
    """قايمة صغيرة على اليمين + الشاشة المختارة على الشمال."""

    def __init__(self, session, make_page, parent=None):
        super().__init__(parent)
        self.session = session
        self.make_page = make_page
        self.pages = {}
        self.keys = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        side = QWidget()
        side.setFixedWidth(230)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 4, 0, 0)
        sv.setSpacing(6)
        cap = QLabel("التكويد")
        cap.setObjectName("SectionTitle")
        sv.addWidget(cap)
        self.list = QListWidget()
        self.list.setObjectName("CodesList")
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        sv.addWidget(self.list, 1)
        lay.addWidget(side)

        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)

        for key in CODE_SCREENS:
            screen = BY_KEY.get(key)
            if screen is None or not session.can_view(key):
                continue
            item = QListWidgetItem(screen.title)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.list.addItem(item)
            self.keys.append(key)

        self.empty = QLabel("مالكش صلاحية على أي شاشة تكويد.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName("Hint")
        self.stack.addWidget(self.empty)

        self.list.currentRowChanged.connect(self.open_row)
        if self.keys:
            self.list.setCurrentRow(0)

    def open_row(self, row):
        if row < 0 or row >= len(self.keys):
            return
        key = self.keys[row]
        if key not in self.pages:
            self.pages[key] = self.make_page(key)
            self.stack.addWidget(self.pages[key])
        self.stack.setCurrentWidget(self.pages[key])
        page = self.pages[key]
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:
                pass

    def refresh(self):
        page = self.stack.currentWidget()
        if page is not None and hasattr(page, "refresh"):
            page.refresh()
