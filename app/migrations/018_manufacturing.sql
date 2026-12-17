-- 018: وحدة التصنيع (شاشات 23 → 26) — أوامر تصنيع، استلام قماش، تسعير، مرتجع
--
-- الخام أو الخيوط بتخرج من المخزن لعهدة مصنع النسيج بقيد تحويل
-- (مدين 1330 خيوط وخام تحت التصنيع / دائن 1310 خام عند المصابغ + 1320 مخزون الخيوط)،
-- والاستلام بيكتب القيد النهائي (مدين 1300 مخزون جاهز / دائن 1330 + 2130 أجرة التصنيع).

CREATE SEQUENCE IF NOT EXISTS seq_mfg_orders;
CREATE SEQUENCE IF NOT EXISTS seq_mfg_receipts;
CREATE SEQUENCE IF NOT EXISTS seq_mfg_returns;

CREATE TABLE IF NOT EXISTS manufacturing_orders (
    id            SERIAL PRIMARY KEY,
    sys_no        INT NOT NULL UNIQUE,
    doc_date      DATE NOT NULL,
    factory_id    INT NOT NULL REFERENCES factories(id),
    warehouse_id  INT NOT NULL REFERENCES warehouses(id),
    notes         TEXT NOT NULL DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'posted',   -- posted | closed | cancelled
    created_at    TIMESTAMP NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS mfg_orders_factory_idx ON manufacturing_orders(factory_id);

CREATE TABLE IF NOT EXISTS manufacturing_order_lines (
    id           SERIAL PRIMARY KEY,
    doc_id       INT NOT NULL REFERENCES manufacturing_orders(id),
    input_type   TEXT NOT NULL,                     -- raw | yarn
    lot_id       INT REFERENCES lots(id),
    yarn_id      INT REFERENCES yarns(id),
    kilos        NUMERIC(14,3) NOT NULL,
    cones        INT NOT NULL DEFAULT 0,
    count_tops   INT NOT NULL DEFAULT 0,
    cost_per_kg  NUMERIC(14,4) NOT NULL DEFAULT 0,
    value        NUMERIC(16,2) NOT NULL DEFAULT 0,
    CONSTRAINT mfg_input_one_kind CHECK (
        (input_type = 'raw' AND lot_id IS NOT NULL AND yarn_id IS NULL) OR
        (input_type = 'yarn' AND yarn_id IS NOT NULL AND lot_id IS NULL))
);

-- العهدة عند المصنع لكل سطر أمر: بتقل بالاستلام وبترجع بالمرتجع أو الإقفال
CREATE TABLE IF NOT EXISTS mfg_custody (
    id           SERIAL PRIMARY KEY,
    order_id     INT NOT NULL REFERENCES manufacturing_orders(id),
    line_id      INT NOT NULL REFERENCES manufacturing_order_lines(id),
    factory_id   INT NOT NULL REFERENCES factories(id),
    input_type   TEXT NOT NULL,
    lot_id       INT REFERENCES lots(id),
    yarn_id      INT REFERENCES yarns(id),
    kilos        NUMERIC(14,3) NOT NULL DEFAULT 0,
    cones        INT NOT NULL DEFAULT 0,
    count_tops   INT NOT NULL DEFAULT 0,
    cost_per_kg  NUMERIC(14,4) NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS mfg_custody_order_idx ON mfg_custody(order_id);

CREATE TABLE IF NOT EXISTS mfg_receipts (
    id            SERIAL PRIMARY KEY,
    sys_no        INT NOT NULL UNIQUE,
    serial        TEXT NOT NULL DEFAULT '',
    doc_date      DATE NOT NULL,
    factory_id    INT NOT NULL REFERENCES factories(id),
    order_id      INT REFERENCES manufacturing_orders(id),
    warehouse_id  INT NOT NULL REFERENCES warehouses(id),
    notes         TEXT NOT NULL DEFAULT '',
    priced        BOOLEAN NOT NULL DEFAULT FALSE,
    fee_basis     TEXT NOT NULL DEFAULT 'input',    -- input | output
    input_kilos   NUMERIC(14,3) NOT NULL DEFAULT 0,
    input_raw     NUMERIC(16,2) NOT NULL DEFAULT 0,
    input_yarn    NUMERIC(16,2) NOT NULL DEFAULT 0,
    created_at    TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mfg_receipt_lines (
    id           SERIAL PRIMARY KEY,
    doc_id       INT NOT NULL REFERENCES mfg_receipts(id),
    product_id   INT NOT NULL REFERENCES products(id),
    color_id     INT REFERENCES colors(id),
    kilos        NUMERIC(14,3) NOT NULL,
    count_tops   INT NOT NULL DEFAULT 0,
    mfg_price    NUMERIC(14,4),
    total_cost   NUMERIC(16,2),
    cost_per_kg  NUMERIC(14,4),
    lot_id       INT REFERENCES lots(id),
    posted       BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS mfg_receipt_lines_doc_idx ON mfg_receipt_lines(doc_id);

CREATE TABLE IF NOT EXISTS mfg_returns (
    id            SERIAL PRIMARY KEY,
    sys_no        INT NOT NULL UNIQUE,
    doc_date      DATE NOT NULL,
    factory_id    INT NOT NULL REFERENCES factories(id),
    warehouse_id  INT NOT NULL REFERENCES warehouses(id),
    reason        TEXT NOT NULL,
    notes         TEXT NOT NULL DEFAULT '',
    created_at    TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mfg_return_lines (
    id          SERIAL PRIMARY KEY,
    doc_id      INT NOT NULL REFERENCES mfg_returns(id),
    lot_id      INT NOT NULL REFERENCES lots(id),
    kilos       NUMERIC(14,3) NOT NULL,
    count_tops  INT NOT NULL DEFAULT 0,
    cost_per_kg NUMERIC(14,4) NOT NULL DEFAULT 0,
    value       NUMERIC(16,2) NOT NULL DEFAULT 0
);
