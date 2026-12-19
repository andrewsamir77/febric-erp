-- 025: أساس استلام المصبغة — على الخام (قبل الصباغة) أو على الجاهز (بعد الصباغة)
-- اختيار المستخدم في شاشة 10. الأساس الافتراضي «على الجاهز» (السلوك القديم).

ALTER TABLE dye_receipts ADD COLUMN IF NOT EXISTS receipt_basis TEXT NOT NULL DEFAULT 'ready';
