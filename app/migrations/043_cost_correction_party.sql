-- الطرف المقابل لتصحيح التكلفة: فاضي = فروق إعادة التقييم 5160
ALTER TABLE cost_corrections ADD COLUMN IF NOT EXISTS party_type TEXT;
ALTER TABLE cost_corrections ADD COLUMN IF NOT EXISTS party_id INT;
