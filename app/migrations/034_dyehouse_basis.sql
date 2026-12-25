-- أساس أجر الصباغة بقى خاصية المصبغة نفسها: فيه مصابغ بتحاسب على الكيلو الخام
-- وفيه بتحاسب على الكيلو الجاهز (اللي أقل بسبب الهالك). الافتراضي «الجاهز»
-- زي ما كان.
-- العمود كان موجود من 010 بافتراضي فاضي، فبنظبط الافتراضي ونملأ الفاضي.
ALTER TABLE dyehouses ADD COLUMN IF NOT EXISTS dye_basis TEXT NOT NULL DEFAULT 'ready';
ALTER TABLE dyehouses ALTER COLUMN dye_basis SET DEFAULT 'ready';
UPDATE dyehouses SET dye_basis = 'ready'
 WHERE dye_basis IS NULL OR dye_basis NOT IN ('ready', 'raw');
ALTER TABLE dyehouses DROP CONSTRAINT IF EXISTS dyehouses_dye_basis_check;
ALTER TABLE dyehouses ADD CONSTRAINT dyehouses_dye_basis_check
  CHECK (dye_basis IN ('ready', 'raw'));
