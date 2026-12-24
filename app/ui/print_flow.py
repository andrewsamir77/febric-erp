"""سؤال «عايز تطبع؟» بعد الحفظ، وفتح المستند/الملصقات للمستخدم.

الطباعة على طابعة الجهاز نفسه: بنطلع PDF بالمقاس (A4 للمستند، 7×10 سم للملصق)
وبنفتحه في برنامج العرض الافتراضي، والمستخدم بيطبع من عنده. كده التصميم مستقل
عن موديل الطابعة (زي ما المواصفات طلبت)، ولما يتحدد موديل طابعة الملصقات يتضاف
محرك ليها.
"""

import os
import tempfile

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from app.ui import printing


def ask(parent):
    """بيرجع True لو المستخدم قال «عايز أطبع»."""
    answer = QMessageBox.question(
        parent, "طباعة", printing.print_hint(),
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Yes)
    return answer == QMessageBox.StandardButton.Yes


def build_documents(title, header_pairs, columns, rows, totals=None, labels=None,
                    folder=None):
    """بيكتب ملفات PDF ويرجع مساراتها. (منفصل عن السؤال علشان يتختبر)."""
    folder = folder or tempfile.mkdtemp(prefix="fabric_print_")
    os.makedirs(folder, exist_ok=True)
    safe = "".join(ch for ch in title if ch not in '\\/:*?"<>|').strip() or "document"
    doc_path = os.path.join(folder, safe + ".pdf")
    printing.document_pdf(doc_path, title, printing.shop_name(), header_pairs,
                          columns, rows, totals)
    paths = [doc_path]
    for lot in labels or []:
        lot_no, product, color, kilos, count = lot[:5]
        price = lot[5] if len(lot) > 5 else None
        label_path = os.path.join(folder, f"labels_{str(lot_no).replace('/', '-')}.pdf")
        printing.labels_pdf(label_path, lot_no, product, color, kilos, count,
                            price=price)
        paths.append(label_path)
    return paths


def open_files(paths):
    for path in paths:
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    return paths


def reprint(parent, title, header_pairs, columns, rows, totals=None):
    """إعادة طباعة مستند محفوظ من وضع الاستفسار (§6.2) — بدون سؤال، المستخدم طلبها."""
    try:
        paths = build_documents(title, header_pairs, columns, rows, totals)
    except Exception as ex:
        QMessageBox.warning(parent, "تنبيه", f"تعذر تجهيز الطباعة:\n{ex}")
        return []
    return open_files(paths)


def after_save(parent, title, header_pairs, columns, rows, totals=None, labels=None):
    """السؤال ثم الطباعة. بيرجع المسارات اللي اتفتحت (أو [])."""
    if not ask(parent):
        return []
    try:
        paths = build_documents(title, header_pairs, columns, rows, totals, labels)
    except Exception as ex:
        QMessageBox.warning(parent, "تنبيه", f"تعذر تجهيز الطباعة:\n{ex}")
        return []
    open_files(paths)
    return paths
