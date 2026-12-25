-- تكلفة الكيلو وقت البيع بتتحفظ على سطر الفاتورة، فتقارير الربح للفترات
-- القديمة ما بتتغيرش لما تكلفة اللوط تتغير بعد كده.
ALTER TABLE sales_invoice_lines ADD COLUMN IF NOT EXISTS cost_per_kg NUMERIC(14,4);
ALTER TABLE return_customer_lines ADD COLUMN IF NOT EXISTS cost_per_kg NUMERIC(14,4);

UPDATE sales_invoice_lines l SET cost_per_kg = lt.cost_per_kg
  FROM lots lt WHERE lt.id = l.lot_id AND l.cost_per_kg IS NULL;
UPDATE return_customer_lines l SET cost_per_kg = lt.cost_per_kg
  FROM lots lt WHERE lt.id = l.lot_id AND l.cost_per_kg IS NULL;
