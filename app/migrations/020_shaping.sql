-- 020: التشكيل ومتابعته (شاشات 28 → 29)
--
-- إرسال قماش جاهز لجهة تشكيل: حركة مخزون فقط (بدون قيد) — القماش بيفضل على 1300.
-- الاستلام: تكلفة التشكيل بتتوزع على الكيلو الراجع، والقيد مدين 1300 / دائن 2130.

CREATE SEQUENCE IF NOT EXISTS seq_shaping_sends;
CREATE SEQUENCE IF NOT EXISTS seq_shaping_receipts;

CREATE TABLE IF NOT EXISTS shaping_sends (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    doc_date     DATE NOT NULL,
    factory_id   INT NOT NULL REFERENCES factories(id),
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    notes        TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'posted',   -- posted | closed | cancelled
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS shaping_send_lines (
    id          SERIAL PRIMARY KEY,
    doc_id      INT NOT NULL REFERENCES shaping_sends(id),
    lot_id      INT NOT NULL REFERENCES lots(id),
    kilos       NUMERIC(14,3) NOT NULL,
    count_tops  INT NOT NULL DEFAULT 0,
    cost_per_kg NUMERIC(14,4) NOT NULL DEFAULT 0,
    value       NUMERIC(16,2) NOT NULL DEFAULT 0
);

-- العهدة عند المشكّل لكل سطر إرسال
CREATE TABLE IF NOT EXISTS shaping_custody (
    id          SERIAL PRIMARY KEY,
    send_id     INT NOT NULL REFERENCES shaping_sends(id),
    line_id     INT NOT NULL REFERENCES shaping_send_lines(id),
    factory_id  INT NOT NULL REFERENCES factories(id),
    lot_id      INT NOT NULL REFERENCES lots(id),
    kilos       NUMERIC(14,3) NOT NULL DEFAULT 0,
    count_tops  INT NOT NULL DEFAULT 0,
    cost_per_kg NUMERIC(14,4) NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS shaping_receipts (
    id          SERIAL PRIMARY KEY,
    sys_no      INT NOT NULL UNIQUE,
    serial      TEXT NOT NULL DEFAULT '',
    doc_date    DATE NOT NULL,
    factory_id  INT NOT NULL REFERENCES factories(id),
    send_id     INT REFERENCES shaping_sends(id),
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    notes       TEXT NOT NULL DEFAULT '',
    priced      BOOLEAN NOT NULL DEFAULT FALSE,
    sent_kilos  NUMERIC(14,3) NOT NULL DEFAULT 0,
    sent_value  NUMERIC(16,2) NOT NULL DEFAULT 0,
    created_at  TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS shaping_receipt_lines (
    id          SERIAL PRIMARY KEY,
    doc_id      INT NOT NULL REFERENCES shaping_receipts(id),
    lot_id      INT NOT NULL REFERENCES lots(id),
    product_id  INT NOT NULL REFERENCES products(id),
    color_id    INT REFERENCES colors(id),
    kilos       NUMERIC(14,3) NOT NULL,
    count_tops  INT NOT NULL DEFAULT 0,
    shape_price NUMERIC(14,4),
    total_cost  NUMERIC(16,2),
    cost_per_kg NUMERIC(14,4),
    posted      BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS shaping_lines_doc_idx ON shaping_receipt_lines(doc_id);
