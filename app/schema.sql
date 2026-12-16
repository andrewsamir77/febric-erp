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

-- ===== المرحلة 4: دفتر المخزون وسجل التدقيق وأرقام المستندات =====
-- القواعد المعمارية الملزمة: stock_ledger إلحاقي وهو مصدر الحقيقة،
-- stock_balances مجمّع بيتحدّث في نفس المعاملة، و audit_log لكل إجراء.

-- أرقام آلية بالتسلسل: ما تتكررش حتى مع مستخدمين بيحفظوا في نفس اللحظة
DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['purchases', 'dye_receipts', 'sales_invoices',
                             'returns_supplier', 'returns_customer',
                             'transfers', 'dye_transfers'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_class
                       WHERE relname = 'seq_' || t AND relkind = 'S') THEN
            EXECUTE format('CREATE SEQUENCE %I', 'seq_' || t);
            EXECUTE format(
                'SELECT setval(%L, COALESCE((SELECT MAX(sys_no) FROM %I), 0) + 1, false)',
                'seq_' || t, t);
        END IF;
    END LOOP;
END $$;

-- دفتر حركات المخزون: إلحاق فقط، مفيش تعديل ولا حذف
CREATE TABLE IF NOT EXISTS stock_ledger (
    id           BIGSERIAL PRIMARY KEY,
    ts           TIMESTAMPTZ NOT NULL DEFAULT now(),
    doc_type     TEXT NOT NULL,                    -- نوع المستند
    doc_id       INT NOT NULL,
    doc_line_id  INT,
    lot_id       INT NOT NULL REFERENCES lots(id),
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    kilos        NUMERIC(14,3) NOT NULL,           -- موجب داخل، سالب خارج
    count_tops   INT NOT NULL DEFAULT 0,
    user_id      INT REFERENCES users(id),
    note         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS stock_ledger_lot_idx ON stock_ledger(lot_id, warehouse_id);
CREATE INDEX IF NOT EXISTS stock_ledger_doc_idx ON stock_ledger(doc_type, doc_id);

CREATE OR REPLACE FUNCTION forbid_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'الجدول % إلحاقي: ممنوع التعديل أو الحذف', TG_TABLE_NAME;
END $$;

DROP TRIGGER IF EXISTS stock_ledger_append_only ON stock_ledger;
CREATE TRIGGER stock_ledger_append_only BEFORE UPDATE OR DELETE ON stock_ledger
FOR EACH ROW EXECUTE FUNCTION forbid_change();

-- رصيد اللوط في كل مخزن (مجمّع من الدفتر، بيتحدّث في نفس المعاملة)
CREATE TABLE IF NOT EXISTS stock_balances (
    lot_id       INT NOT NULL REFERENCES lots(id) ON DELETE CASCADE,
    warehouse_id INT NOT NULL REFERENCES warehouses(id),
    kilos        NUMERIC(14,3) NOT NULL DEFAULT 0,
    count_tops   INT NOT NULL DEFAULT 0,
    PRIMARY KEY (lot_id, warehouse_id)
);
CREATE INDEX IF NOT EXISTS stock_balances_wh_idx ON stock_balances(warehouse_id);

-- ترحيل من النسخة السابقة (lot_stock) لو موجود
DO $$
BEGIN
    IF to_regclass('lot_stock') IS NOT NULL THEN
        INSERT INTO stock_balances(lot_id, warehouse_id, kilos, count_tops)
        SELECT lot_id, warehouse_id, kilos, count_tops FROM lot_stock
        ON CONFLICT (lot_id, warehouse_id) DO NOTHING;
        DROP TABLE lot_stock;
    END IF;
END $$;

-- رصيد افتتاحي في الدفتر لأي رصيد موجود من غير حركات (مرة واحدة بس)
INSERT INTO stock_ledger(doc_type, doc_id, lot_id, warehouse_id, kilos, count_tops, note)
SELECT 'opening', 0, b.lot_id, b.warehouse_id, b.kilos, b.count_tops,
       'رصيد افتتاحي مرحّل من النسخة السابقة'
FROM stock_balances b
WHERE (b.kilos <> 0 OR b.count_tops <> 0)
  AND NOT EXISTS (SELECT 1 FROM stock_ledger l
                  WHERE l.lot_id = b.lot_id AND l.warehouse_id = b.warehouse_id);

-- سجل التدقيق: مين عمل إيه وامتى
CREATE TABLE IF NOT EXISTS audit_log (
    id        BIGSERIAL PRIMARY KEY,
    ts        TIMESTAMPTZ NOT NULL DEFAULT now(),
    user_id   INT REFERENCES users(id),
    username  TEXT NOT NULL DEFAULT '',
    action    TEXT NOT NULL,          -- create | edit | cancel | login | permission | price
    entity    TEXT NOT NULL,          -- نوع المستند أو السجل
    entity_id INT,
    doc_no    TEXT NOT NULL DEFAULT '',
    details   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS audit_log_entity_idx ON audit_log(entity, entity_id);
CREATE INDEX IF NOT EXISTS audit_log_ts_idx ON audit_log(ts);

-- نسخ المستندات القديمة عند التعديل (versioning)
CREATE TABLE IF NOT EXISTS doc_versions (
    entity     TEXT NOT NULL,
    entity_id  INT NOT NULL,
    version    INT NOT NULL,
    snapshot   JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    user_id    INT REFERENCES users(id),
    PRIMARY KEY (entity, entity_id, version)
);

-- حالة اللوط: نشط أو ملغي (لو أمر الشراء اللي عمله اتلغى)
ALTER TABLE lots ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';

-- أعمدة الحالة والإصدار لكل مستند (الإلغاء بيسيب الأصل ظاهر بحالته وسببه)
DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['purchases', 'dye_receipts', 'sales_invoices',
                             'returns_supplier', 'returns_customer',
                             'transfers', 'dye_transfers'] LOOP
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT %L',
                       t, 'posted');
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS version INT NOT NULL DEFAULT 1', t);
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMPTZ', t);
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS cancelled_by INT REFERENCES users(id)', t);
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS cancel_reason TEXT NOT NULL DEFAULT %L',
                       t, '');
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ', t);
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS supersedes_id INT', t);
    END LOOP;
