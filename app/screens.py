"""بيانات الشاشات: القسم، الرقم، وهل الشاشة اتبنت ولا لسه.

دي المصدر الوحيد لقايمة الشاشات. auth.SCREENS بتتبني من هنا، فشاشة الصلاحيات
بتفضل متطابقة مع القوايم اللي المستخدم بيشوفها في البرنامج.
"""

APP_NAME = "نظام تجارة الأقمشة"
APP_TAGLINE = "تجارة الأقمشة بالجملة"

# أقسام القايمة الجانبية بالترتيب
SECTION_CODES = "الأكواد الأساسية"
SECTION_MOVE = "الحركة والمخازن"
SECTION_REPORTS = "التقارير"
SECTION_ADMIN = "الإدارة"
SECTION_PRICING = "التسعير"


class Screen:
    def __init__(self, key, title, section, number=None, built=True,
                 summary="", planned=()):
        self.key = key
        self.title = title
        self.section = section
        self.number = number
        self.built = built
        self.summary = summary
        self.planned = list(planned)


SCREENS = [
    Screen("products_colors", "المنتجات والألوان", SECTION_CODES, 1, True,
           "المنتج واللون، كل واحد في تبويب منفصل"),
    Screen("suppliers", "الموردين", SECTION_CODES, 2, True, "الاسم والتليفون"),
    Screen("customers", "العملاء", SECTION_CODES, 3, True, "الاسم والتليفون"),
    Screen("warehouses", "المخازن", SECTION_CODES, 4, True, "الاسم والعنوان"),
    Screen("dyehouses", "المصابغ", SECTION_CODES, 5, True, "الاسم والعنوان"),
    Screen("branches", "الفروع", SECTION_CODES, 6, True, "اسم الفرع"),
    Screen("sales_reps", "مناديب البيع", SECTION_CODES, 7, True, "الاسم والتليفون"),
    Screen("treasuries", "الخزائن", SECTION_CODES, None, True,
           "اسم الخزينة ونوعها: نقدية / شيكات / بنك"),
    Screen("expense_types", "أنواع المصروفات", SECTION_CODES, None, True,
           "زكاة، إيجار، غاز، كهرباء… المستخدم بيضيفها"),
    Screen("partners", "الشركاء", SECTION_CODES, None, True, "اسم الشريك"),

    Screen("po_ready", "أمر شراء منتج جاهز", SECTION_MOVE, 8, True,
           "شراء توبات جاهزة من المورد ودخولها مخزن، وكل سطر بياخد لوط"),
    Screen("po_raw", "أمر شراء خام", SECTION_MOVE, 9, True,
           "شراء خام من المورد وتوجيهه لمصبغة، وكل سطر بياخد لوط"),
    Screen("dye_receipt", "استلام من المصبغة", SECTION_MOVE, 10, True,
           "استلام اللوط من المصبغة وحساب التكلفة بعد الهدر"),
    Screen("sales_invoice", "فاتورة البيع", SECTION_MOVE, 11, True,
           "بيع المنتج الجاهز من لوط واحد في كل سطر"),

    Screen("ret_supplier_raw", "مرتجع للمورد — خام", SECTION_MOVE, 12, True,
           "رجوع خام للمورد من اللوط اللي عند المصبغة"),
    Screen("ret_supplier_ready", "مرتجع للمورد — جاهز", SECTION_MOVE, 13, True,
           "رجوع منتج جاهز للمورد من المخزن بتكلفة اللوط"),
    Screen("ret_customer", "مرتجع من العميل", SECTION_MOVE, 14, True,
           "رجوع بضاعة من العميل لنفس اللوط وبنفس تكلفته"),
    Screen("transfer_wh", "تحويل بين المخازن", SECTION_MOVE, 15, True,
           "نقل لوط أو جزء منه بين مخزنين بنفس التكلفة"),
    Screen("transfer_dye", "تحويل بين المصابغ", SECTION_MOVE, 16, True,
           "نقل لوط خام من مصبغة لمصبغة قبل الاستلام"),

    Screen("samples", "العينات", SECTION_MOVE, None, True,
           "عينة للعميل بالكيلو من لوط — بتتخصم من المخزن وتتقيّد تكلفة عينات"),

    Screen("receipts", "سند قبض", SECTION_MOVE, None, True,
           "تحصيل من عميل — نقدي أو بشيك يدخل الشيكات تحت التحصيل"),
    Screen("payments", "سند صرف", SECTION_MOVE, None, True,
           "دفع لمورد/مصبغة/شريك نقدي، أو خصم من المورد بدون حركة نقدية"),
    Screen("expenses", "المصروفات", SECTION_MOVE, None, True,
           "مصروف بنوعه وخزينته (إيجار، غاز، كهرباء…)"),
    Screen("partner_withdrawals", "سحب الشركاء", SECTION_MOVE, None, True,
           "سحب شريك من خزينة ويظهر في كشف حسابه"),
    Screen("cheques", "الشيكات", SECTION_MOVE, None, True,
           "متابعة الشيكات: تحصيل / تظهير لمورد / ارتداد، وتنبيه الاستحقاق"),

    Screen("opening", "الأرصدة الافتتاحية", SECTION_MOVE, None, True,
           "مخزون جاهز وخام عند المصابغ وأرصدة العملاء والموردين والمصابغ والخزائن"),
    Screen("import", "الاستيراد من Excel", SECTION_ADMIN, None, True,
           "قالب لكل نوع، معاينة وفحص، وبعدين تأكيد — كله في معاملة واحدة"),

    Screen("financials", "القوائم المالية", SECTION_REPORTS, None, True,
           "ميزان المراجعة وقائمة الدخل والميزانية مع تصدير Excel"),

    Screen("reports", "كشوف الحساب والمخازن", SECTION_REPORTS, None, True,
           "كشوف الموردين والمصابغ والعملاء والمناديب وحركة المخازن"),
    Screen("stock_inquiry", "استعلام المخزون", SECTION_REPORTS, None, True,
           "الكيلو والعدد لكل صنف/لون/مخزن بدل الجرد، مع تصدير Excel"),
    Screen("lot_card", "كارت اللوط", SECTION_REPORTS, None, True,
           "تاريخ اللوط كامل بالترتيب: الشراء، المخزن، البيع، المرتجعات، التحويلات"),

    Screen("users_admin", "المستخدمون والصلاحيات", SECTION_ADMIN, None, True,
           "المستخدمين والأدوار وصلاحيات كل شاشة"),
    Screen("pricing_raw", "تسعير الخام", SECTION_PRICING, None, True,
           "أوامر شراء الخام اللي وصلت ولسه ما اتسعرتش — شغل المحاسبة"),
    Screen("pricing_ready", "تسعير الجاهز", SECTION_PRICING, None, True,
           "الجاهز اللي دخل المخزن ولسه ما اتسعرش — شغل المحاسبة"),
    Screen("pricing_dye", "تسعير المسابك", SECTION_PRICING, None, True,
           "الشغل اللي رجع من المصبغة ولسه ما اتسعرش — شغل المحاسبة"),
    Screen("settings", "إعدادات البرنامج", SECTION_ADMIN, None, True,
           "اسم الشركة والعملة وسياسة الشيك المرتجع والمخزن الافتراضي وتاريخ القفل"),
]

BY_KEY = {s.key: s for s in SCREENS}


def section_order():
    return [SECTION_CODES, SECTION_MOVE, SECTION_REPORTS, SECTION_PRICING,
            SECTION_ADMIN]


def in_section(section):
    return [s for s in SCREENS if s.section == section]
