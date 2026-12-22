-- 027: تقسيم «استعلام المخزون» لست شاشات
-- (رصيد باللوط / رصيد مجمّع / قيمة) × (الجاهز / الخام).
-- اللي كان معاه صلاحية «استعلام المخزون» بياخد نفس الصلاحيات على الست شاشات.

INSERT INTO role_permissions (role_id, screen_key, can_view, can_edit,
                              can_add, can_inquire, can_cancel)
SELECT rp.role_id, s.key, rp.can_view, rp.can_edit,
       rp.can_add, rp.can_inquire, rp.can_cancel
FROM role_permissions rp
CROSS JOIN (VALUES ('stock_lot_ready'), ('stock_total_ready'),
                   ('stock_value_ready'), ('stock_lot_raw'),
                   ('stock_total_raw'), ('stock_value_raw')) AS s(key)
WHERE rp.screen_key = 'stock_inquiry'
ON CONFLICT (role_id, screen_key) DO NOTHING;
