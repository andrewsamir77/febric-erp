"""النافذة الرئيسية: هيدر + قايمة جانبية بالأقسام + الشاشة الرئيسية."""

from PySide6.QtCore import QDate, QSize, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QPushButton, QStackedWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from app.screens import (APP_NAME, APP_TAGLINE, BY_KEY, SCREENS,
                         nav_sections)
from app.services import context
from app.ui.admin_screens import UsersAdminScreen
from app.ui.code_screen import CodeWidget, ProductColorScreen, TreasuryWidget
from app.ui.dye_receipt_screen import DyeReceiptScreen
from app.ui.home import HomePage
from app.ui.lot_card_screen import LotCardScreen
from app.ui.pricing_screen import PricingScreen
from app.ui.settings_screen import SettingsScreen
from app.ui.purchase_screen import PurchaseScreen
from app.ui.reports import ReportsScreen
from app.ui.returns_screens import CustomerReturnScreen, SupplierReturnScreen
from app.ui.transfer_screens import DyeTransferScreen, WarehouseTransferScreen
from app.ui.sales_screen import SalesScreen
from app.ui.stock_inquiry_screen import StockInquiryScreen
from app.ui.placeholder import PlannedScreen
from app.ui.theme import arabic_date

NAME = ("name", "الاسم")
PHONE = ("phone", "التليفون")
ADDRESS = ("address", "العنوان")
MIN_KILOS = ("min_kilos", "الحد الأدنى (كيلو)")
CREDIT_LIMIT = ("credit_limit", "حد الائتمان (ج.م)")
DYE_BASIS = ("dye_basis", "أساس الصباغة", [("raw", "خام"), ("ready", "مجهز")])

CODE_DEFS = {
    "suppliers": ("suppliers", [NAME, PHONE]),
    "customers": ("customers", [NAME, PHONE, CREDIT_LIMIT]),
    "warehouses": ("warehouses", [NAME, ADDRESS]),
    "dyehouses": ("dyehouses", [NAME, ADDRESS, DYE_BASIS]),
    "branches": ("branches", [NAME]),
    "sales_reps": ("sales_reps", [NAME, PHONE]),
    "expense_types": ("expense_types", [NAME]),
    "partners": ("partners", [NAME]),
    "yarns": ("yarns", [NAME, ("kind", "النوع",
                               [("قطن", "قطن"), ("بوليستر", "بوليستر"),
                                ("مخلوط", "مخلوط"), ("فيسكوز", "فيسكوز")]),
                        ("unit", "الوحدة", [("كيلو", "كيلو"), ("كونة", "كونة")]),
                        ("notes", "ملاحظات")]),
    "factories": ("factories", [NAME, ("kind", "نوع التصنيع",
                                       [("weaving", "نسيج"), ("shaping", "تشكيل"),
                                        ("finishing", "تجهيز")]),
                                ADDRESS]),
}

HOME_KEY = "__home__"


