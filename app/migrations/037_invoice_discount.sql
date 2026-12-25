-- خصم على إجمالي الفاتورة: بيتقيد على 4300 (خصم مسموح) لوحده،
-- والإجمالي اللي بيتحصل هو الصافي.
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS gross_total NUMERIC(14,2);
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS discount NUMERIC(14,2) NOT NULL DEFAULT 0;
UPDATE sales_invoices SET gross_total = total WHERE gross_total IS NULL;
