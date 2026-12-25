-- الطرف المستحق على التكلفة المضافة: مصبغة أو مورد أو خزينة.
-- قبل كده كان كل تحديث إضافات بيتحمل على المصبغة غصب عنها.
ALTER TABLE dye_updates ADD COLUMN IF NOT EXISTS party_type TEXT NOT NULL DEFAULT 'dyehouse';
ALTER TABLE dye_updates ADD COLUMN IF NOT EXISTS party_id INTEGER;
UPDATE dye_updates u SET party_id = r.dyehouse_id
  FROM dye_receipts r WHERE r.id = u.receipt_id AND u.party_id IS NULL;
