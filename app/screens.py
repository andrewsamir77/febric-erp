"""بيانات الشاشات: القسم، الرقم، وهل الشاشة اتبنت ولا لسه.

دي المصدر الوحيد لقايمة الشاشات. auth.SCREENS بتتبني من هنا، فشاشة
الصلاحيات بتفضل متطابقة مع القوايم اللي المستخدم بيشوفها في البرنامج.

القايمة الجانبية 7 أقسام زي برنامج العميل القديم، وكل قسم بيفتح
قايمة فرعية بشاشته: مخزن الخام ومخزن الجاهز ومخزن الخيوط كل واحد
فيهم حركته وتسعيره وتقارير رصيده لوحده.
"""

APP_NAME = "نظام تجارة الأقمشة"
APP_TAGLINE = "تجارة الأقمشة بالجملة"

# الأقسام السبعة في القايمة الجانبية بالترتيب
SECTION_SETTINGS = "الإعدادات"
SECTION_CODES = "التكويد"
SECTION_YARN = "مخزن الخيوط"
SECTION_RAW = "مخزن الخام"
SECTION_READY = "مخزن الجاهز"
SECTION_PLAN = "التخطيط"
SECTION_REPORTS = "التقارير"

SECTION_ORDER = [SECTION_SETTINGS, SECTION_CODES, SECTION_YARN,
                 SECTION_RAW, SECTION_READY, SECTION_PLAN,
                 SECTION_REPORTS]

