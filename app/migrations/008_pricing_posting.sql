-- 008: المستند غير المسعّر ما بيدخلش الدفاتر.
-- الحركة المخزنية بتتسجل وقت التسعير مش وقت إنشاء المستند،
-- فالبضاعة اللي لسه ما اتسعرتش مش بتظهر في المخزن ولا في كشف المورد.

ALTER TABLE purchase_lines    ADD COLUMN IF NOT EXISTS stock_posted BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE dye_receipt_lines ADD COLUMN IF NOT EXISTS stock_posted BOOLEAN NOT NULL DEFAULT TRUE;
