-- 006: السعر مش شغل أمين المخزن — أمر الشراء بيتسجل بالكميات بس،
-- وبعدين اللي معاه صلاحية الأسعار بيدخل السعر على المستند المحفوظ.
-- السعر الفاضي = NULL (مش صفر) علشان «لسه ما اتسعرش» تبان مختلفة عن «سعره صفر».

ALTER TABLE purchase_lines ALTER COLUMN price DROP NOT NULL;
ALTER TABLE lots ALTER COLUMN cost_per_kg DROP NOT NULL;

ALTER TABLE purchases ADD COLUMN IF NOT EXISTS priced    BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE purchases ADD COLUMN IF NOT EXISTS priced_at TIMESTAMPTZ;
ALTER TABLE purchases ADD COLUMN IF NOT EXISTS priced_by INT REFERENCES users(id);

-- كل المستندات القديمة كانت بتتسجل بسعر من الأول
UPDATE purchases SET priced = TRUE;
