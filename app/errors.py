"""أخطاء الأعمال: استثناءات مخصصة برسائل عربية مفهومة للمستخدم.

كل رسالة بتطلع للمستخدم زي ما هي، فمفيش رسائل إنجليزي ولا أسماء جداول.
"""


class BusinessError(Exception):
    """خطأ في بيانات المستخدم، بيتعرض له في رسالة عربية زي ما هو."""

    default = "فيه مشكلة في البيانات المدخلة، راجع البيانات وحاول تاني."

    def __init__(self, message=None):
        self.message = message or self.default
        super().__init__(self.message)


class ValidationError(BusinessError):
    """بيانات ناقصة أو بصيغة غلط."""

    default = "البيانات المدخلة مش مظبوطة."


class NotAllowed(BusinessError):
    """المستخدم مش من حقه يعمل الإجراء ده."""

    default = "الإجراء ده مش مسموح ليك."


class StockError(BusinessError):
    """كمية مش موجودة أو مش متاحة في المكان المطلوب."""

    default = "الكمية المطلوبة أكبر من المتاح."


class DocumentLocked(BusinessError):
    """التعديل أو الإلغاء هيكسر مستندات لاحقة."""

    default = "مينفعش نعمل الحركة دي لأنها هتكسر مستندات لاحقة."


class NotFound(BusinessError):
    """المستند أو السجل مش موجود."""

    default = "السجل المطلوب مش موجود."
