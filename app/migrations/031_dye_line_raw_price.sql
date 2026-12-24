-- سعر كيلو الخام كان بيتقرا من سطر أمر الشراء كل مرة، واللوط الفرعي (الباقي من
-- استلام جزئي أو التحويل) مالوش سطر شراء، فكان بيرجع صفر: القيد كان بيسجل قيمة
-- الخام على المصبغة (2,200 بدل 200) وبيسيبها عالقة في 1310.
-- الحل: سعر الخام بيتحفظ على سطر الاستلام نفسه وقت التسجيل.
ALTER TABLE dye_receipt_lines ADD COLUMN IF NOT EXISTS raw_price NUMERIC(14,4);

-- الأسطر القديمة: نجيب سعر الشراء لو موجود، وإلا تكلفة اللوط الأصلية.
UPDATE dye_receipt_lines l
   SET raw_price = COALESCE(
        (SELECT pl.price FROM purchase_lines pl
          WHERE pl.lot_id = l.lot_id ORDER BY pl.id LIMIT 1),
        (SELECT lt.cost_per_kg FROM lots lt WHERE lt.id = l.lot_id))
 WHERE l.raw_price IS NULL;
