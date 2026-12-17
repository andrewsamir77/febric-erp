-- الأرصدة الافتتاحية (§5.3) وسجل الاستيراد من Excel (§11).

CREATE TABLE IF NOT EXISTS opening_docs (
    id         SERIAL PRIMARY KEY,
    sys_no     INT NOT NULL UNIQUE,
    kind       TEXT NOT NULL,
    doc_date   DATE NOT NULL,
    notes      TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS opening_docs_kind_idx ON opening_docs(kind);

CREATE TABLE IF NOT EXISTS opening_lines (
    id          SERIAL PRIMARY KEY,
    doc_id      INT NOT NULL REFERENCES opening_docs(id) ON DELETE CASCADE,
    ref_id      INT,                     -- الطرف أو الخزينة أو اللوط
    lot_id      INT REFERENCES lots(id),
    kilos       NUMERIC(14,3),
    count_tops  INT,
    cost_per_kg NUMERIC(14,2),
    amount      NUMERIC(14,2) NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS import_log (
    id         SERIAL PRIMARY KEY,
    kind       TEXT NOT NULL,
    filename   TEXT NOT NULL DEFAULT '',
    rows       INT NOT NULL DEFAULT 0,
    checksum   TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS import_log_checksum_idx ON import_log(kind, checksum);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'seq_opening' AND relkind = 'S') THEN
        CREATE SEQUENCE seq_opening;
    END IF;
END $$;
