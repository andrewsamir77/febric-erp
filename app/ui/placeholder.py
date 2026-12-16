"""شاشة مؤقتة للشاشات اللي لسه ما اتبنتش: بتورّي الحقول المتفق عليها."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)


class PlannedScreen(QWidget):
    def __init__(self, screen):
        super().__init__()
        self.screen = screen
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel(screen.title)
        title.setObjectName("PageTitle")
        top.addWidget(title)
        chip = QLabel("لسه ما اتبنتش")
        chip.setObjectName("ChipSoon")
        top.addWidget(chip, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        lay.addLayout(top)

        sub = QLabel(screen.summary)
        sub.setObjectName("Hint")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        box = QFrame()
        box.setObjectName("Card")
        box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        box_lay = QVBoxLayout(box)
        box_lay.setContentsMargins(16, 14, 16, 14)
        box_lay.setSpacing(7)
        head = QLabel("اللي اتفقنا إن الشاشة دي تعمله")
        head.setObjectName("SectionTitle")
        box_lay.addWidget(head)
        for item in screen.planned:
            row = QLabel("•  " + item)
            row.setWordWrap(True)
            box_lay.addWidget(row)
        lay.addWidget(box)

        note = QLabel(
            "الشاشة دي متسجلة في الصلاحيات وجاهزة للبناء، لكن لسه ما اتبنتش. "
            "حقولها فوق هي اللي هنبنيها بيها في المرحلة الجاية.")
        note.setObjectName("Note")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
