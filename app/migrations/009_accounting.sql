-- 009: المحاسبة — دليل حسابات، قيود يومية مزدوجة، ومنع التعديل على المرحّل.

CREATE TABLE IF NOT EXISTS accounts (
    id          SERIAL PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL,              -- asset | liability | equity | revenue | expense
    parent_code TEXT,                       -- الحساب الرئيسي للتفصيلي
    party_type  TEXT NOT NULL DEFAULT '',   -- supplier | customer | dyehouse | treasury | partner
    party_id    INT,
    is_group    BOOLEAN NOT NULL DEFAULT FALSE,   -- حساب رئيسي مش بيتقيد عليه
    active      BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE INDEX IF NOT EXISTS accounts_parent_idx ON accounts(parent_code);

CREATE SEQUENCE IF NOT EXISTS seq_journal_entries;

CREATE TABLE IF NOT EXISTS journal_entries (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    entry_date   DATE NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    source_type  TEXT NOT NULL DEFAULT '',
    source_id    INT,
    reverses_id  INT REFERENCES journal_entries(id),
    status       TEXT NOT NULL DEFAULT 'posted',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by   INT REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS journal_entries_source_idx ON journal_entries(source_type, source_id);
CREATE INDEX IF NOT EXISTS journal_entries_date_idx ON journal_entries(entry_date);

CREATE TABLE IF NOT EXISTS journal_lines (
    id         SERIAL PRIMARY KEY,
    entry_id   INT NOT NULL REFERENCES journal_entries(id),
    account_id INT NOT NULL REFERENCES accounts(id),
    debit      NUMERIC(14,2) NOT NULL DEFAULT 0,
    credit     NUMERIC(14,2) NOT NULL DEFAULT 0,
    note       TEXT NOT NULL DEFAULT '',
    CONSTRAINT journal_line_one_side CHECK (
        debit >= 0 AND credit >= 0 AND NOT (debit > 0 AND credit > 0))
);
CREATE INDEX IF NOT EXISTS journal_lines_entry_idx ON journal_lines(entry_id);
CREATE INDEX IF NOT EXISTS journal_lines_account_idx ON journal_lines(account_id);

-- القيود المرحّلة إلحاقية: التصحيح بقيد عكسي، مش بتعديل ولا حذف
DROP TRIGGER IF EXISTS journal_entries_append_only ON journal_entries;
CREATE TRIGGER journal_entries_append_only BEFORE UPDATE OR DELETE ON journal_entries
FOR EACH ROW EXECUTE FUNCTION forbid_change();

DROP TRIGGER IF EXISTS journal_lines_append_only ON journal_lines;
CREATE TRIGGER journal_lines_append_only BEFORE UPDATE OR DELETE ON journal_lines
FOR EACH ROW EXECUTE FUNCTION forbid_change();

-- دليل الحسابات الافتراضي (spec §8.2) — يتزرع مرة واحدة ويتعدل من الأدمن
INSERT INTO accounts(code, name, kind, is_group) VALUES
    ('1100', 'الخزائن (نقدية)', 'asset', TRUE),
    ('1110', 'البنك', 'asset', FALSE),
    ('1120', 'الشيكات تحت التحصيل', 'asset', FALSE),
    ('1200', 'العملاء (مدينون)', 'asset', TRUE),
    ('1300', 'مخزون منتج جاهز', 'asset', FALSE),
    ('1310', 'خام عند المصابغ', 'asset', FALSE),
    ('2100', 'الموردون (دائنون)', 'liability', TRUE),
    ('2200', 'المصابغ (مستحقات)', 'liability', TRUE),
    ('3100', 'رأس المال / أرصدة افتتاحية', 'equity', FALSE),
    ('3200', 'أرباح محتجزة', 'equity', FALSE),
    ('3300', 'جاري الشركاء / سحبات', 'equity', TRUE),
    ('4100', 'إيرادات المبيعات', 'revenue', FALSE),
    ('4200', 'مردودات المبيعات', 'revenue', FALSE),
    ('4300', 'خصم مسموح به', 'revenue', FALSE),
    ('4400', 'خصم مكتسب (من الموردين)', 'revenue', FALSE),
    ('5100', 'تكلفة البضاعة المباعة', 'expense', FALSE),
    ('5200', 'فروق تكلفة (تسوية)', 'expense', FALSE),
    ('5300', 'تكلفة العينات', 'expense', FALSE)
ON CONFLICT (code) DO NOTHING;

-- خزينة رئيسية افتراضية: القيود النقدية بتتقيّد عليها لحد ما شاشة الخزائن تتبني
INSERT INTO accounts(code, name, kind, parent_code) VALUES
    ('1100-0', 'الخزينة الرئيسية', 'asset', '1100')
ON CONFLICT (code) DO NOTHING;
