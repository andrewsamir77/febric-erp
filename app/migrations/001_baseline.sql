-- 001: الشيمة الأساسية (المراحل 1-3)
-- ===== إعدادات البرنامج =====
CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

-- ===== المستخدمين والصلاحيات =====
CREATE TABLE IF NOT EXISTS roles (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    see_prices  BOOLEAN NOT NULL DEFAULT FALSE,
    is_admin    BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS role_permissions (
    role_id     INT NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    screen_key  TEXT NOT NULL,
    can_view    BOOLEAN NOT NULL DEFAULT FALSE,
    can_edit    BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (role_id, screen_key)
);
CREATE TABLE IF NOT EXISTS users (
    id             SERIAL PRIMARY KEY,
    username       TEXT NOT NULL UNIQUE,
    full_name      TEXT NOT NULL DEFAULT '',
    password_hash  TEXT NOT NULL,
    role_id        INT NOT NULL REFERENCES roles(id),
    active         BOOLEAN NOT NULL DEFAULT TRUE
);

-- ===== الأكواد (الكود = id تلقائي) =====
CREATE TABLE IF NOT EXISTS products   (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS colors     (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS suppliers  (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, phone TEXT NOT NULL DEFAULT '', active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS customers  (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, phone TEXT NOT NULL DEFAULT '', active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS warehouses (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, address TEXT NOT NULL DEFAULT '', active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS dyehouses  (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, address TEXT NOT NULL DEFAULT '', active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS branches   (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, active BOOLEAN NOT NULL DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS sales_reps (id SERIAL PRIMARY KEY, name TEXT NOT NULL UNIQUE, phone TEXT NOT NULL DEFAULT '', active BOOLEAN NOT NULL DEFAULT TRUE);

-- ===== المرحلة 2: اللوطات والمستندات =====
-- كل سطر شراء بيعمل لوط لوحده، والمخزون كله بيتحسب من اللوطات.
CREATE TABLE IF NOT EXISTS lots (
    id              SERIAL PRIMARY KEY,
    lot_no          TEXT NOT NULL UNIQUE,
    product_id      INT NOT NULL REFERENCES products(id),
    color_id        INT REFERENCES colors(id),
    stage           TEXT NOT NULL DEFAULT 'ready',   -- ready جاهز | raw خام عند المصبغة | dyed مصبوغ
    supplier_id     INT REFERENCES suppliers(id),
    dyehouse_id     INT REFERENCES dyehouses(id),
    warehouse_id    INT REFERENCES warehouses(id),
    kilos           NUMERIC(14,3) NOT NULL DEFAULT 0,   -- الكيلو اللي اتشرى أو اتبعت للمصبغة
    count_tops      INT NOT NULL DEFAULT 0,
    kilos_available NUMERIC(14,3) NOT NULL DEFAULT 0,
    count_available INT NOT NULL DEFAULT 0,
    cost_per_kg     NUMERIC(14,4) NOT NULL DEFAULT 0,
    received        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMP NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS lots_stage_idx ON lots(stage);
CREATE INDEX IF NOT EXISTS lots_wh_idx ON lots(warehouse_id);

CREATE TABLE IF NOT EXISTS purchases (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,          -- الرقم الآلي
    serial       TEXT NOT NULL DEFAULT '',     -- رقم فاتورة المورد
    doc_date     DATE NOT NULL,
    kind         TEXT NOT NULL,                -- ready | raw
    supplier_id  INT NOT NULL REFERENCES suppliers(id),
    warehouse_id INT REFERENCES warehouses(id),
    dyehouse_id  INT REFERENCES dyehouses(id),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS purchase_lines (
    id         SERIAL PRIMARY KEY,
    doc_id     INT NOT NULL REFERENCES purchases(id) ON DELETE CASCADE,
    product_id INT NOT NULL REFERENCES products(id),
    color_id   INT REFERENCES colors(id),
    kilos      NUMERIC(14,3) NOT NULL,
    count_tops INT NOT NULL,
    price      NUMERIC(14,4) NOT NULL,
    lot_id     INT REFERENCES lots(id)
);

CREATE TABLE IF NOT EXISTS dye_receipts (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    serial       TEXT NOT NULL DEFAULT '',
    doc_date     DATE NOT NULL,
    dyehouse_id  INT NOT NULL REFERENCES dyehouses(id),
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS dye_receipt_lines (
    id             SERIAL PRIMARY KEY,
    doc_id         INT NOT NULL REFERENCES dye_receipts(id) ON DELETE CASCADE,
    lot_id         INT NOT NULL UNIQUE REFERENCES lots(id),   -- اللوط بيتستلم مرة واحدة
    raw_kilos      NUMERIC(14,3) NOT NULL,
    finished_kilos NUMERIC(14,3) NOT NULL,
    count_tops     INT NOT NULL,
    dye_price      NUMERIC(14,4) NOT NULL,
    pack_price     NUMERIC(14,4) NOT NULL,
    total_cost     NUMERIC(14,2) NOT NULL,
    cost_per_kg    NUMERIC(14,4) NOT NULL
);

CREATE TABLE IF NOT EXISTS sales_invoices (
    id            SERIAL PRIMARY KEY,
    sys_no        INT NOT NULL UNIQUE,
    serial        TEXT NOT NULL DEFAULT '',
    doc_date      DATE NOT NULL,
    customer_id   INT NOT NULL REFERENCES customers(id),
    sales_rep_id  INT REFERENCES sales_reps(id),
    warehouse_id  INT REFERENCES warehouses(id),  -- المخزن اللي البضاعة خرجت منه
    payment       TEXT NOT NULL DEFAULT 'cash',   -- cash | credit
    notes         TEXT NOT NULL DEFAULT '',
    total         NUMERIC(14,2) NOT NULL DEFAULT 0,
    created_at    TIMESTAMP NOT NULL DEFAULT now()
);
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS warehouse_id INT REFERENCES warehouses(id);

CREATE TABLE IF NOT EXISTS sales_invoice_lines (
    id           SERIAL PRIMARY KEY,
    doc_id       INT NOT NULL REFERENCES sales_invoices(id) ON DELETE CASCADE,
    lot_id       INT NOT NULL REFERENCES lots(id),
    warehouse_id INT REFERENCES warehouses(id),
    kilos        NUMERIC(14,3) NOT NULL,
    count_tops   INT NOT NULL,
    price        NUMERIC(14,4) NOT NULL
);
CREATE INDEX IF NOT EXISTS sil_lot_idx ON sales_invoice_lines(lot_id);

-- ===== المرحلة 3: المرتجعات والتحويلات =====
-- لوط فرعي: لما ننقل جزء من لوط لمخزن تاني بنعمل لوط بنفس التكلفة واللون
ALTER TABLE lots ADD COLUMN IF NOT EXISTS parent_lot_id INT REFERENCES lots(id);

-- رصيد اللوط في كل مخزن: اللوط بيفضل هو هو (نفس الرقم والصنف واللون والتكلفة)،
-- والكمية بتتسجل في المخزن اللي هي فيه فعلاً. عمود lots.kilos_available بيفضل
-- إجمالي اللوط على كل المخازن، والتفصيل هنا.
CREATE TABLE IF NOT EXISTS lot_stock (
    lot_id       INT NOT NULL REFERENCES lots(id) ON DELETE CASCADE,
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    kilos        NUMERIC(14,3) NOT NULL DEFAULT 0,
    count_tops   INT NOT NULL DEFAULT 0,
    PRIMARY KEY (lot_id, warehouse_id)
);
CREATE INDEX IF NOT EXISTS lot_stock_wh_idx ON lot_stock(warehouse_id);

-- ترحيل مرة واحدة: أي لوط ليه مخزن ورصيد وما لوش سطور تفصيل، بنعمل له سطر
-- بالمخزن اللي هو فيه. بعد كده السطور هي المصدر، فمفيش تكرار ولا تصفير.
INSERT INTO lot_stock(lot_id, warehouse_id, kilos, count_tops)
SELECT l.id, l.warehouse_id, l.kilos_available, l.count_available
FROM lots l
WHERE l.warehouse_id IS NOT NULL
  AND (l.kilos_available <> 0 OR l.count_available <> 0)
  AND NOT EXISTS (SELECT 1 FROM lot_stock s WHERE s.lot_id = l.id)
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS returns_supplier (
    id          SERIAL PRIMARY KEY,
    sys_no      INT NOT NULL UNIQUE,
    serial      TEXT NOT NULL DEFAULT '',
    doc_date    DATE NOT NULL,
    kind        TEXT NOT NULL,
    supplier_id INT NOT NULL REFERENCES suppliers(id),
    dyehouse_id INT REFERENCES dyehouses(id),   -- للمرتجع الخام: المصبغة اللي رجع منها
    warehouse_id INT REFERENCES warehouses(id), -- للمرتجع الجاهز: المخزن اللي خرج منه
    notes       TEXT NOT NULL DEFAULT '',
    total       NUMERIC(14,2) NOT NULL DEFAULT 0,
    created_at  TIMESTAMP NOT NULL DEFAULT now()
);
ALTER TABLE returns_supplier ADD COLUMN IF NOT EXISTS dyehouse_id INT REFERENCES dyehouses(id);
ALTER TABLE returns_supplier ADD COLUMN IF NOT EXISTS warehouse_id INT REFERENCES warehouses(id);

CREATE TABLE IF NOT EXISTS return_supplier_lines (
    id           SERIAL PRIMARY KEY,
    doc_id       INT NOT NULL REFERENCES returns_supplier(id) ON DELETE CASCADE,
    lot_id       INT NOT NULL REFERENCES lots(id),
    warehouse_id INT REFERENCES warehouses(id),
    kilos        NUMERIC(14,3) NOT NULL,
    count_tops   INT NOT NULL,
    price        NUMERIC(14,4) NOT NULL,
    total        NUMERIC(14,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS returns_customer (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    serial       TEXT NOT NULL DEFAULT '',
    doc_date     DATE NOT NULL,
    customer_id  INT NOT NULL REFERENCES customers(id),
    sales_rep_id INT REFERENCES sales_reps(id),
    warehouse_id INT REFERENCES warehouses(id),  -- المخزن اللي المرتجع دخل فيه
    notes        TEXT NOT NULL DEFAULT '',
    total        NUMERIC(14,2) NOT NULL DEFAULT 0,
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);
ALTER TABLE returns_customer ADD COLUMN IF NOT EXISTS warehouse_id INT REFERENCES warehouses(id);

CREATE TABLE IF NOT EXISTS return_customer_lines (
    id           SERIAL PRIMARY KEY,
    doc_id       INT NOT NULL REFERENCES returns_customer(id) ON DELETE CASCADE,
    lot_id       INT NOT NULL REFERENCES lots(id),
    warehouse_id INT REFERENCES warehouses(id),
    kilos        NUMERIC(14,3) NOT NULL,
    count_tops   INT NOT NULL,
    price        NUMERIC(14,4) NOT NULL,
    total        NUMERIC(14,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS transfers (
    id                SERIAL PRIMARY KEY,
    sys_no            INT NOT NULL UNIQUE,
    serial            TEXT NOT NULL DEFAULT '',
    doc_date          DATE NOT NULL,
    from_warehouse_id INT NOT NULL REFERENCES warehouses(id),
    to_warehouse_id   INT NOT NULL REFERENCES warehouses(id),
    notes             TEXT NOT NULL DEFAULT '',
    created_at        TIMESTAMP NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS transfer_lines (
    id          SERIAL PRIMARY KEY,
    doc_id      INT NOT NULL REFERENCES transfers(id) ON DELETE CASCADE,
    lot_id      INT NOT NULL REFERENCES lots(id),
    new_lot_id  INT NOT NULL REFERENCES lots(id),
    kilos       NUMERIC(14,3) NOT NULL,
    count_tops  INT NOT NULL
);

CREATE TABLE IF NOT EXISTS dye_transfers (
    id               SERIAL PRIMARY KEY,
    sys_no           INT NOT NULL UNIQUE,
    serial           TEXT NOT NULL DEFAULT '',
    doc_date         DATE NOT NULL,
    from_dyehouse_id INT NOT NULL REFERENCES dyehouses(id),
    to_dyehouse_id   INT NOT NULL REFERENCES dyehouses(id),
    notes            TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMP NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS dye_transfer_lines (
    id         SERIAL PRIMARY KEY,
    doc_id     INT NOT NULL REFERENCES dye_transfers(id) ON DELETE CASCADE,
    lot_id     INT NOT NULL REFERENCES lots(id),
    kilos      NUMERIC(14,3) NOT NULL,
    count_tops INT NOT NULL
);

