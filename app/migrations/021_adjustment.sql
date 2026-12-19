-- 021: تسوية المخزون (شاشة 30)
--
-- زيادة أو نقص بفرق الجرد. الحركة في دفتر المخزون من نوع adjustment، والقيد:
--   نقص: مدين 5150 تسويات مخزون / دائن 1300 مخزون جاهز
--   زيادة: مدين 1300 مخزون جاهز / دائن 5150 تسويات مخزون

CREATE SEQUENCE IF NOT EXISTS seq_adjustments;

-- حساب التسويات (سؤال 21 في المواصفات الناقصة — معتمد في جدول §12)
INSERT INTO accounts(code, name, kind, is_group) VALUES
    ('5150', 'تسويات مخزون', 'expense', FALSE)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS adjustments (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    doc_date     DATE NOT NULL,
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    kind         TEXT NOT NULL,                    -- increase | decrease
    reason_code  TEXT NOT NULL,                    -- كود السبب من القايمة
    reason_text  TEXT NOT NULL DEFAULT '',         -- نص حر (إجباري لو السبب «أخرى»)
    notes        TEXT NOT NULL DEFAULT '',
    total_value  NUMERIC(16,2) NOT NULL DEFAULT 0,
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS adjustments_date_idx ON adjustments(doc_date);

CREATE TABLE IF NOT EXISTS adjustment_lines (
    id          SERIAL PRIMARY KEY,
    doc_id      INT NOT NULL REFERENCES adjustments(id),
    lot_id      INT NOT NULL REFERENCES lots(id),
    product_id  INT,
    color_id    INT,
    kilos       NUMERIC(14,3) NOT NULL,
    count_tops  INT NOT NULL DEFAULT 0,
    cost_per_kg NUMERIC(14,4) NOT NULL DEFAULT 0,
    value       NUMERIC(16,2) NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS adjustment_lines_doc_idx ON adjustment_lines(doc_id);
