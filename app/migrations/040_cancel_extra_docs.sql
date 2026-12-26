-- حالة الإلغاء للمستندات اللي كانت بتترفض بـ«نوع المستند غير معروف».
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['expenses', 'partner_withdrawals', 'adjustments',
                           'revaluations', 'samples', 'opening_docs', 'transfers',
                           'dye_transfers', 'dye_updates'] LOOP
    EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT ''posted''', t);
    EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS cancel_reason text NOT NULL DEFAULT ''''', t);
    EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS cancelled_at timestamptz', t);
    EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS cancelled_by integer', t);
    EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now()', t);
  END LOOP;
END $$;

-- التحويل الجزئي بين المصابغ بيعمل لوط فرعي؛ بنسجل أبوه في السطر نفسه علشان
-- الإلغاء يعرف يرجّع الكيلو للأصل بدل ما يخمّن.
ALTER TABLE dye_transfer_lines ADD COLUMN IF NOT EXISTS parent_lot_id integer
    REFERENCES lots(id);
UPDATE dye_transfer_lines tl
   SET parent_lot_id = l.parent_lot_id
  FROM dye_transfers t, lots l
 WHERE l.id = tl.lot_id AND t.id = tl.doc_id AND tl.parent_lot_id IS NULL
   AND l.parent_lot_id IS NOT NULL AND l.dyehouse_id = t.to_dyehouse_id
   AND l.created_at >= t.created_at - interval '1 minute';
