-- 002: القواعد المعمارية — دفتر المخزون، الأرصدة، سجل التدقيق، نسخ المستندات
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
