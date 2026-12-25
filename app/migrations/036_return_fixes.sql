-- بند 4: مرتجع العميل بقى رصيد للعميل دايمًا، والسداد بسند صرف من الخزينة أو البنك.
ALTER TABLE payments DROP CONSTRAINT IF EXISTS payments_party_type_check;
ALTER TABLE payments ADD CONSTRAINT payments_party_type_check
  CHECK (party_type IN ('supplier', 'dyehouse', 'partner', 'customer'));

-- بند 5: سطر مرتجع العميل مربوط بسطر الفاتورة اللي العميل اشترى بيه.
ALTER TABLE return_customer_lines
  ADD COLUMN IF NOT EXISTS sale_line_id INT REFERENCES sales_invoice_lines(id);
