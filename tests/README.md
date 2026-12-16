# الاختبارات

التلاتة محتاجين PostgreSQL 16 فيه قاعدة فاضية، وملف `config.ini` في جذر المشروع
بيوصل عليها (أو `config.local.ini` لو بتستخدم سيرفر تاني).

```bash
createdb fabric_test          # قاعدة فاضية — الاختبارات بتبني الشيمة بنفسها
python3 tests/test_arch.py    # الأساس المعماري: Decimal، الطبقات، دفتر المخزون، الإلغاء والتعديل
python3 tests/test_biz.py     # الشغل: المرتجعات والتحويلات والأرصدة لكل مخزن
QT_QPA_PLATFORM=offscreen python3 tests/ui_smoke.py   # الشاشات (محتاج PySide6)
```

كل واحد فيهم بيطبع PASS/FAIL لكل تأكيد و`ALL PASSED` في الآخر.
`test_arch.py` و`test_biz.py` بيمسحوا الشيمة ويعملوها من الأول، فمتشغلهمش على قاعدة
فيها شغل حقيقي.
