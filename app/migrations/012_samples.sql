-- العينات (§5.2): عينة للعميل بالكيلو من لوط، بتتخصم من المخزن وتتقيّد تكلفة عينات 5300.

CREATE TABLE IF NOT EXISTS samples (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    serial       TEXT NOT NULL DEFAULT '',
    doc_date     DATE NOT NULL,
    customer_id  INT REFERENCES customers(id),
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sample_lines (
    id         SERIAL PRIMARY KEY,
    doc_id     INT NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
    lot_id     INT NOT NULL REFERENCES lots(id),
    kilos      NUMERIC(14,3) NOT NULL CHECK (kilos > 0),
    count_tops INT NOT NULL DEFAULT 0 CHECK (count_tops >= 0)
);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = 'seq_samples' AND relkind = 'S') THEN
        CREATE SEQUENCE seq_samples;
        PERFORM setval('seq_samples',
                       COALESCE((SELECT MAX(sys_no) FROM samples), 0) + 1, false);
    END IF;
END $$;
