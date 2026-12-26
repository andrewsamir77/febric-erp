-- مستند «تصحيح تكلفة» (مراجعة 26 ديسمبر): بيعدّل تكلفة اللوط ويوزّع الفرق —
-- الجزء اللي لسه في المخزن على 1300، والجزء اللي اتباع على 5100 (تكلفة المبيعات)
-- — من غير ما يلمس أي فاتورة. الفرق كله على 5160 فروق إعادة التقييم.
CREATE SEQUENCE IF NOT EXISTS seq_cost_corrections;
CREATE TABLE IF NOT EXISTS cost_corrections (
    id          SERIAL PRIMARY KEY,
    sys_no      INT NOT NULL UNIQUE,
    doc_date    DATE NOT NULL,
    reason      TEXT NOT NULL,
    notes       TEXT NOT NULL DEFAULT '',
    total_inventory NUMERIC(16,2) NOT NULL DEFAULT 0,
    total_cogs      NUMERIC(16,2) NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'posted',
    cancel_reason TEXT NOT NULL DEFAULT '',
    cancelled_at TIMESTAMPTZ,
    cancelled_by INT,
    created_at  TIMESTAMP NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS cost_correction_lines (
    id         SERIAL PRIMARY KEY,
    doc_id     INT NOT NULL REFERENCES cost_corrections(id) ON DELETE CASCADE,
    lot_id     INT NOT NULL REFERENCES lots(id),
    old_cost   NUMERIC(14,4) NOT NULL,
    new_cost   NUMERIC(14,4) NOT NULL,
    kilos      NUMERIC(14,3) NOT NULL,
    sold_kilos NUMERIC(14,3) NOT NULL DEFAULT 0,
    inv_diff   NUMERIC(16,2) NOT NULL DEFAULT 0,
    cogs_diff  NUMERIC(16,2) NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS cost_correction_lines_doc_idx ON cost_correction_lines(doc_id);
