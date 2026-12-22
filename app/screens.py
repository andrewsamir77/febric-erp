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
                 summary="", planned=(), hidden=False):
        self.key = key
        self.title = title
        self.section = section
        self.number = number
        self.built = built
        self.summary = summary
        self.planned = list(planned)
        # hidden: الشاشة موجودة وصلاحياتها شغالة، بس مش ظاهرة في القايمة —
        # بتتفتح من شاشة أب زي «تكويد»
        self.hidden = hidden


# شاشات التكويد: بتتفتح كلها من «تكويد» مش من القايمة
CODE_SCREENS = ("products_colors", "suppliers", "customers", "warehouses",
                "dyehouses", "branches", "sales_reps", "treasuries",
                "expense_types", "partners", "yarns", "factories")

SCREENS = [
    Screen("codes_home", "تكويد", SECTION_CODES, 1, True,
           "كل شاشات التكويد من مكان واحد: أصناف وألوان، عملاء، موردين، مخازن، "
           "مصابغ، فروع، خيوط…"),
    Screen("products_colors", "المنتجات والألوان", SECTION_CODES, 1, True,
           "المنتج واللون، كل واحد في تبويب منفصل", hidden=True),
    Screen("suppliers", "الموردين", SECTION_CODES, 2, True, "الاسم والتليفون",
           hidden=True),
    Screen("customers", "العملاء", SECTION_CODES, 3, True, "الاسم والتليفون",
           hidden=True),
    Screen("warehouses", "المخازن", SECTION_CODES, 4, True, "الاسم والعنوان",
           hidden=True),
    Screen("dyehouses", "المصابغ", SECTION_CODES, 5, True, "الاسم والعنوان",
           hidden=True),
    Screen("branches", "الفروع", SECTION_CODES, 6, True, "اسم الفرع", hidden=True),
    Screen("sales_reps", "مناديب البيع", SECTION_CODES, 7, True, "الاسم والتليفون",
           hidden=True),
    Screen("treasuries", "الخزائن", SECTION_CODES, None, True,
           "اسم الخزينة ونوعها: نقدية / شيكات / بنك", hidden=True),
    Screen("expense_types", "أنواع المصروفات", SECTION_CODES, None, True,
           "زكاة، إيجار، غاز، كهرباء… المستخدم بيضيفها", hidden=True),
    Screen("partners", "الشركاء", SECTION_CODES, None, True, "اسم الشريك",
           hidden=True),
    Screen("yarns", "الخيوط", SECTION_CODES, 19, True,
           "النمرة ونوعها والوحدة، وإيقاف/تفعيل", hidden=True),
    Screen("factories", "جهات التصنيع", SECTION_CODES, None, True,
           "مصانع النسيج والتشكيل والتجهيز اللي بتاخد خيوط عهدة", hidden=True),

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

    Screen("yarn_purchase", "شراء خيوط", SECTION_MOVE, 20, True,
           "وارد خيوط بالمخزن: كيلو وكونات وسعر الكيلو، والسعر بيتحدد في التسعير"),
    Screen("yarn_issue", "صرف خيوط للتصنيع", SECTION_MOVE, 21, True,
           "خروج الخيط من المخزن ودخول عهدة عند جهة التصنيع — بدون قيد"),
    Screen("yarn_return", "مرتجع خيوط من التصنيع", SECTION_MOVE, 22, True,
           "رجوع عهدة الخيط من جهة التصنيع للمخزن بنفس الكلفة"),

    Screen("mfg_order", "أمر تصنيع", SECTION_MOVE, 23, True,
           "خروج الخام/الخيوط من المخزن لعهدة مصنع النسيج — قيد تحويل على 1330"),
    Screen("mfg_receipt", "استلام قماش من المصنع", SECTION_MOVE, 24, True,
           "لوط جديد لكل لون، الهالك على تكلفة الناتج، والقيد عند التسعير"),
    Screen("mfg_return", "مرتجع لمصنع النسيج", SECTION_MOVE, 26, True,
           "رجوع قماش للمصنع بعيوبه — مدين 2130 / دائن 1300"),

    Screen("shaping_send", "التشكيل — إرسال", SECTION_MOVE, 28, True,
           "خروج قماش جاهز لعهدة جهة التشكيل — بدون قيد"),
    Screen("shaping_receipt", "التشكيل — استلام", SECTION_MOVE, 29, True,
           "رجوع القماش من التشكيل بالأجرة، والهالك على الرصيد الراجع"),

    Screen("stock_adjustment", "تسوية المخزون", SECTION_MOVE, 30, True,
           "زيادة أو نقص بفرق الجرد — السبب إجباري، والقيد 5150/1300 أوتوماتيك"),

    Screen("stock_revaluation", "إعادة تقييم المخزون", SECTION_MOVE, 31, True,
           "تغيير تكلفة الكيلو للوط والفرق على 5160 فروق إعادة تقييم"),

    Screen("raw_finishing", "تحويل الخام لاستكمال التجهيز", SECTION_MOVE, 34, True,
           "نقل لوط خام من مصبغة/مجهّز لجهة تانية — نفس منطق تحويل المصابغ (بلوط فرعي)"),
    Screen("dye_update", "تحديث الإضافات والتجهيز", SECTION_MOVE, 35, True,
           "إضافة بنود تكلفة على استلام مصبغة مسعّر — عكس القيد وإعادة تكلفة اللوط"),
    Screen("lot_edit", "تحديث بيانات لوط", SECTION_MOVE, 36, True,
           "اللون والملاحظات والوصف الداخلي بس، وكل تعديل في سجل التدقيق"),

    Screen("plan_orders", "تخطيط الأوامر", SECTION_MOVE, 27, True,
           "أمر تخطيط بالعميل وتاريخ التسليم والحالة — تنظيمي بدون حجز مخزون"),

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

    Screen("extra_reports", "التقارير الناقصة", SECTION_REPORTS, None, True,
           "أرباح العملاء، التصنيع للمصابغ، الهالك، طرق الدفع، متابعة الطلبات، "
           "تسويات المخازن، كارت الخامة، وحجم المبيعات"),
    Screen("reports", "كشوف الحساب والمخازن", SECTION_REPORTS, None, True,
           "كشوف الموردين والمصابغ والعملاء والمناديب وحركة المخازن"),
    # اتقسمت لست شاشات بطلب العميل — القديمة مخفية وبتتفتحش من القايمة
    Screen("stock_inquiry", "استعلام المخزون", SECTION_REPORTS, None, True,
           "الكيلو والعدد لكل صنف/لون/مخزن بدل الجرد، مع تصدير Excel",
           hidden=True),
    Screen("stock_lot_ready", "رصيد المخزن باللوط — الجاهز", SECTION_REPORTS,
           None, True,
           "كل لوط جاهز/مصبوغ بالكيلو والعدد والمخزن"),
    Screen("stock_total_ready", "رصيد المخزن مجمّع — الجاهز", SECTION_REPORTS,
           None, True,
           "إجمالي كل صنف ولون من غير تفصيل اللوطات"),
    Screen("stock_value_ready", "قيمة المخزن — الجاهز", SECTION_REPORTS, None,
           True, "كل لوط جاهز بتكلفته؛ اضغط على اللوط تشوف حركة تكلفته"),
    Screen("stock_lot_raw", "رصيد المخزن باللوط — الخام", SECTION_REPORTS, None,
           True, "كل لوط خام بالكيلو والعدد: في المخزن أو عند المصبغة"),
    Screen("stock_total_raw", "رصيد المخزن مجمّع — الخام", SECTION_REPORTS, None,
           True, "إجمالي الخام لكل صنف ولون من غير تفصيل اللوطات"),
    Screen("stock_value_raw", "قيمة المخزن — الخام", SECTION_REPORTS, None, True,
           "كل لوط خام بتكلفته؛ اضغط على اللوط تشوف حركة تكلفته"),
    Screen("yarn_balance", "رصيد الخيوط", SECTION_REPORTS, None, True,
           "رصيد كل نمرة في المخزن وعند جهات التصنيع والقيمة، مع تصدير Excel"),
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
    Screen("shaping_pricing", "تسعير التشكيل", SECTION_PRICING, None, True,
           "أذون استلام التشكيل اللي لسه بدون أجرة — شغل المحاسبة"),
    Screen("mfg_pricing", "تسعير التصنيع", SECTION_PRICING, 25, True,
           "أذون استلام القماش اللي لسه بدون أجرة — شغل المحاسبة"),
    Screen("yarn_pricing", "تسعير الخيوط", SECTION_PRICING, None, True,
           "وارد الخيوط اللي اتسجل بدون سعر — شغل المحاسبة"),
    Screen("settings", "إعدادات البرنامج", SECTION_ADMIN, None, True,
           "اسم الشركة والعملة وسياسة الشيك المرتجع والمخزن الافتراضي وتاريخ القفل"),
]

BY_KEY = {s.key: s for s in SCREENS}


def section_order():
    return [SECTION_CODES, SECTION_MOVE, SECTION_REPORTS, SECTION_PRICING,
            SECTION_ADMIN]


def in_section(section):
    return [s for s in SCREENS if s.section == section]
