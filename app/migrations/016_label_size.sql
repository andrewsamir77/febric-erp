-- مقاس ملصق Zebra ZD220 اتأكد: 100×70 مم (كان 70×100 افتراضي).
UPDATE settings SET value = '10' WHERE key = 'label_width_cm' AND value = '7';
UPDATE settings SET value = '7' WHERE key = 'label_height_cm' AND value = '10';
INSERT INTO settings(key, value) VALUES ('label_width_cm', '10') ON CONFLICT (key) DO NOTHING;
INSERT INTO settings(key, value) VALUES ('label_height_cm', '7') ON CONFLICT (key) DO NOTHING;
