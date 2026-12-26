-- إعادة إدخال الرصيد الافتتاحي بعد الإلغاء + إضافة لوط منسي (مراجعة 26 ديسمبر).
-- قبل كده كان فيه رصيد واحد لكل نوع للأبد؛ دلوقتي مسموح بأكتر من مستند لنفس
-- النوع بشرط إن واحد بس ساري (الملغي ما بيتحسبش)، والإضافات (لوط منسي)
-- بتتسجل كمستند مستقل بعلم is_addition.
DROP INDEX IF EXISTS opening_docs_kind_idx;
ALTER TABLE opening_docs ADD COLUMN IF NOT EXISTS is_addition boolean
    NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS opening_docs_kind_live_idx
    ON opening_docs(kind, is_addition, status);
