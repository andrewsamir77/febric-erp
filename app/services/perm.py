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
