-- 024: العمليات الصغيرة — تحديث الإضافات والتجهيز (35) وتحديث بيانات لوط (36)

CREATE SEQUENCE IF NOT EXISTS seq_dye_updates;

CREATE TABLE IF NOT EXISTS dye_updates (
    id          SERIAL PRIMARY KEY,
    sys_no      INT NOT NULL UNIQUE,
    doc_date    DATE NOT NULL,
    receipt_id  INT NOT NULL REFERENCES dye_receipts(id),
    notes       TEXT NOT NULL DEFAULT '',
    added_total NUMERIC(16,2) NOT NULL DEFAULT 0,
    created_at  TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS dye_update_items (
    id      SERIAL PRIMARY KEY,
    doc_id  INT NOT NULL REFERENCES dye_updates(id),
    kind    TEXT NOT NULL,               -- packing | additions | finishing
    amount  NUMERIC(16,2) NOT NULL,
    kilos   NUMERIC(14,3) NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS dye_update_items_doc_idx ON dye_update_items(doc_id);

-- بيانات لوط إضافية بتتعدل من شاشة 36 (من غير كميات ولا تكلفة)
ALTER TABLE lots ADD COLUMN IF NOT EXISTS notes TEXT NOT NULL DEFAULT '';
ALTER TABLE lots ADD COLUMN IF NOT EXISTS internal_desc TEXT NOT NULL DEFAULT '';
