-- 019: وحدة التخطيط (شاشة 27) — أوامر تخطيط تنظيمية بدون أثر مخزني أو محاسبي
CREATE SEQUENCE IF NOT EXISTS seq_plan_orders;

CREATE TABLE IF NOT EXISTS plan_orders (
    id          SERIAL PRIMARY KEY,
    sys_no      INT NOT NULL UNIQUE,
    doc_date    DATE NOT NULL,
    customer_id INT REFERENCES customers(id),
    due_date    DATE,
    status      TEXT NOT NULL DEFAULT 'open',   -- open | running | done | cancelled
    notes       TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS plan_order_lines (
    id           SERIAL PRIMARY KEY,
    doc_id       INT NOT NULL REFERENCES plan_orders(id),
    product_id   INT NOT NULL REFERENCES products(id),
    color_id     INT REFERENCES colors(id),
    kilos        NUMERIC(14,3) NOT NULL DEFAULT 0,
    count_tops   INT NOT NULL DEFAULT 0,
    mfg_order_id INT REFERENCES manufacturing_orders(id)
);
CREATE INDEX IF NOT EXISTS plan_lines_doc_idx ON plan_order_lines(doc_id);
