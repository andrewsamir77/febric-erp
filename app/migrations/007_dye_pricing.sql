-- 007: نفس فكرة التسعير على استلام المصبغة — الكميات بتتسجل الأول،
-- وأجور الصباغة والتعبئة بتتدخل بعدين من قايمة التسعير.

ALTER TABLE dye_receipt_lines ALTER COLUMN dye_price  DROP NOT NULL;
ALTER TABLE dye_receipt_lines ALTER COLUMN pack_price DROP NOT NULL;
ALTER TABLE dye_receipt_lines ALTER COLUMN total_cost DROP NOT NULL;
ALTER TABLE dye_receipt_lines ALTER COLUMN cost_per_kg DROP NOT NULL;

ALTER TABLE dye_receipts ADD COLUMN IF NOT EXISTS priced    BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE dye_receipts ADD COLUMN IF NOT EXISTS priced_at TIMESTAMPTZ;
ALTER TABLE dye_receipts ADD COLUMN IF NOT EXISTS priced_by INT REFERENCES users(id);

UPDATE dye_receipts SET priced = TRUE;
