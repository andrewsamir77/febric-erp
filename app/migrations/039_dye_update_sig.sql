-- بصمة تحديث الإضافات: نفس التحديث ما يتسجلش مرتين (ضغطتين أو جهازين).
ALTER TABLE dye_updates ADD COLUMN IF NOT EXISTS sig text;
CREATE UNIQUE INDEX IF NOT EXISTS dye_updates_sig_key ON dye_updates(sig);
