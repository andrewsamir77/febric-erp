-- 003: إعدادات البرنامج (قيم بيغيّرها المدير من غير ما نلمس الكود)

CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL DEFAULT '',
    label      TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO settings(key, value, label) VALUES
    ('company_name',                     '',      'اسم الشركة'),
    ('currency',                         'ج.م',   'العملة'),
    ('bounced_cheque_to_customer',       '1',     'الشيك المرتجع بيرجع الدين على العميل (1 = آه، 0 = لأ)'),
    ('default_warehouse_id',             '',      'المخزن الافتراضي'),
    ('weight_decimals',                  '3',     'خانات الوزن'),
    ('lock_date',                        '',      'تاريخ القفل (ما ينفعش تعدل قبله)')
ON CONFLICT (key) DO NOTHING;
