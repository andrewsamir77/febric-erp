"""بيانات الشاشات: القسم، الرقم، وهل الشاشة اتبنت ولا لسه.

دي المصدر الوحيد لقايمة الشاشات. auth.SCREENS بتتبني من هنا، فشاشة
الصلاحيات بتفضل متطابقة مع القوايم اللي المستخدم بيشوفها في البرنامج.

القايمة الجانبية 8 أقسام: الإعدادات، الخزينة والمصروفات، التكويد، مخزن الخام،
مخزن الجاهز، الأرصدة الافتتاحية، التخطيط، التقارير — كل مخزن فيه حركته
وتسعيره وتقارير رصيده لوحده.
الخيوط والتصنيع والتشكيل اتشالوا من البرنامج (شغل العميل خام ← مصبغة ← جاهز
أو شراء جاهز على طول).
"""

APP_NAME = "نظام تجارة الأقمشة"
APP_TAGLINE = "تجارة الأقمشة بالجملة"

# الأقسام الثمانية في القايمة الجانبية بالترتيب
SECTION_SETTINGS = "الإعدادات"
SECTION_TREASURY = "الخزينة والمصروفات"
SECTION_CODES = "التكويد"
SECTION_RAW = "مخزن الخام"
SECTION_READY = "مخزن الجاهز"
SECTION_PLAN = "التخطيط"
SECTION_REPORTS = "التقارير"
SECTION_OPENING = "الأرصدة الافتتاحية"

SECTION_ORDER = [SECTION_SETTINGS, SECTION_TREASURY, SECTION_CODES, SECTION_RAW,
                 SECTION_READY, SECTION_OPENING, SECTION_PLAN, SECTION_REPORTS]

# وصف كل قسم في الشاشة الرئيسية
SECTION_INFO = {
    SECTION_SETTINGS: "إعدادات البرنامج والمستخدمين والصلاحيات.",
    SECTION_TREASURY: "السندات والمصروفات وسحب الشركاء والشيكات.",
    SECTION_CODES: "كل التكويد من هنا: أصناف وألوان، عملاء، موردين، مخازن، مصابغ، فروع، مناديب، خزائن، شركاء.",
    SECTION_RAW: "الخام: أمر الشراء، المرتجع، التحويل، التسوية، إعادة التقييم، البيع، وتقارير رصيده.",
    SECTION_READY: "الجاهز: أمر الشراء، استلام المصبغة، تحديث التجهيز، البيع، وتقارير رصيده.",
    SECTION_OPENING: "أرصدة أول المدة: مخزون جاهز وخام، ومديونيات العملاء والموردين والمصابغ والخزائن والشركاء.",
    SECTION_PLAN: "تخطيط الأوامر والعينات.",
    SECTION_REPORTS: "القوائم المالية والكشوف وتقارير المخزون.",
}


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
        # hidden: الشاشة موجودة وصلاحياتها شغالة، بس مش ظاهرة في القايمة
        self.hidden = hidden


# شاشات التكويد: بتتفتح من قسم «التكويد»
CODE_SCREENS = ("products_colors", "suppliers", "customers", "warehouses",
                "dyehouses", "branches", "sales_reps", "treasuries",
                "expense_types", "partners")

