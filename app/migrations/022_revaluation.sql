-- 022: إعادة تقييم المخزون (شاشة 31)
--
-- بتغيّر تكلفة الكيلو للوط على الرصيد الحالي بس، والفرق بيتقيد:
--   فرق موجب: مدين 1300 مخزون جاهز / دائن 5160 فروق إعادة تقييم
--   فرق سالب: مدين 5160 / دائن 1300

CREATE SEQUENCE IF NOT EXISTS seq_revaluations;

INSERT INTO accounts(code, name, kind, is_group) VALUES
    ('5160', 'فروق إعادة تقييم', 'expense', FALSE)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS revaluations (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    doc_date     DATE NOT NULL,
    warehouse_id INT REFERENCES warehouses(id),   -- NULL = كل المخازن
    notes        TEXT NOT NULL DEFAULT '',
    total_value  NUMERIC(16,2) NOT NULL DEFAULT 0,
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS revaluations_date_idx ON revaluations(doc_date);

CREATE TABLE IF NOT EXISTS revaluation_lines (
    id          SERIAL PRIMARY KEY,
    doc_id      INT NOT NULL REFERENCES revaluations(id),
    lot_id      INT NOT NULL REFERENCES lots(id),
    kilos       NUMERIC(14,3) NOT NULL,
    old_cost    NUMERIC(14,4) NOT NULL DEFAULT 0,
    new_cost    NUMERIC(14,4) NOT NULL DEFAULT 0,
    diff_value  NUMERIC(16,2) NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS revaluation_lines_doc_idx ON revaluation_lines(doc_id);
