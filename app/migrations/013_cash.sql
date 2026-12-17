-- السندات والخزينة والمصروفات وسحب الشركاء والشيكات (§5، §5.1، §8.3).

CREATE TABLE IF NOT EXISTS receipts (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    serial       TEXT NOT NULL DEFAULT '',
    doc_date     DATE NOT NULL,
    customer_id  INT NOT NULL REFERENCES customers(id),
    amount       NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    method       TEXT NOT NULL CHECK (method IN ('cash', 'cheque')),
    treasury_id  INT REFERENCES treasuries(id),
    rep_id       INT REFERENCES sales_reps(id),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS payments (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    serial       TEXT NOT NULL DEFAULT '',
    doc_date     DATE NOT NULL,
    party_type   TEXT NOT NULL CHECK (party_type IN ('supplier', 'dyehouse', 'partner')),
    party_id     INT NOT NULL,
    amount       NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    method       TEXT NOT NULL CHECK (method IN ('cash', 'discount')),
    treasury_id  INT REFERENCES treasuries(id),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS cheques (
    id                    SERIAL PRIMARY KEY,
    sys_no                INT NOT NULL UNIQUE,
    serial                TEXT NOT NULL DEFAULT '',
    customer_id           INT NOT NULL REFERENCES customers(id),
    cheque_no             TEXT NOT NULL,
    bank                  TEXT NOT NULL DEFAULT '',
    received_on           DATE NOT NULL,
    due_on                DATE NOT NULL,
    amount                NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    status                TEXT NOT NULL DEFAULT 'in_treasury'
                          CHECK (status IN ('in_treasury', 'collected', 'bounced', 'endorsed')),
    treasury_id           INT REFERENCES treasuries(id),
    collected_treasury_id INT REFERENCES treasuries(id),
    supplier_id           INT REFERENCES suppliers(id),
    notes                 TEXT NOT NULL DEFAULT '',
    created_at            TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS expenses (
    id              SERIAL PRIMARY KEY,
    sys_no          INT NOT NULL UNIQUE,
    serial          TEXT NOT NULL DEFAULT '',
    doc_date        DATE NOT NULL,
    expense_type_id INT NOT NULL REFERENCES expense_types(id),
    treasury_id     INT NOT NULL REFERENCES treasuries(id),
    amount          NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    notes           TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS partner_withdrawals (
    id           SERIAL PRIMARY KEY,
    sys_no       INT NOT NULL UNIQUE,
    serial       TEXT NOT NULL DEFAULT '',
    doc_date     DATE NOT NULL,
    partner_id   INT NOT NULL REFERENCES partners(id),
    treasury_id  INT NOT NULL REFERENCES treasuries(id),
    amount       NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMP NOT NULL DEFAULT now()
);

INSERT INTO accounts(code, name, kind, parent_code, is_group)
SELECT '5400', 'مصروفات تشغيل', 'expense', NULL, TRUE
WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE code = '5400');

DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['receipts', 'payments', 'cheques', 'expenses',
                             'partner_withdrawals'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_class
                       WHERE relname = 'seq_' || t AND relkind = 'S') THEN
            EXECUTE format('CREATE SEQUENCE %I', 'seq_' || t);
        END IF;
    END LOOP;
END $$;
