-- اللوط الخام مالوش لون خلاص: اللون بيتحدد وقت استلام المصبغة بس.
-- الترقية دي بتمنع أي كود جديد (أو تعديل يدوي) إنه يحط لون على لوط خام.
-- NOT VALID علشان الصفوف القديمة ماتوقفش الترقية — الترقية 028 نضّفتها قبل كده.
ALTER TABLE lots DROP CONSTRAINT IF EXISTS lots_raw_no_color;
ALTER TABLE lots ADD CONSTRAINT lots_raw_no_color
      CHECK (stage <> 'raw' OR color_id IS NULL) NOT VALID;
