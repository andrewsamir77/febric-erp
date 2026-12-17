-- 010: الأكواد الجديدة (خزائن، أنواع مصروفات، شركاء) + حقول إضافية على الأكواد
-- اللي المواصفات (§4) طلبتها.

CREATE TABLE IF NOT EXISTS treasuries (
    id     SERIAL PRIMARY KEY,
    name   TEXT NOT NULL UNIQUE,
    kind   TEXT NOT NULL DEFAULT 'cash',   -- cash نقدية | cheques شيكات | bank بنك
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS expense_types (
    id     SERIAL PRIMARY KEY,
    name   TEXT NOT NULL UNIQUE,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS partners (
    id     SERIAL PRIMARY KEY,
    name   TEXT NOT NULL UNIQUE,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

-- حد أدنى للصنف (تنبيه «قارب يخلص») وحد ائتمان للعميل وأساس الصباغة للمصبغة
ALTER TABLE products  ADD COLUMN IF NOT EXISTS min_kilos    NUMERIC(14,3);
ALTER TABLE customers ADD COLUMN IF NOT EXISTS credit_limit NUMERIC(14,2);
ALTER TABLE dyehouses ADD COLUMN IF NOT EXISTS dye_basis    TEXT NOT NULL DEFAULT '';
