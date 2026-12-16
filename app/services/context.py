"""المستخدم الحالي: الواجهة بتحدده بعد الدخول، والاختبارات بتحدده بنفسها."""

import contextvars

_current = contextvars.ContextVar("instinct_current_user", default=None)


def set_user(user):
    _current.set(user)


def current_user():
    return _current.get()


def user_id():
    user = current_user()
    return getattr(user, "user_id", None) if user else None


def username():
    user = current_user()
    return (getattr(user, "username", "") or "") if user else ""
