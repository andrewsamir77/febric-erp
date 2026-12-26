-- البصمة تمنع تكرار التحديث الساري بس: الملغي ينفع يتسجل تاني
DROP INDEX IF EXISTS dye_updates_sig_key;
CREATE UNIQUE INDEX IF NOT EXISTS dye_updates_sig_live ON dye_updates(sig) WHERE status <> 'cancelled';
