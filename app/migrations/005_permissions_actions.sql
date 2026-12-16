-- 005: الصلاحيات 4 إجراءات لكل شاشة (إضافة/تعديل/استفسار/إلغاء)
-- can_view = يقدر يفتح الشاشة، can_inquire = وضع الاستفسار،
-- can_add / can_edit / can_cancel = الأوامر التلاتة التانية.

ALTER TABLE role_permissions ADD COLUMN IF NOT EXISTS can_add      BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE role_permissions ADD COLUMN IF NOT EXISTS can_inquire  BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE role_permissions ADD COLUMN IF NOT EXISTS can_cancel   BOOLEAN NOT NULL DEFAULT FALSE;

-- اللي كان "عرض" بقى "استفسار"، واللي كان "تعديل" بقى إضافة/تعديل/إلغاء
UPDATE role_permissions SET can_inquire = TRUE
 WHERE can_view = TRUE AND can_inquire = FALSE;
UPDATE role_permissions SET can_add = TRUE
 WHERE can_edit = TRUE AND can_add = FALSE;
UPDATE role_permissions SET can_cancel = TRUE
 WHERE can_edit = TRUE AND can_cancel = FALSE;
