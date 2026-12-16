-- 004: الدخول بالإيميل + إجبار تغيير كلمة المرور

ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ;

-- الإيميل ما يتكررش (وممكن يكون فاضي للمستخدمين القدام)
CREATE UNIQUE INDEX IF NOT EXISTS users_email_uniq
    ON users (lower(email))
    WHERE email IS NOT NULL AND email <> '';
