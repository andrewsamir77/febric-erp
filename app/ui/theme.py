"""الشكل العام للبرنامج: الألوان والاستايل والخط."""

import os

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _asset(name):
    """مسار الأصل (صورة). بيرجع نص فاضي لو الملف مش موجود.

    مهم: لو الأصل مش موجود (نسخة مجمّعة ناسية الملفات مثلًا) لازم نشيل خاصية
    الصورة من الاستايل، وإلا Qt بيرسم أيقونة سوداء مربعة مكانها.
    """
    path = os.path.join(ASSETS, name)
    if not os.path.exists(path):
        return ""
    return path.replace("\\", "/")

INK = "#14212b"
MUTED = "#6b7a86"
LINE = "#e3e8ec"
BG = "#f4f6f8"
SIDEBAR = "#17313b"
SIDEBAR_HOVER = "#1e424f"
SIDEBAR_SEL = "#24596a"
GOLD = "#c99a2e"
GREEN = "#1e8e5a"
AMBER = "#b06a12"

FONT_FAMILIES = ["Segoe UI", "Noto Sans Arabic", "Tahoma", "DejaVu Sans"]

AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
             "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def arabic_date(d):
    # dayOfWeek: الاثنين = 1 ... الأحد = 7
    return f"{AR_DAYS[d.dayOfWeek() - 1]} {d.day()} {AR_MONTHS[d.month() - 1]} {d.year()}"


