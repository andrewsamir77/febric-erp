-- مخزن الخيوط (المرحلة 1 من المواصفات الناقصة).

CREATE TABLE IF NOT EXISTS yarns (
    id     SERIAL PRIMARY KEY,
    name   TEXT NOT NULL UNIQUE,
    kind   TEXT NOT NULL DEFAULT '',
    unit   TEXT NOT NULL DEFAULT 'كيلو',
    notes  TEXT NOT NULL DEFAULT '',
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS factories (
    id      SERIAL PRIMARY KEY,
    name    TEXT NOT NULL UNIQUE,
    kind    TEXT NOT NULL DEFAULT 'weaving'
            CHECK (kind IN ('weaving', 'shaping', 'finishing')),
    address TEXT NOT NULL DEFAULT '',
    active  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS yarn_purchases (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    serial       TEXT NOT NULL DEFAULT '',
    doc_date     DATE NOT NULL,
    supplier_id  INT NOT NULL REFERENCES suppliers(id),
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    notes        TEXT NOT NULL DEFAULT '',
    priced       BOOLEAN NOT NULL DEFAULT FALSE,
    status       TEXT NOT NULL DEFAULT 'posted',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS yarn_purchase_lines (
    id      SERIAL PRIMARY KEY,
    doc_id  INT NOT NULL REFERENCES yarn_purchases(id) ON DELETE CASCADE,
    yarn_id INT NOT NULL REFERENCES yarns(id),
    kilos   NUMERIC(14,3) NOT NULL CHECK (kilos > 0),
    cones   INT NOT NULL DEFAULT 0 CHECK (cones >= 0),
    price   NUMERIC(14,2),
    posted  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS yarn_moves (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    kind         TEXT NOT NULL CHECK (kind IN ('issue', 'return')),
    doc_date     DATE NOT NULL,
    factory_id   INT NOT NULL REFERENCES factories(id),
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS yarn_move_lines (
    id      SERIAL PRIMARY KEY,
    doc_id  INT NOT NULL REFERENCES yarn_moves(id) ON DELETE CASCADE,
    yarn_id INT NOT NULL REFERENCES yarns(id),
    kilos   NUMERIC(14,3) NOT NULL CHECK (kilos > 0),
    cones   INT NOT NULL DEFAULT 0 CHECK (cones >= 0)
);

-- أرصدة الخيوط: في المخزن أو عهدة عند جهة تصنيع
CREATE TABLE IF NOT EXISTS yarn_balances (
    yarn_id    INT NOT NULL REFERENCES yarns(id),
    place_type TEXT NOT NULL CHECK (place_type IN ('warehouse', 'factory')),
    place_id   INT NOT NULL,
    kilos      NUMERIC(14,3) NOT NULL DEFAULT 0,
    cones      INT NOT NULL DEFAULT 0,
    PRIMARY KEY (yarn_id, place_type, place_id)
);

DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['yarn_purchases', 'yarn_moves'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_class
                       WHERE relname = 'seq_' || t AND relkind = 'S') THEN
            EXECUTE format('CREATE SEQUENCE %I', 'seq_' || t);
        END IF;
    END LOOP;
END $$;

-- حسابات مخزن الخيوط وجهات التصنيع
INSERT INTO accounts(code, name, kind, parent_code, is_group)
SELECT '1320', 'مخزون الخيوط', 'asset', NULL, FALSE
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE code = '1320');
INSERT INTO accounts(code, name, kind, parent_code, is_group)
SELECT '1330', 'خيوط وخام تحت التصنيع', 'asset', NULL, FALSE
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE code = '1330');
INSERT INTO accounts(code, name, kind, parent_code, is_group)
SELECT '2130', 'جهات التصنيع (مستحقات)', 'liability', NULL, FALSE
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE code = '2130');
