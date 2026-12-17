-- 011: إعدادات الطباعة والملصقات (المقاس قابل للتعديل من شاشة الإعدادات).

INSERT INTO settings(key, value, label) VALUES
    ('label_width_cm',  '7',  'عرض ملصق الباركود (سم)'),
    ('label_height_cm', '10', 'طول ملصق الباركود (سم)'),
    ('paper_size',      'A4', 'مقاس ورق المستندات')
ON CONFLICT (key) DO NOTHING;
