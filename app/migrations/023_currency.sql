-- 023: البيع بالعملات ومرتجعه (شاشتين 32 و33) + جدول أسعار الصرف
--
-- الفاتورة بتتسجل في نفس جدول فواتير البيع بعملة وسعر صرف، والإجمالي بالجنيه
-- هو اللي بيتقيد. المرتجع بيرجع بسعر صرف الفاتورة الأصلية.

CREATE TABLE IF NOT EXISTS currencies (
    id     SERIAL PRIMARY KEY,
    code   TEXT NOT NULL UNIQUE,
    name   TEXT NOT NULL,
    symbol TEXT NOT NULL DEFAULT '',
    active BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO currencies(code, name, symbol) VALUES
    ('USD', 'دولار أمريكي', '$'),
    ('EUR', 'يورو', '€'),
    ('GBP', 'جنيه إسترليني', '£'),
    ('SAR', 'ريال سعودي', 'ر.س'),
    ('AED', 'درهم إماراتي', 'د.إ'),
    ('KWD', 'دينار كويتي', 'د.ك')
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS fx_rates (
    id          SERIAL PRIMARY KEY,
    currency_id INT NOT NULL REFERENCES currencies(id),
    rate_date   DATE NOT NULL,
    rate        NUMERIC(14,6) NOT NULL,
    UNIQUE (currency_id, rate_date)
);

-- الفاتورة بالعملة بتتحفظ في نفس جدول فواتير البيع
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS currency_id INT REFERENCES currencies(id);
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS fx_rate NUMERIC(14,6) NOT NULL DEFAULT 1;
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS total_currency NUMERIC(16,2) NOT NULL DEFAULT 0;
ALTER TABLE sales_invoice_lines ADD COLUMN IF NOT EXISTS price_currency NUMERIC(14,4);

-- المرتجع بيرجع على الفاتورة الأصلية وبنفس سعر صرفها
ALTER TABLE returns_customer ADD COLUMN IF NOT EXISTS currency_id INT REFERENCES currencies(id);
ALTER TABLE returns_customer ADD COLUMN IF NOT EXISTS fx_rate NUMERIC(14,6) NOT NULL DEFAULT 1;
ALTER TABLE returns_customer ADD COLUMN IF NOT EXISTS invoice_id INT REFERENCES sales_invoices(id);
ALTER TABLE return_customer_lines ADD COLUMN IF NOT EXISTS price_currency NUMERIC(14,4);

INSERT INTO accounts(code, name, kind, is_group) VALUES
    ('4450', 'فروق عملة', 'revenue', FALSE)
ON CONFLICT (code) DO NOTHING;
