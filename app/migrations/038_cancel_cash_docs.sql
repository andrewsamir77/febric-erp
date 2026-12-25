-- 038: إلغاء سندات القبض والصرف
-- العميل طلب إن سند الصرف وسند القبض يتلغوا زي باقي المستندات: الأصل بيفضل
-- بحالة «ملغي» مع السبب، والقيد بيتعكس، وسجل التدقيق بيتكتب.
-- الأعمدة هنا زي باقي المستندات علشان نفس كود docs.set_status يشتغل عليهم.

ALTER TABLE receipts ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'posted';
ALTER TABLE receipts ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE receipts ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now();
ALTER TABLE receipts ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE receipts ADD COLUMN IF NOT EXISTS cancelled_by INTEGER;
ALTER TABLE receipts ADD COLUMN IF NOT EXISTS cancel_reason TEXT NOT NULL DEFAULT '';

ALTER TABLE payments ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'posted';
ALTER TABLE payments ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now();
ALTER TABLE payments ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS cancelled_by INTEGER;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS cancel_reason TEXT NOT NULL DEFAULT '';