END $$;

-- الأوقات TIMESTAMPTZ (بتتعرض بتوقيت القاهرة)، والتواريخ DATE زي ما هي
DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['lots', 'purchases', 'dye_receipts', 'sales_invoices',
                             'returns_supplier', 'returns_customer', 'transfers',
                             'dye_transfers'] LOOP
        IF EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_name = t AND column_name = 'created_at'
                     AND data_type = 'timestamp without time zone') THEN
            EXECUTE format(
                'ALTER TABLE %I ALTER COLUMN created_at TYPE TIMESTAMPTZ '
                'USING created_at AT TIME ZONE %L', t, 'Africa/Cairo');
        END IF;
    END LOOP;
END $$;

-- قيود قاعدة البيانات كخط دفاع تاني (بتتضاف لو البيانات الحالية بتسمح)
DO $$
BEGIN
    ALTER TABLE stock_ledger ADD CONSTRAINT stock_ledger_moves
        CHECK (kilos <> 0 OR count_tops <> 0);
EXCEPTION WHEN duplicate_object THEN NULL; WHEN others THEN NULL;
END $$;
DO $$
BEGIN
    ALTER TABLE purchase_lines ADD CONSTRAINT purchase_lines_kilos_pos CHECK (kilos > 0);
EXCEPTION WHEN duplicate_object THEN NULL; WHEN others THEN NULL;
END $$;
DO $$
BEGIN
    ALTER TABLE purchase_lines ADD CONSTRAINT purchase_lines_price_pos CHECK (price >= 0);
EXCEPTION WHEN duplicate_object THEN NULL; WHEN others THEN NULL;
END $$;
DO $$
BEGIN
    ALTER TABLE sales_invoice_lines ADD CONSTRAINT sales_lines_kilos_pos CHECK (kilos > 0);
EXCEPTION WHEN duplicate_object THEN NULL; WHEN others THEN NULL;
END $$;
DO $$
BEGIN
    ALTER TABLE sales_invoice_lines ADD CONSTRAINT sales_lines_price_pos CHECK (price >= 0);
EXCEPTION WHEN duplicate_object THEN NULL; WHEN others THEN NULL;
END $$;
