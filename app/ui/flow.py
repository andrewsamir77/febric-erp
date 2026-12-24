"""تخطيط بيلف: العناصر بتمشي في سطر، ولما المساحة تخلص بتنزل سطر جديد.

اتعمل علشان صفوف الإدخال الطويلة (تاريخ، صنف، لون، مخزن، كيلو، عدد، سعر...)
ما تخلّيش الشاشة أعرض من شاشة اللابتوب، وما يتقصش أي خانة أو عنوان.
"""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import (QApplication, QLayout, QSizePolicy,
                               QSpacerItem)


class FlowLayout(QLayout):
    def __init__(self, parent=None, margin=0, spacing=8):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(margin, margin, margin, margin)

    # ---------- API زي التخطيط العادي ----------
    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def addWidget(self, widget, stretch=0):
        """زي QHBoxLayout: بيقبل رقم امتداد زيادة ويتجاهله (اللف بيمشي لوحده)."""
        super().addWidget(widget)      # بيعمل QWidgetItem وبيحوّل ملكية العنصر للتخطيط

    def addLayout(self, layout, stretch=0):
        super().addLayout(layout)

    def addStretch(self, stretch=0):
        """فاصل مرن: بيفضل في آخر السطر (زي addStretch في QHBoxLayout)."""
        self.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Expanding,
                                 QSizePolicy.Policy.Minimum))

    def addSpacing(self, size):
        self.addItem(QSpacerItem(size, 0, QSizePolicy.Policy.Fixed,
                                 QSizePolicy.Policy.Minimum))

    def insertStretch(self, index, stretch=0):
        self.addStretch(stretch)

    # ---------- الحساب ----------
    def _rtl(self):
        parent = self.parentWidget()
        if parent is not None:
            return parent.layoutDirection() == Qt.LayoutDirection.RightToLeft
        return QApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft

    def _do_layout(self, rect, test_only):
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        rtl = self._rtl()
        y = eff.y()
        line_h = 0
        x = eff.right() + 1 if rtl else eff.x()
        for item in self._items:
            w = item.sizeHint().width()
            h = item.sizeHint().height()
            if isinstance(item, QSpacerItem) and w == 0:
                # فاصل مرن = آخر السطر: اللي بعده يبدأ سطر جديد من نفس الجهة
                if line_h > 0:
                    x = eff.right() + 1 if rtl else eff.x()
                    y += line_h + self._spacing
                    line_h = 0
                continue
            if rtl:
                if x - w < eff.left() and line_h > 0:
                    x = eff.right() + 1
                    y += line_h + self._spacing
                    line_h = 0
                left = x - w
            else:
                if x + w > eff.right() + 1 and line_h > 0:
                    x = eff.x()
                    y += line_h + self._spacing
                    line_h = 0
                left = x
            if not test_only:
                item.setGeometry(QRect(QPoint(left, y), QSize(w, h)))
            x = (left - self._spacing) if rtl else (left + w + self._spacing)
            line_h = max(line_h, h)
        return y + line_h - rect.y() + m.bottom()