class MainWindow(QMainWindow):
    logout_requested = Signal()

    def __init__(self, session):
        super().__init__()
        self.session = session
        # المستخدم الحالي للخدمات (سجل التدقيق بيسجل مين عمل إيه)
        context.set_user(session)
        from app import trial as _trial
        _suffix = f" — {_trial.banner()}" if _trial.is_trial() else ""
        self.setWindowTitle(
            f"{APP_NAME} — {session.full_name or session.username} "
            f"({session.role_name}){_suffix}")
        self.resize(1280, 800)

        body = QWidget()
        body.setObjectName("Body")
        root = QVBoxLayout(body)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.build_header())

        middle = QWidget()
        mid = QHBoxLayout(middle)
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        self.stack = QStackedWidget()
        mid.addWidget(self.build_sidebar())
        mid.addWidget(self.stack, 1)
        root.addWidget(middle, 1)
        self.setCentralWidget(body)

        self.statusBar().showMessage(
            f"متصل بالسيرفر — {session.username} / {session.role_name}")

        self.keys, self.pages = [], {}
        self.home = HomePage(session)
        self.home.open_screen.connect(self.open_screen)
        self.pages[HOME_KEY] = self.home
        self.stack.addWidget(self.home)
        self.keys.append(HOME_KEY)
        self.nav.setCurrentItem(self.key_items[HOME_KEY][0])

    # ---------- الهيدر ----------
    def build_header(self):
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(66)
        h = QHBoxLayout(header)
        h.setContentsMargins(18, 10, 18, 10)
        h.setSpacing(12)

        logo = QLabel("أ")
        logo.setObjectName("Logo")
        logo.setFixedSize(44, 44)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        t = QLabel(APP_NAME)
        t.setObjectName("AppTitle")
        s = QLabel(APP_TAGLINE)
        s.setObjectName("AppTagline")
        titles.addWidget(t)
        titles.addWidget(s)
        h.addLayout(titles)
        h.addStretch(1)

        date = QLabel(arabic_date(QDate.currentDate()))
        date.setObjectName("DateLabel")
        h.addWidget(date)

        user = QLabel(f"{self.session.full_name or self.session.username}"
                      f"  •  {self.session.role_name}")
        user.setObjectName("UserChip")
        h.addWidget(user)

        out = QPushButton("خروج")
        out.clicked.connect(self.logout_requested.emit)
        h.addWidget(out)
        return header

    # ---------- القايمة ----------
    def build_sidebar(self):
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(258)
        v = QVBoxLayout(side)
        v.setContentsMargins(0, 12, 0, 10)
        v.setSpacing(8)

        self.nav = QTreeWidget()
        self.nav.setHeaderHidden(True)
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nav.setIndentation(14)
        self.nav.setExpandsOnDoubleClick(False)
        v.addWidget(self.nav, 1)

        foot = QLabel("المرحلة 1 — الأساس والأكواد")
        foot.setObjectName("SidebarFoot")
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(foot)

        self.key_items = {}
        self.nav.addTopLevelItem(self._nav_home())

        for section, rows in nav_sections():
            shown = []
            for group, screens in rows:
                visible = [s for s in screens
                           if not s.hidden and self.session.can_view(s.key)]
                if visible:
                    shown.append((group, visible))
            if not shown:
                continue
            self.nav.addTopLevelItem(self._nav_section(section, shown))

        self.nav.currentItemChanged.connect(self.on_nav)
        return side

    def _nav_home(self):
        item = QTreeWidgetItem(["الرئيسية"])
        item.setData(0, Qt.ItemDataRole.UserRole, HOME_KEY)
        f = QFont()
        f.setBold(True)
        item.setFont(0, f)
        self.key_items[HOME_KEY] = [item]
        return item

    def _nav_section(self, section, rows):
        """قسم في القايمة: بيفتح على شاشته الفرعية (مجموعات + شاشات)."""
        top = QTreeWidgetItem([section])
        top.setFlags(top.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        f = QFont()
        f.setPointSize(10)
        f.setBold(True)
        top.setFont(0, f)
        for group, screens in rows:
            parent = top
            if group:
                g = QTreeWidgetItem([group])
                g.setFlags(g.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                gf = QFont()
                gf.setPointSize(9)
                gf.setBold(True)
                g.setFont(0, gf)
                g.setForeground(0, Qt.GlobalColor.gray)
                parent.addChild(g)
                parent = g
            for s in screens:
                item = QTreeWidgetItem([s.title])
                item.setData(0, Qt.ItemDataRole.UserRole, s.key)
                parent.addChild(item)
                self.key_items.setdefault(s.key, []).append(item)
        top.setExpanded(False)
        return top

    def expand_section_of(self, key):
        """بيفتح القسم اللي فيه الشاشة علشان المستخدم يشوف مكانه."""
        for item in self.key_items.get(key, []):
            parent = item.parent()
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()

    # ---------- التنقل ----------
    def on_nav(self, current, previous=None):
        if current is None:
            return
        key = current.data(0, Qt.ItemDataRole.UserRole)
        if not key:
            # ضغط على اسم قسم: يفتح/يقفل الفرع
            current.setExpanded(not current.isExpanded())
            return
        self.show_key(key)

    def show_key(self, key):
        if key not in self.pages:
            self.pages[key] = self.build(key)
            self.stack.addWidget(self.pages[key])
        elif hasattr(self.pages[key], "refresh"):
            self.pages[key].refresh()
        self.stack.setCurrentWidget(self.pages[key])

    def open_screen_with(self, key, payload):
        """فتح شاشة ومعاها بيانات (تحويل أمر تخطيط لفاتورة بيع)."""
        self.open_screen(key)
        page = self.pages.get(key)
        if page is not None and hasattr(page, "prefill_from_order"):
            page.prefill_from_order(payload)

    def open_screen(self, key, tab=None):
        items = self.key_items.get(key) or []
        if items:
            self.expand_section_of(key)
            self.nav.setCurrentItem(items[0])
            self.show_key(key)
        else:
            self.show_key(key)
        page = self.pages.get(key)
        if tab is not None and hasattr(page, "setCurrentIndex"):
            page.setCurrentIndex(tab)

    def build(self, key):
        page = self.build_page(key)
        lay = page.layout()
        if lay is not None:
            lay.setContentsMargins(18, 14, 18, 14)
        return page

    def build_page(self, key):
        if key == "codes_home":
            from app.ui.codes_home import CodesHome
            return CodesHome(self.session, self.build)
        from app import trial as _trial
        if _trial.blocked(key):
            from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.addStretch(1)
            lab = QLabel("الشاشة دي مش متاحة في النسخة التجريبية.")
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lab.setObjectName("SectionTitle")
            lay.addWidget(lab)
            lay.addStretch(1)
            return page
        screen = BY_KEY.get(key)
        if screen is not None and not screen.built:
            return PlannedScreen(screen)
        edit = self.session.can_edit(key)
        if key == "products_colors":
            return ProductColorScreen(edit)
        if key in CODE_DEFS:
            table, fields = CODE_DEFS[key]
            return CodeWidget(table, fields, edit)
        if key == "users_admin":
            return UsersAdminScreen(self.session)
        if key == "pricing_raw":
            return PricingScreen("raw", self.session)
        if key == "pricing_ready":
            return PricingScreen("ready", self.session)
        if key == "pricing_dye":
            return PricingScreen("dye", self.session)
        if key == "settings":
            return SettingsScreen(self.session)
        if key == "po_ready":
            return PurchaseScreen("ready", self.session)
        if key == "po_raw":
            return PurchaseScreen("raw", self.session)
        if key == "dye_receipt":
            return DyeReceiptScreen(self.session)
        if key == "sales_invoice":
            return SalesScreen(self.session)
        if key == "ret_supplier_raw":
            return SupplierReturnScreen("raw", self.session)
        if key == "ret_supplier_ready":
            return SupplierReturnScreen("ready", self.session)
        if key == "ret_customer":
            return CustomerReturnScreen(self.session)
        if key == "transfer_wh":
            return WarehouseTransferScreen(self.session)
        if key == "transfer_dye":
            return DyeTransferScreen(self.session)
        if key in ("receipts", "payments", "expenses", "partner_withdrawals",
                   "cheques"):
            from app.ui import cash_screens
            return {
                "receipts": cash_screens.ReceiptScreen,
                "payments": cash_screens.PaymentScreen,
                "expenses": cash_screens.ExpenseScreen,
                "partner_withdrawals": cash_screens.PartnerWithdrawalScreen,
                "cheques": cash_screens.ChequesScreen,
            }[key](self.session)
        if key == "financials":
            from app.ui.financial_screen import FinancialScreen
            return FinancialScreen(self.session)
        if key == "opening":
            from app.ui.opening_screen import OpeningScreen
            return OpeningScreen(self.session)
        if key == "import":
            from app.ui.opening_screen import ImportScreen
            return ImportScreen(self.session)
        if key == "samples":
            from app.ui.sample_screen import SampleScreen
            return SampleScreen(self.session)
        if key == "yarn_purchase":
            from app.ui.yarn_screens import YarnPurchaseScreen
            return YarnPurchaseScreen(self.session)
        if key == "yarn_issue":
            from app.ui.yarn_screens import YarnMoveScreen
            return YarnMoveScreen("issue", self.session)
        if key == "yarn_return":
            from app.ui.yarn_screens import YarnMoveScreen
            return YarnMoveScreen("return", self.session)
        if key == "yarn_balance":
            from app.ui.yarn_screens import YarnBalanceScreen
            return YarnBalanceScreen(self.session)
        if key == "shaping_send":
            from app.ui.shaping_screens import ShapingSendScreen
            return ShapingSendScreen(self.session)
        if key == "shaping_receipt":
            from app.ui.shaping_screens import ShapingReceiptScreen
            return ShapingReceiptScreen(self.session)
        if key == "shaping_pricing":
            from app.ui.shaping_screens import ShapingPricingScreen
            return ShapingPricingScreen(self.session)
        if key == "stock_adjustment":
            from app.ui.adjustment_screen import AdjustmentScreen
            return AdjustmentScreen(self.session)
        if key == "stock_revaluation":
            from app.ui.revaluation_screen import RevaluationScreen
            return RevaluationScreen(self.session)
        if key == "raw_finishing":
            from app.ui.transfer_screens import DyeTransferScreen as _RawTransfer
            return _RawTransfer(self.session)
        if key == "dye_update":
            from app.ui.small_ops_screens import DyeUpdateScreen
            return DyeUpdateScreen(self.session)
        if key == "lot_edit":
            from app.ui.small_ops_screens import LotEditScreen
            return LotEditScreen(self.session)
        if key == "plan_orders":
            from app.ui.plan_screen import PlanScreen
            return PlanScreen(self.session, navigate=self.open_screen_with)
        if key == "mfg_order":
            from app.ui.mfg_screens import MfgOrderScreen
            return MfgOrderScreen(self.session)
        if key == "mfg_receipt":
            from app.ui.mfg_screens import MfgReceiptScreen
            return MfgReceiptScreen(self.session)
        if key == "mfg_return":
            from app.ui.mfg_screens import MfgReturnScreen
            return MfgReturnScreen(self.session)
        if key == "mfg_pricing":
            from app.ui.mfg_screens import MfgPricingScreen
            return MfgPricingScreen(self.session)
        if key == "yarn_pricing":
            from app.ui.yarn_screens import YarnPricingScreen
            return YarnPricingScreen(self.session)
        if key == "stock_inquiry":
            return StockInquiryScreen(self.session)
        if key in ("stock_lot_ready", "stock_lot_raw", "stock_total_ready",
                   "stock_total_raw", "stock_value_ready", "stock_value_raw"):
            from app.ui.stock_screens import StockByLotScreen, StockTotalScreen
            from app.ui.stock_value_screen import StockValueScreen
            stage = "raw" if key.endswith("_raw") else "ready"
            if key.startswith("stock_lot_"):
                return StockByLotScreen(self.session, stage)
            if key.startswith("stock_total_"):
                return StockTotalScreen(self.session, stage)
            return StockValueScreen(self.session, stage)
        if key == "treasuries":
            return TreasuryWidget(edit)
        if key == "extra_reports":
            from app.ui.extra_reports_screen import ExtraReportsScreen
            return ExtraReportsScreen(self.session)
        if key == "reports":
            return ReportsScreen()
        if key == "lot_card":
            return LotCardScreen(self.session)
        return PlannedScreen(screen)
