"""كومبو بيكتب فيه ويصفّي — بالاسم أو بالكود.

كل اختيارات البرنامج بقت من النوع ده: العميل عنده أصناف وعملاء ومصابغ كتير،
ومش معقول يقعد يدوّر في لستة طويلة. تكتب جزء من الاسم أو الكود، اللستة
بتتصفّى، وتختار بالأسهم والإنتر. الشكل والسلوك زي الكومبو العادي بالظبط:
currentData / findData / setCurrentIndex كلها شغالة زي ما هي.
"""

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtWidgets import QComboBox, QCompleter


class _Filter(QSortFilterProxyModel):
    """بيصفّي على اسم العنصر أو على الكود اللي مخزّن جواه."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.prefix = ""

    def set_prefix(self, text):
        self.prefix = (text or "").strip().lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        if not self.prefix:
            return True
        model = self.sourceModel()
        if model is None:
            return True
        idx = model.index(row, 0, parent)
        name = str(idx.data(Qt.ItemDataRole.DisplayRole) or "").lower()
        code = str(idx.data(Qt.ItemDataRole.UserRole) or "").lower()
        return self.prefix in name or self.prefix in code


class SearchCombo(QComboBox):
    """QComboBox بيكتب فيه وبيصفّي. بيشتغل زي العادي لو محدش كتب حاجة."""

    def __init__(self, parent=None, placeholder="اكتب للبحث...", allow_new=False):
        super().__init__(parent)
        # allow_new: يسمح بنص مش موجود في اللستة (زي اسم عميل جديد) ومايرجعوش
        self.allow_new = allow_new
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMaxVisibleItems(20)
        self.lineEdit().setPlaceholderText(placeholder)
        self._proxy = _Filter(self)
        self._proxy.setSourceModel(self.model())
        self._completer = QCompleter(self._proxy, self)
        self._completer.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setMaxVisibleItems(20)
        self.setCompleter(self._completer)
        self._last_valid = -1
        self._fit_width()
        self._completer.activated[QModelIndex].connect(self._pick)
        self.lineEdit().textEdited.connect(self._typed)
        self.lineEdit().editingFinished.connect(self._commit)
        self.currentIndexChanged.connect(self._remember)

    # ---------- العرض ----------
    def _fit_width(self):
        """يوسّع الكومبو على قد أطول نص فيه، علشان مفيش نص يتقص."""
        fm = self.fontMetrics()
        need = fm.horizontalAdvance(self.lineEdit().placeholderText() or "") + 64
        for i in range(self.count()):
            need = max(need, fm.horizontalAdvance(self.itemText(i)) + 64)
        need = min(need, 260)
        if need > self.minimumWidth():
            self.setMinimumWidth(need)

    def addItem(self, *args, **kwargs):
        super().addItem(*args, **kwargs)
        self._fit_width()

    def addItems(self, texts):
        super().addItems(texts)
        self._fit_width()

    # ---------- البحث ----------
    def _typed(self, text):
        self._proxy.set_prefix(text)

    def _remember(self, idx):
        if idx >= 0:
            self._last_valid = idx
        self._fit_width()

    def _find(self, text):
        """أول عنصر مطابق: الاسم بالظبط، وبعده الكود بالظبط، وبعده أي جزء من الاسم."""
        low = text.strip().lower()
        if not low:
            return -1
        for i in range(self.count()):
            if self.itemText(i).strip().lower() == low:
                return i
        for i in range(self.count()):
            if str(self.itemData(i) or "").lower() == low:
                return i
        for i in range(self.count()):
            if low in self.itemText(i).lower():
                return i
        return -1

    def _pick(self, idx):
        """اختار عنصر من اللستة المصفّاة."""
        if not idx.isValid():
            return
        src = self._proxy.mapToSource(idx)
        if src.isValid():
            self.setCurrentIndex(src.row())

    def _commit(self):
        """لو كتب نص وخرج من الخانة: نطبّقه لو ليه مطابقة، وإلا نرجّع الاختيار القديم."""
        text = self.lineEdit().text().strip()
        row = self._find(text) if text else -1
        if row < 0 and self.allow_new and text:
            # اسم جديد مش متسجل: بنسيبه مكتوب زي ما هو
            self.setCurrentIndex(-1)
            self.lineEdit().setText(text)
            self._proxy.set_prefix("")
            return
        if row < 0:
            row = self._last_valid
        if row < 0:
            row = 0 if self.count() else -1
        if row != self.currentIndex():
            self.setCurrentIndex(row)
        self.lineEdit().setText(self.itemText(row) if row >= 0 else "")
        self._proxy.set_prefix("")

    # ---------- سلوك زي الكومبو العادي ----------
    def showPopup(self):
        self._proxy.set_prefix("")
        super().showPopup()
