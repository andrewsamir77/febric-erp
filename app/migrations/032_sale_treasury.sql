-- الفاتورة النقدية كانت بتدخل الخزينة الرئيسية (1100-0) دايمًا، مهما كانت
-- الخزينة اللي الفلوس دخلتها فعلاً. الخزينة بقت تختار في الفاتورة.
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS treasury_id INT REFERENCES treasuries(id);
