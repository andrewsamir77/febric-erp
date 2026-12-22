"""الشاشة الرئيسية: أرقام سريعة وكروت الشاشات مقسّمة على أقسام."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from app.services import codes as codes_svc
from app.screens import SECTION_INFO, nav_sections

# كروت الأرقام: (مفتاح الشاشة، اسم الجدول، العنوان، رقم التبويب)
STATS = [
    ("products_colors", "products", "منتجات", 0),
    ("products_colors", "colors", "ألوان", 1),
    ("suppliers", "suppliers", "موردين", None),
    ("customers", "customers", "عملاء", None),
    ("warehouses", "warehouses", "مخازن", None),
    ("dyehouses", "dyehouses", "مصابغ", None),
    ("branches", "branches", "فروع", None),
    ("sales_reps", "sales_reps", "مناديب", None),
]


class _Clickable(QFrame):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class StatCard(_Clickable):
    def __init__(self, caption):
        super().__init__()
        self.setObjectName("Stat")
        self.setFixedHeight(66)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(1)
        self.value = QLabel("—")
        self.value.setObjectName("StatValue")
        cap = QLabel(caption)
        cap.setObjectName("StatCaption")
        for w in (self.value, cap):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(w)
            row.addStretch(1)
            lay.addLayout(row)

    def set_value(self, n):
        self.value.setText(str(n) if n is not None else "—")


class ScreenCard(_Clickable):
    def __init__(self, screen):
        super().__init__()
        self.setObjectName("Card")
        self.setFixedHeight(74)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        h = QHBoxLayout(self)
        h.setContentsMargins(11, 9, 11, 9)
        h.setSpacing(9)
        if screen.number is not None:
            badge = QLabel(str(screen.number))
            badge.setObjectName("Badge")
            badge.setFixedSize(24, 24)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            h.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel(screen.title)
        title.setObjectName("CardTitle")
        desc = QLabel(screen.summary)
        desc.setObjectName("CardDesc")
        desc.setWordWrap(True)
        desc.setMinimumWidth(60)
        desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        col.addWidget(title)
        col.addWidget(desc)
        h.addLayout(col, 1)
        chip = QLabel("جاهزة" if screen.built else "لسه ما اتبنتش")
        chip.setObjectName("ChipReady" if screen.built else "ChipSoon")
        h.addWidget(chip, 0, Qt.AlignmentFlag.AlignTop)
        if not screen.built:
            title.setStyleSheet("color:#5d6b76;")


class SectionCard(_Clickable):
    """كارت قسم: بيفتح أول شاشة في القسم، والقايمة الجانبية بتتفتح عليه."""

    def __init__(self, section, rows):
        super().__init__()
        self.setObjectName("Card")
        self.setFixedHeight(74)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        h = QHBoxLayout(self)
        h.setContentsMargins(11, 9, 11, 9)
        h.setSpacing(9)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel(section)
        title.setObjectName("CardTitle")
        desc = QLabel(SECTION_INFO.get(section, ""))
        desc.setObjectName("CardDesc")
        desc.setWordWrap(True)
        desc.setMinimumWidth(60)
        desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        col.addWidget(title)
        col.addWidget(desc)
        h.addLayout(col, 1)
        count = sum(len(screens) for _g, screens in rows)
        chip = QLabel(f"{count} شاشة")
        chip.setObjectName("ChipReady")
        h.addWidget(chip, 0, Qt.AlignmentFlag.AlignTop)


class HomePage(QWidget):
    open_screen = Signal(str, object)  # مفتاح الشاشة، رقم التبويب

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.stat_cards = []

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("HomeInner")
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(22, 18, 22, 22)
        self.lay.setSpacing(14)
        self.lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self.hello = QLabel()
        self.hello.setObjectName("PageTitle")
        self.lay.addWidget(self.hello)

        self.stats_row = QWidget()
        self.stats_lay = QHBoxLayout(self.stats_row)
        self.stats_lay.setContentsMargins(0, 0, 0, 0)
        self.stats_lay.setSpacing(9)
        self.lay.addWidget(self.stats_row)

        # التنبيهات (§7.6)
        from app.services import alerts
        try:
            items = alerts.all_alerts()
        except Exception:
            items = []
        head = QLabel("التنبيهات")
        head.setObjectName("SectionTitle")
        self.lay.addWidget(head)
        box = QFrame()
        box.setObjectName("Card")
        box_lay = QVBoxLayout(box)
        box_lay.setContentsMargins(12, 10, 12, 10)
        box_lay.setSpacing(4)
        if items:
            for _kind, title, detail, _key in items[:8]:
                line = QLabel(f"• {title} — {detail}")
                line.setObjectName("CardDesc")
                line.setWordWrap(True)
                box_lay.addWidget(line)
        else:
            empty = QLabel("مفيش تنبيهات دلوقتي.")
            empty.setObjectName("CardDesc")
            box_lay.addWidget(empty)
        self.lay.addWidget(box)

        head = QLabel("الأقسام")
        head.setObjectName("SectionTitle")
        self.lay.addWidget(head)
        grid = QGridLayout()
        grid.setSpacing(9)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        cards = 0
        for section, rows in nav_sections():
            rows = [(g, [s for s in screens
                         if not s.hidden and session.can_view(s.key)])
                    for g, screens in rows]
            rows = [(g, screens) for g, screens in rows if screens]
            if not rows:
                continue
            card = SectionCard(section, rows)
            first = rows[0][1][0].key
            card.clicked.connect(lambda k=first: self.open_screen.emit(k, None))
            grid.addWidget(card, cards // 2, cards % 2)
            cards += 1
        self.lay.addLayout(grid)

        note = QLabel(
            "المخزون بيتحسب باللوط: كل سطر شراء بيعمل لوط، والبيع بيختار اللوط. "
            "الخام بيروح المصبغة وبيرجع مصبوغ بتكلفته بعد الهدر، وكل فاتورة ليها "
            "رقم آلي ورقم فاتورة من عند المورد، والكشوف في تبويب التقارير.")
        note.setObjectName("Note")
        note.setWordWrap(True)
        self.lay.addWidget(note)

        self.refresh()

    def refresh(self):
        name = self.session.full_name or self.session.username
        self.hello.setText(f"أهلاً، {name}")

        while self.stats_lay.count():
            item = self.stats_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.stat_cards = []

        shown = [(k, t, cap, tab) for k, t, cap, tab in STATS
                 if self.session.can_view(k)]
        for key, table, caption, tab in shown:
            card = StatCard(caption)
            card.clicked.connect(lambda k=key, t=tab: self.open_screen.emit(k, t))
            try:
                card.set_value(codes_svc.count(table))
            except Exception:
                card.set_value(None)
            self.stats_lay.addWidget(card, 1)
            self.stat_cards.append(card)

        if not shown:
            hint = QLabel("مفيش صلاحية على أي شاشة أكواد. كلّم المدير.")
            hint.setObjectName("Hint")
            self.stats_lay.addWidget(hint, 1)
