-- بيانات تجريبية للتجربة فقط — ما تشغّلها على بيانات حقيقية.
INSERT INTO products(name) VALUES ('قطن سادة'),('كتان'),('شيفون'),('ساتان'),('كريب'),('بوبلين')
  ON CONFLICT DO NOTHING;
INSERT INTO colors(name) VALUES ('أبيض'),('أسود'),('بيج'),('كحلي'),('عنابي'),('زيتي'),('رمادي')
  ON CONFLICT DO NOTHING;
INSERT INTO suppliers(name, phone) VALUES ('مصنع النيل للأقمشة','01001234567'),
  ('شركة الدلتا للغزل والنسيج','01112223344'),('توكيل الشرق للأقمشة','01223334455')
  ON CONFLICT DO NOTHING;
INSERT INTO customers(name, phone) VALUES ('محل الأناقة','01099887766'),
  ('توكيل الحرير','01155667788'),('بيت الأزياء','01233445566'),('محل النخبة','01066778899')
  ON CONFLICT DO NOTHING;
INSERT INTO warehouses(name, address) VALUES ('المخزن الرئيسي','سموحة - الإسكندرية'),
  ('مخزن الفرع','سيدي جابر'),('مخزن الخام','المنطقة الصناعية')
  ON CONFLICT DO NOTHING;
INSERT INTO dyehouses(name, address) VALUES ('مصبغة النور','المحلة الكبرى'),
  ('مصبغة الأمل','شبرا الخيمة')
  ON CONFLICT DO NOTHING;
INSERT INTO branches(name) VALUES ('الفرع الرئيسي'),('فرع سيدي جابر') ON CONFLICT DO NOTHING;
INSERT INTO sales_reps(name, phone) VALUES ('محمد عبد الله','01011122233'),
  ('أحمد سمير','01099988877'),('كريم فتحي','01144455566')
  ON CONFLICT DO NOTHING;
