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