SCREENS = [
    Screen('settings', 'إعدادات البرنامج', SECTION_SETTINGS, None, True,
           'اسم الشركة والعملة وسياسة الشيك المرتجع والمخزن الافتراضي وتاريخ القفل',
           ),
    Screen('users_admin', 'المستخدمون والصلاحيات', SECTION_SETTINGS, None, True,
           'المستخدمين والأدوار وصلاحيات كل شاشة',
           ),
    Screen('import', 'الاستيراد من Excel', SECTION_SETTINGS, None, True,
           'قالب لكل نوع، معاينة وفحص، وبعدين تأكيد — كله في معاملة واحدة',
           ),
    Screen('receipts', 'سند قبض', SECTION_TREASURY, None, True,
           'تحصيل من عميل — نقدي أو بشيك يدخل الشيكات تحت التحصيل',
           ),
    Screen('payments', 'سند صرف', SECTION_TREASURY, None, True,
           'دفع لمورد/مصبغة/شريك نقدي، أو خصم من المورد بدون حركة نقدية',
           ),
    Screen('expenses', 'المصروفات', SECTION_TREASURY, None, True,
           'مصروف بنوعه وخزينته (إيجار، غاز، كهرباء…)',
           ),
    Screen('partner_withdrawals', 'سحب الشركاء', SECTION_TREASURY, None, True,
           'سحب شريك من خزينة ويظهر في كشف حسابه',
           ),
    Screen('cheques', 'الشيكات', SECTION_TREASURY, None, True,
           'متابعة الشيكات: تحصيل / تظهير لمورد / ارتداد، وتنبيه الاستحقاق',
           ),
    Screen('opening', 'الأرصدة الافتتاحية', SECTION_OPENING, None, True,
           'مخزون جاهز وخام عند المصابغ وأرصدة العملاء والموردين والمصابغ والخزائن',
           ),
    Screen('products_colors', 'المنتجات والألوان', SECTION_CODES, 1, True,
           'المنتج واللون، كل واحد في تبويب منفصل',
           ),
    Screen('suppliers', 'الموردين', SECTION_CODES, 2, True,
           'الاسم والتليفون',
           ),
    Screen('customers', 'العملاء', SECTION_CODES, 3, True,
           'الاسم والتليفون',
           ),
    Screen('warehouses', 'المخازن', SECTION_CODES, 4, True,
           'الاسم والعنوان',
           ),
    Screen('dyehouses', 'المصابغ', SECTION_CODES, 5, True,
           'الاسم والعنوان',
           ),
    Screen('branches', 'الفروع', SECTION_CODES, 6, True,
           'اسم الفرع',
           ),
    Screen('sales_reps', 'مناديب البيع', SECTION_CODES, 7, True,
           'الاسم والتليفون',
           ),
    Screen('treasuries', 'الخزائن', SECTION_CODES, None, True,
           'اسم الخزينة ونوعها: نقدية / شيكات / بنك',
           ),
    Screen('expense_types', 'أنواع المصروفات', SECTION_CODES, None, True,
           'زكاة، إيجار، غاز، كهرباء… المستخدم بيضيفها',
           ),
    Screen('partners', 'الشركاء', SECTION_CODES, None, True,
           'اسم الشريك',
           ),
    Screen('po_raw', 'أمر شراء خام', SECTION_RAW, 9, True,
           'شراء خام من المورد وتوجيهه لمصبغة، وكل سطر بياخد لوط',
           ),
    Screen('ret_supplier_raw', 'مرتجع للمورد — خام', SECTION_RAW, 12, True,
           'رجوع خام للمورد من اللوط اللي عند المصبغة',
           ),
    Screen('raw_finishing', 'تحويل الجاهز لاستكمال التجهيز', SECTION_READY, 34, True,
           'نقل لوط خام من مصبغة/مجهّز لجهة تانية — نفس منطق تحويل المصابغ (بلوط فرعي)',
           ),
    Screen('stock_adjustment', 'تسوية المخزون', SECTION_RAW, 30, True,
           'زيادة أو نقص بفرق الجرد — السبب إجباري، والقيد 5150/1300 أوتوماتيك',
           ),
    Screen('transfer_wh', 'تحويل بين المخازن', SECTION_RAW, 15, True,
           'نقل لوط أو جزء منه بين مخزنين بنفس التكلفة',
           ),
    Screen('sales_invoice', 'فاتورة البيع', SECTION_RAW, 11, True,
           'بيع المنتج الجاهز من لوط واحد في كل سطر',
           ),
    Screen('ret_customer', 'مرتجع من العميل', SECTION_RAW, 14, True,
           'رجوع بضاعة من العميل لنفس اللوط وبنفس تكلفته',
           ),
    Screen('stock_revaluation', 'إعادة تقييم المخزون', SECTION_RAW, 31, True,
           'تغيير تكلفة الكيلو للوط والفرق على 5160 فروق إعادة تقييم',
           ),
    Screen('lot_edit', 'تحديث بيانات لوط', SECTION_RAW, 36, True,
           'اللون والملاحظات والوصف الداخلي بس، وكل تعديل في سجل التدقيق',
           ),
    Screen('pricing_raw', 'تسعير الخام', SECTION_RAW, None, True,
           'أوامر شراء الخام اللي وصلت ولسه ما اتسعرتش — شغل المحاسبة',
           ),
    Screen('stock_lot_raw', 'رصيد المخزن باللوط — الخام', SECTION_RAW, None, True,
           'كل لوط خام بالكيلو والعدد: في المخزن أو عند المصبغة',
           hidden=True,
           ),
    Screen('stock_total_raw', 'رصيد المخزن مجمّع — الخام', SECTION_RAW, None, True,
           'إجمالي الخام لكل صنف ولون من غير تفصيل اللوطات',
           hidden=True,
           ),
    Screen('stock_value_raw', 'قيمة المخزن — الخام', SECTION_RAW, None, True,
           'كل لوط خام بتكلفته؛ اضغط على اللوط تشوف حركة تكلفته',
           hidden=True,
           ),
    Screen('po_ready', 'أمر شراء منتج جاهز', SECTION_READY, 8, True,
           'شراء أتواب جاهزة من المورد ودخولها مخزن، وكل سطر بياخد لوط',
           ),
    Screen('ret_supplier_ready', 'مرتجع للمورد — جاهز', SECTION_READY, 13, True,
           'رجوع منتج جاهز للمورد من المخزن بتكلفة اللوط',
           ),
    Screen('dye_receipt', 'استلام من المصبغة', SECTION_READY, 10, True,
           'استلام اللوط من المصبغة وحساب التكلفة بعد الهدر',
           ),
    Screen('dye_update', 'تحديث الإضافات والتجهيز', SECTION_READY, 35, True,
           'إضافة بنود تكلفة على استلام مصبغة مسعّر — عكس القيد وإعادة تكلفة اللوط',
           ),
    Screen('transfer_dye', 'تحويل بين المصابغ', SECTION_RAW, 16, True,
           'نقل لوط خام من مصبغة لمصبغة قبل الاستلام',
           ),
    Screen('pricing_ready', 'تسعير الجاهز', SECTION_READY, None, True,
           'الجاهز اللي دخل المخزن ولسه ما اتسعرش — شغل المحاسبة',
           ),
    Screen('pricing_dye', 'تسعير المصابغ', SECTION_READY, None, True,
           'الشغل اللي رجع من المصبغة ولسه ما اتسعرش — شغل المحاسبة',
           ),
    Screen('stock_lot_ready', 'رصيد المخزن باللوط — الجاهز', SECTION_READY, None, True,
           'كل لوط جاهز/مصبوغ بالكيلو والعدد والمخزن',
           hidden=True,
           ),
    Screen('stock_total_ready', 'رصيد المخزن مجمّع — الجاهز', SECTION_READY, None, True,
           'إجمالي كل صنف ولون من غير تفصيل اللوطات',
           hidden=True,
           ),
    Screen('stock_value_ready', 'قيمة المخزن — الجاهز', SECTION_READY, None, True,
           'كل لوط جاهز بتكلفته؛ اضغط على اللوط تشوف حركة تكلفته',
           hidden=True,
           ),
    Screen('plan_orders', 'تخطيط الأوامر', SECTION_PLAN, 27, True,
           'أمر تخطيط بالعميل وتاريخ التسليم والحالة — تنظيمي بدون حجز مخزون',
           ),
    Screen('samples', 'العينات', SECTION_PLAN, None, True,
           'عينة للعميل بالكيلو من لوط — بتتخصم من المخزن وتتقيّد تكلفة عينات',
           ),
    Screen('stock_lot', 'رصيد المخزن باللوط', SECTION_REPORTS, None, True,
           'كيلو وعدد كل لوط، مع فلتر جاهز/خام/الكل',
           ),
    Screen('stock_total', 'رصيد المخزن مجمّع', SECTION_REPORTS, None, True,
           'إجمالي كل صنف ولون من غير تفصيل اللوطات، مع فلتر جاهز/خام/الكل',
           ),
    Screen('stock_value', 'قيمة المخزن', SECTION_REPORTS, None, True,
           'كل لوط بتكلفته وحركة تكلفته، مع فلتر جاهز/خام/الكل',
           ),
    Screen('lot_card', 'كارت اللوط', SECTION_REPORTS, None, True,
           'تاريخ اللوط كامل بالترتيب: الشراء، المخزن، البيع، المرتجعات، التحويلات',
           ),
    Screen('financials', 'القوائم المالية', SECTION_REPORTS, None, True,
           'ميزان المراجعة وقائمة الدخل والميزانية مع تصدير Excel',
           ),
    Screen('reports', 'كشوف الحساب والمخازن', SECTION_REPORTS, None, True,
           'كشوف الموردين والمصابغ والعملاء والمناديب وحركة المخازن',
           ),
    Screen('extra_reports', 'التقارير الإضافية', SECTION_REPORTS, None, True,
           'أرباح العملاء، التصنيع للمصابغ، الهالك، طرق الدفع، متابعة الطلبات، تسويات المخازن، كارت الخامة، حجم المبيعات، الوارد، البيع والمرتجع بالعميل، والنقل بين المخازن',
           ),
    Screen('codes_home', 'تكويد', SECTION_CODES, 1, True,
           'كل شاشات التكويد من مكان واحد: أصناف وألوان، عملاء، موردين، مخازن، مصابغ، فروع، مناديب، خزائن، شركاء.',
           hidden=True,
           ),
    Screen('stock_inquiry', 'استعلام المخزون', SECTION_REPORTS, None, True,
           'الكيلو والعدد لكل صنف/لون/مخزن بدل الجرد، مع تصدير Excel',
           hidden=True,
           ),
]

