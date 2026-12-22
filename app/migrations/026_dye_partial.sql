-- استلام المصبغة الجزئي: الباقي بيفضل عند المصبغة كلوط فرعي
-- sent_kilos/sent_count: اللي كان عند المصبغة للوط لحظة الاستلام
-- remainder_lot_id: اللوط الفرعي اللي شايل الباقي (لو الاستلام جزئي)
ALTER TABLE dye_receipt_lines ADD COLUMN IF NOT EXISTS sent_kilos NUMERIC(14,3);
ALTER TABLE dye_receipt_lines ADD COLUMN IF NOT EXISTS sent_count INT;
ALTER TABLE dye_receipt_lines ADD COLUMN IF NOT EXISTS remainder_lot_id INT REFERENCES lots(id);