QSS = f"""
QWidget {{ color: {INK}; font-size: 13px; }}
QMainWindow, QWidget#Body {{ background: {BG}; }}
QDialog {{ background: #ffffff; }}

/* ===== الهيدر ===== */
QFrame#Header {{ background: #ffffff; border-bottom: 1px solid {LINE}; }}
QLabel#AppTitle {{ font-size: 19px; font-weight: 700; color: {INK}; }}
QLabel#AppTagline {{ font-size: 11px; color: {MUTED}; }}
QLabel#Logo {{ background: {SIDEBAR}; color: #f0d9a8; border-radius: 10px;
               font-size: 21px; font-weight: 700; }}
QLabel#DateLabel {{ color: {MUTED}; font-size: 12px; }}
QLabel#UserChip {{ background: #eef3f5; border: 1px solid #dde5e9;
                   border-radius: 15px; padding: 6px 14px; font-size: 12px; }}

/* ===== القايمة الجانبية ===== */
QFrame#Sidebar {{ background: {SIDEBAR}; }}
QFrame#Sidebar QListWidget {{ background: transparent; border: none; outline: none; }}
QFrame#Sidebar QListWidget::item {{ color: #cfe0e6; padding: 9px 12px;
                                   border-radius: 8px; margin: 1px 8px; }}
QFrame#Sidebar QListWidget::item:selected {{ background: {SIDEBAR_SEL}; color: #ffffff; }}
QFrame#Sidebar QListWidget::item:hover {{ background: {SIDEBAR_HOVER}; }}
QLabel#SidebarFoot {{ color: #7fa3b0; font-size: 10px; }}

/* ===== الكروت ===== */
QFrame#Card {{ background: #ffffff; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#Card:hover {{ border: 1px solid #b9cbd3; background: #fbfdfd; }}
QLabel#Badge {{ background: {SIDEBAR}; color: #f0d9a8; border-radius: 13px;
                font-size: 12px; font-weight: 700; }}
QLabel#CardTitle {{ font-size: 13px; font-weight: 700; }}
QLabel#CardDesc {{ font-size: 11px; color: {MUTED}; }}
QLabel#ChipReady {{ background: #e6f4ec; color: {GREEN}; border-radius: 9px;
                    padding: 2px 9px; font-size: 10px; }}
QLabel#ChipSoon {{ background: #fdf0dd; color: {AMBER}; border-radius: 9px;
                   padding: 2px 9px; font-size: 10px; }}
QFrame#Stat {{ background: #ffffff; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#Stat:hover {{ border: 1px solid #b9cbd3; }}
QLabel#StatValue {{ font-size: 20px; font-weight: 700; color: {SIDEBAR}; }}
QLabel#StatCaption {{ font-size: 11px; color: {MUTED}; }}

QLabel#PageTitle {{ font-size: 17px; font-weight: 700; }}
QLabel#SectionTitle {{ font-size: 12px; font-weight: 700; color: {MUTED}; }}
QLabel#Hint {{ font-size: 13px; color: {MUTED}; line-height: 150%; }}
QLabel#Note {{ background: #f7fafb; border: 1px solid {LINE}; border-radius: 8px;
               padding: 10px 12px; font-size: 13px; color: {MUTED}; }}

/* ===== عناصر الإدخال ===== */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox {{
    background: #ffffff; border: 1px solid #ccd6dc; border-radius: 7px;
    padding: 6px 9px; min-height: 18px; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {SIDEBAR_SEL}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center left;
    width: 20px; border: none; background: transparent; }}
QComboBox::down-arrow {{ image: url(@ARROW@); width: 14px; height: 8px; }}
QDateEdit {{ padding-right: 6px; }}
QDateEdit::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 18px; border: none; background: transparent; }}
QDateEdit::down-arrow {{ image: url(@ARROW@); width: 12px; height: 7px; }}
QPushButton {{ background: #ffffff; border: 1px solid #ccd6dc; border-radius: 7px;
               padding: 7px 16px; }}
QPushButton:hover {{ background: #f2f7f8; border: 1px solid #a9bfc8; }}
QPushButton:pressed {{ background: #e6eef1; }}
QPushButton:disabled {{ color: #a9b4bb; background: #f4f6f7; }}
QPushButton#Primary {{ background: {SIDEBAR_SEL}; border: 1px solid {SIDEBAR_SEL};
                       color: #ffffff; font-weight: 700; }}
QPushButton#Primary:hover {{ background: #2c6b7e; }}

QTabWidget::pane {{ border: 1px solid {LINE}; border-radius: 8px; background: #ffffff;
                    top: -1px; }}
QTabBar::tab {{ background: #eef2f4; border: 1px solid {LINE}; border-bottom: none;
                padding: 6px 11px; margin-left: 2px; font-size: 12px;
                border-top-right-radius: 8px; border-top-left-radius: 8px; }}
QTabBar::scroller {{ width: 22px; }}
QTabBar::tab:selected {{ background: #ffffff; font-weight: 700; }}

QTableWidget {{ background: #ffffff; border: 1px solid {LINE}; border-radius: 8px;
                gridline-color: #eef2f4; alternate-background-color: #fafcfd; }}
QHeaderView::section {{ background: #eef2f4; border: none; border-bottom: 1px solid {LINE};
                        padding: 7px 6px; font-weight: 700; font-size: 12px; }}
QTableWidget::item {{ padding: 4px 6px; }}
QTableWidget::item:selected {{ background: #dcebee; color: {INK}; }}
QListWidget {{ background: #ffffff; border: 1px solid {LINE}; border-radius: 8px; }}
QScrollArea {{ border: none; background: transparent; }}
QWidget#HomeInner {{ background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: #eef3f5; height: 14px; margin: 0;
                         border-top: 1px solid {LINE}; }}
QScrollBar::handle:horizontal {{ background: #8fa9b4; border-radius: 7px;
                                 min-width: 40px; }}
QScrollBar::handle:horizontal:hover {{ background: #6f8d9a; }}
QScrollBar::handle:vertical {{ background: #c4d2d8; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QCheckBox {{ spacing: 6px; }}
QStatusBar {{ background: #ffffff; border-top: 1px solid {LINE}; color: {MUTED};
              font-size: 11px; }}
"""


def qss():
    """الاستايل مع مسارات أيقونات الأسهم (بتتظبط حسب مكان الملفات)."""
    import re
    text = (QSS
            .replace("@ARROW@", _asset("arrow_down.png"))
            .replace("@SPINUP@", _asset("spin_up.png"))
            .replace("@SPINDOWN@", _asset("spin_down.png")))
    # أي صورة مش موجودة بنشيل سطرها بدل ما Qt يرسم مربع أسود
    return re.sub(r'[ \t]*image:\s*url\(""\)\s*;', "", text)