BY_KEY = {s.key: s for s in SCREENS}


# القايمة الجانبية: قسم -> [(اسم المجموعة الفرعية, [مفاتيح الشاشات])]
# المجموعة الفاضية معناها الشاشات على طول تحت القسم من غير عنوان فرعي.
NAV = [
    (SECTION_SETTINGS, [
        ("", ["settings", "users_admin", "import"]),
    ]),
    (SECTION_TREASURY, [
        ("", ["receipts", "payments", "expenses",
              "partner_withdrawals", "cheques"]),
    ]),
    (SECTION_OPENING, [
        ("", ["opening"]),
    ]),
    (SECTION_CODES, [
        ("الأصناف والأطراف", ["products_colors", "suppliers", "customers",
                              "warehouses", "dyehouses", "branches",
                              "sales_reps", "treasuries", "expense_types",
                              "partners"]),
    ]),
    (SECTION_RAW, [
        ("الحركة", ["po_raw", "ret_supplier_raw", "transfer_dye",
                    "stock_adjustment",
                    "transfer_wh", "sales_invoice", "ret_customer",
                    "stock_revaluation", "lot_edit"]),
        ("التسعير", ["pricing_raw"]),
    ]),
    (SECTION_READY, [
        ("الحركة", ["po_ready", "ret_supplier_ready", "dye_receipt",
                    "dye_update", "sales_invoice",
                    "ret_customer", "stock_adjustment", "transfer_wh",
                    "raw_finishing", "stock_revaluation"]),
        ("التسعير", ["pricing_ready", "pricing_dye"]),
    ]),
    (SECTION_PLAN, [
        ("", ["plan_orders", "samples"]),
    ]),
    (SECTION_REPORTS, [
        # تقارير المخزون مرة واحدة بس، وكل واحد فيه فلتر جاهز/خام/الكل
        ("المخزون", ["stock_lot", "stock_total", "stock_value", "lot_card"]),
        ("الحسابات", ["financials", "reports"]),
        ("تقارير إضافية", ["extra_reports"]),
    ]),
]


def section_order():
    return list(SECTION_ORDER)


def in_section(section):
    """شاشات القسم الأساسي (من غير المكرر اللي بيظهر في قسم تاني)."""
    return [s for s in SCREENS if s.section == section]


def nav_sections():
    """(القسم, [(المجموعة, [شاشات])]) — للقايمة الجانبية والشاشة الرئيسية."""
    out = []
    for section, groups in NAV:
        rows = []
        for group, keys in groups:
            screens = [BY_KEY[k] for k in keys if k in BY_KEY]
            if screens:
                rows.append((group, screens))
        out.append((section, rows))
    return out
