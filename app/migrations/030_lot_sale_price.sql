-- سعر البيع بقى رقم لوحده على اللوط، منفصل عن التكلفة المحسوبة.
ALTER TABLE lots ADD COLUMN IF NOT EXISTS sale_price NUMERIC(14,4);
UPDATE lots SET sale_price = cost_per_kg
WHERE sale_price IS NULL AND cost_per_kg IS NOT NULL;
