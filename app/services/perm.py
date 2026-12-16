"""التحقق من الصلاحيات جوه الخدمات (مش في الواجهة بس).

الواجهة بتخفي الأزرار، لكن القرار الحقيقي هنا: أي خدمة بتحفظ أو بتلغي
بتنادي require() الأول، فمفيش طريق يتحفظ بيه مستند من غير صلاحية.
"""

from app.errors import NotAllowed
from app.services import context

ACTION_LABEL = {
    "inquire": "الاستفسار",
    "add": "الإضافة",
    "edit": "التعديل",
    "cancel": "الإلغاء",
}

SCREEN_LABEL = {}   # بيتملي من app.screens عند الحاجة


def _label(screen):
    if not SCREEN_LABEL:
        try:
            from app.screens import SCREENS
            for s in SCREENS:
                SCREEN_LABEL[s.key] = s.title
        except Exception:
            pass
    return SCREEN_LABEL.get(screen, screen)


def require(screen, action="add"):
    """بيرمي NotAllowed لو المستخدم الحالي مش مسموح له.

    لو مفيش مستخدم محدد (اختبارات أو سكربت صيانة) بنعديه — الشاشة دايماً
    بتحدد المستخدم بعد الدخول.
    """
    user = context.current_user()
    if user is None:
        return
    if user.can(screen, action):
        return
    raise NotAllowed(
        f"مش مسموح لك بـ{ACTION_LABEL.get(action, action)} في شاشة «{_label(screen)}». "
        "راجع صلاحياتك مع المدير.")


def can_see_prices():
    """يشوف الأسعار والتكاليف؟ (بيتطبق في الخدمات، مش بإخفاء عمود بس)"""
    user = context.current_user()
    if user is None:
        return True
    return bool(getattr(user, "see_prices", False))


# أي عمود فيه واحدة من دي بيتشال من النتيجة لو المستخدم ما يشوفش الأسعار
MONEY_HINTS = ("price", "cost", "amount", "total", "balance", "paid", "due",
               "discount", "debit", "credit", "value")


def hide_money(rows):
    """بيشيل أي حقل فلوس من صفوف النتيجة لو المستخدم ما لوش صلاحية الأسعار.

    بيشتغل على اسم العمود (سعر/تكلفة/إجمالي/رصيد/مدفوع...) علشان ما نضطرش
    نعدّد الأعمدة في كل كشف، وأي عمود جديد بيتغطى تلقائي.
    """
    if can_see_prices():
        return rows
    out = []
    for r in rows:
        d = dict(r)
        for k in list(d):
            lk = k.lower()
            if any(h in lk for h in MONEY_HINTS):
                d[k] = None
        out.append(d)
    return out


def hide_prices(rows, fields=("price", "cost", "cost_per_kg", "price_per_kg",
                             "amount", "total", "total_amount", "value")):
    """بيشيل حقول الفلوس من النتايج لو المستخدم ما لوش صلاحية يشوف الأسعار."""
    if can_see_prices():
        return rows
    out = []
    for r in rows:
        d = dict(r)
        for f in fields:
            if f in d:
                d[f] = None
        out.append(d)
    return out