# وصف كل قسم في الشاشة الرئيسية
SECTION_INFO = {
    SECTION_SETTINGS: "إعدادات البرنامج والمستخدمين والصلاحيات، والخزينة والمصروفات.",
    SECTION_CODES: "كل التكويد من هنا: أصناف وألوان، عملاء، موردين، مخازن، مصابغ، مناديب، خيوط.",
    SECTION_YARN: "شراء الخيوط وصرفها ومرتجعها ورصيدها.",
    SECTION_RAW: "الخام: الوارد والمرتجع والتصنيع والتسوية والتحويل والبيع وتقارير رصيده.",
    SECTION_READY: "الجاهز: الوارد والصباغة والتشكيل والبيع وتقارير رصيده.",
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
                "expense_types", "partners", "yarns", "factories")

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
    Screen('receipts', 'سند قبض', SECTION_SETTINGS, None, True,
           'تحصيل من عميل — نقدي أو بشيك يدخل الشيكات تحت التحصيل',
           ),
    Screen('payments', 'سند صرف', SECTION_SETTINGS, None, True,
           'دفع لمورد/مصبغة/شريك نقدي، أو خصم من المورد بدون حركة نقدية',
           ),
    Screen('expenses', 'المصروفات', SECTION_SETTINGS, None, True,
           'مصروف بنوعه وخزينته (إيجار، غاز، كهرباء…)',
           ),
    Screen('partner_withdrawals', 'سحب الشركاء', SECTION_SETTINGS, None, True,
           'سحب شريك من خزينة ويظهر في كشف حسابه',
           ),
    Screen('cheques', 'الشيكات', SECTION_SETTINGS, None, True,
           'متابعة الشيكات: تحصيل / تظهير لمورد / ارتداد، وتنبيه الاستحقاق',
           ),
    Screen('opening', 'الأرصدة الافتتاحية', SECTION_SETTINGS, None, True,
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
    Screen('yarns', 'الخيوط', SECTION_CODES, 19, True,
           'النمرة ونوعها والوحدة، وإيقاف/تفعيل',
           ),
    Screen('factories', 'جهات التصنيع', SECTION_CODES, None, True,
           'مصانع النسيج والتشكيل والتجهيز اللي بتاخد خيوط عهدة',
           ),
    Screen('yarn_purchase', 'شراء خيوط', SECTION_YARN, 20, True,
           'وارد خيوط بالمخزن: كيلو وكونات وسعر الكيلو، والسعر بيتحدد في التسعير',
           ),
    Screen('yarn_issue', 'صرف خيوط للتصنيع', SECTION_YARN, 21, True,
           'خروج الخيط من المخزن ودخول عهدة عند جهة التصنيع — بدون قيد',
           ),
    Screen('yarn_return', 'مرتجع خيوط من التصنيع', SECTION_YARN, 22, True,
           'رجوع عهدة الخيط من جهة التصنيع للمخزن بنفس الكلفة',
           ),
    Screen('yarn_pricing', 'تسعير الخيوط', SECTION_YARN, None, True,
           'وارد الخيوط اللي اتسجل بدون سعر — شغل المحاسبة',
           ),
    Screen('yarn_balance', 'رصيد الخيوط', SECTION_YARN, None, True,
           'رصيد كل نمرة في المخزن وعند جهات التصنيع والقيمة، مع تصدير Excel',
           ),
    Screen('po_raw', 'أمر شراء خام', SECTION_RAW, 9, True,
           'شراء خام من المورد وتوجيهه لمصبغة، وكل سطر بياخد لوط',
           ),
    Screen('ret_supplier_raw', 'مرتجع للمورد — خام', SECTION_RAW, 12, True,
           'رجوع خام للمورد من اللوط اللي عند المصبغة',
           ),
    Screen('mfg_order', 'أمر تصنيع', SECTION_RAW, 23, True,
           'خروج الخام/الخيوط من المخزن لعهدة مصنع النسيج — قيد تحويل على 1330',
           ),
    Screen('mfg_receipt', 'استلام قماش من المصنع', SECTION_RAW, 24, True,
           'لوط جديد لكل لون، الهالك على تكلفة الناتج، والقيد عند التسعير',
           ),
    Screen('raw_finishing', 'تحويل الخام لاستكمال التجهيز', SECTION_RAW, 34, True,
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
    Screen('mfg_pricing', 'تسعير التصنيع', SECTION_RAW, 25, True,
           'أذون استلام القماش اللي لسه بدون أجرة — شغل المحاسبة',
           ),
    Screen('stock_lot_raw', 'رصيد المخزن باللوط — الخام', SECTION_RAW, None, True,
           'كل لوط خام بالكيلو والعدد: في المخزن أو عند المصبغة',
           ),
    Screen('stock_total_raw', 'رصيد المخزن مجمّع — الخام', SECTION_RAW, None, True,
           'إجمالي الخام لكل صنف ولون من غير تفصيل اللوطات',
           ),
    Screen('stock_value_raw', 'قيمة المخزن — الخام', SECTION_RAW, None, True,
           'كل لوط خام بتكلفته؛ اضغط على اللوط تشوف حركة تكلفته',
           ),
    Screen('po_ready', 'أمر شراء منتج جاهز', SECTION_READY, 8, True,
           'شراء توبات جاهزة من المورد ودخولها مخزن، وكل سطر بياخد لوط',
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
    Screen('mfg_return', 'مرتجع لمصنع النسيج', SECTION_READY, 26, True,
           'رجوع قماش للمصنع بعيوبه — مدين 2130 / دائن 1300',
           ),
    Screen('shaping_send', 'التشكيل — إرسال', SECTION_READY, 28, True,
           'خروج قماش جاهز لعهدة جهة التشكيل — بدون قيد',
           ),
    Screen('shaping_receipt', 'التشكيل — استلام', SECTION_READY, 29, True,
           'رجوع القماش من التشكيل بالأجرة، والهالك على الرصيد الراجع',
           ),
    Screen('transfer_dye', 'تحويل بين المصابغ', SECTION_READY, 16, True,
           'نقل لوط خام من مصبغة لمصبغة قبل الاستلام',
           ),
    Screen('pricing_ready', 'تسعير الجاهز', SECTION_READY, None, True,
           'الجاهز اللي دخل المخزن ولسه ما اتسعرش — شغل المحاسبة',
           ),
    Screen('pricing_dye', 'تسعير المسابك', SECTION_READY, None, True,
           'الشغل اللي رجع من المصبغة ولسه ما اتسعرش — شغل المحاسبة',
           ),
    Screen('shaping_pricing', 'تسعير التشكيل', SECTION_READY, None, True,
           'أذون استلام التشكيل اللي لسه بدون أجرة — شغل المحاسبة',
           ),
    Screen('stock_lot_ready', 'رصيد المخزن باللوط — الجاهز', SECTION_READY, None, True,
           'كل لوط جاهز/مصبوغ بالكيلو والعدد والمخزن',
           ),
    Screen('stock_total_ready', 'رصيد المخزن مجمّع — الجاهز', SECTION_READY, None, True,
           'إجمالي كل صنف ولون من غير تفصيل اللوطات',
           ),
    Screen('stock_value_ready', 'قيمة المخزن — الجاهز', SECTION_READY, None, True,
           'كل لوط جاهز بتكلفته؛ اضغط على اللوط تشوف حركة تكلفته',
           ),
    Screen('plan_orders', 'تخطيط الأوامر', SECTION_PLAN, 27, True,
           'أمر تخطيط بالعميل وتاريخ التسليم والحالة — تنظيمي بدون حجز مخزون',
           ),
    Screen('samples', 'العينات', SECTION_PLAN, None, True,
           'عينة للعميل بالكيلو من لوط — بتتخصم من المخزن وتتقيّد تكلفة عينات',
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
    Screen('extra_reports', 'التقارير الناقصة', SECTION_REPORTS, None, True,
           'أرباح العملاء، التصنيع للمصابغ، الهالك، طرق الدفع، متابعة الطلبات، تسويات المخازن، كارت الخامة، وحجم المبيعات',
           ),
    Screen('codes_home', 'تكويد', SECTION_CODES, 1, True,
           'كل شاشات التكويد من مكان واحد: أصناف وألوان، عملاء، موردين، مخازن، مصابغ، فروع، خيوط…',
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
        ('', ['settings', 'users_admin', 'import']),
        ('الخزينة والمصروفات', ['receipts', 'payments', 'expenses', 'partner_withdrawals', 'cheques']),
        ('الأرصدة الافتتاحية', ['opening']),
    ]),
    (SECTION_CODES, [
        ('الأصناف والأطراف', ['products_colors', 'suppliers', 'customers', 'warehouses', 'dyehouses', 'branches', 'sales_reps', 'treasuries', 'expense_types', 'partners']),
        ('الخيوط والتصنيع', ['yarns', 'factories']),
    ]),
    (SECTION_YARN, [
        ('الحركة', ['yarn_purchase', 'yarn_issue', 'yarn_return']),
        ('التسعير', ['yarn_pricing']),
        ('الرصيد', ['yarn_balance']),
    ]),
    (SECTION_RAW, [
        ('الحركة', ['po_raw', 'ret_supplier_raw', 'mfg_order', 'mfg_receipt', 'raw_finishing', 'stock_adjustment', 'transfer_wh', 'sales_invoice', 'ret_customer', 'stock_revaluation', 'lot_edit', 'opening']),
        ('التسعير', ['pricing_raw', 'mfg_pricing']),
        ('الرصيد والتقارير', ['stock_lot_raw', 'stock_total_raw', 'stock_value_raw']),
    ]),
    (SECTION_READY, [
        ('الحركة', ['po_ready', 'ret_supplier_ready', 'dye_receipt', 'dye_update', 'mfg_return', 'shaping_send', 'shaping_receipt', 'sales_invoice', 'ret_customer', 'stock_adjustment', 'transfer_wh', 'transfer_dye', 'stock_revaluation', 'opening']),
        ('التسعير', ['pricing_ready', 'pricing_dye', 'shaping_pricing']),
        ('الرصيد والتقارير', ['stock_lot_ready', 'stock_total_ready', 'stock_value_ready']),
    ]),
    (SECTION_PLAN, [
        ('', ['plan_orders', 'samples']),
    ]),
    (SECTION_REPORTS, [
        ('المخزون', ['stock_lot_ready', 'stock_total_ready', 'stock_value_ready', 'stock_lot_raw', 'stock_total_raw', 'stock_value_raw', 'lot_card']),
        ('الحسابات', ['financials', 'reports']),
        ('تقارير إضافية', ['extra_reports']),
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
