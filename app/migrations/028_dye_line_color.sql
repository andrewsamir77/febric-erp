-- لون استلام المصبغة كان بيتخزن على اللوط بس، والكود كان بيكتبه وقت إنشاء
-- الإذن. ولما الإذن يتعمل من غير أجور (ناقص تسعير) اللوط بيفضل خام عند
-- المصبغة، فكان بيطلع خام وعليه لون — وده اللي كان بيظهر في مرتجع المورد خام.
-- الحل: اللون بيستقر على سطر الاستلام، واللوط بياخده وقت ما الإذن يتسجل
-- في الدفاتر (مسعّر). اللوط الخام مالهوش لون خلاص.
ALTER TABLE dye_receipt_lines ADD COLUMN IF NOT EXISTS color_id INT REFERENCES colors(id);

-- نقل الألوان القديمة من اللوطات لسطور الاستلام بتاعتها
UPDATE dye_receipt_lines l
   SET color_id = lt.color_id
  FROM lots lt
 WHERE lt.id = l.lot_id AND l.color_id IS NULL AND lt.color_id IS NOT NULL;

-- وتنضيف اللوطات الخام اللي كان عليها لون (الخام لونه بيتحدد وقت الاستلام)
UPDATE lots SET color_id = NULL WHERE stage = 'raw' AND received = FALSE;
