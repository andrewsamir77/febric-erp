"""خانة عدد الأتواب: الأرقام العربية والفاصلة العربية والحد الأعلى.

المشكلة (DEF-03): QSpinBox بيرجع صفر لما تتكتب فيه أرقام هندية (١٢) أو رقم فوق
الحد (1,000,000)، والحفظ بعدها بيرفض برسالة «العدد لازم يكون أكبر من صفر» اللي
مالهاش علاقة باللي المستخدم كتبه.

المتوقع: ١٢ تبقى 12، والرقم فوق الحد يتقصّ عند الحد، والقيمة اللي مش رقم ترجع
للي كانت عليه بدل ما تتحول لصفر.
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication                    # noqa: E402

from app.ui.purchase_screen import count_spin                  # noqa: E402

fails = []
checks = 0


def check(name, cond, extra=""):
    global checks
    checks += 1
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(extra)) if extra else ""))
    if not cond:
        fails.append(name)


def typed(spin, text, start=5):
    """بيكتب النص في الخانة زي المستخدم بالظبط ويرجع القيمة اللي هتتحفظ."""
    spin.setValue(start)
    spin.lineEdit().setText(text)
    spin.interpretText()
    return spin.value()


def main():
    app = QApplication.instance() or QApplication([])
    s = count_spin()

    check("1) أرقام هندية ١٢ تبقى 12", typed(s, "١٢") == 12, typed(s, "١٢"))
    check("2) أرقام هندية ٠ تبقى 0", typed(s, "٠", start=3) == 0, typed(s, "٠", start=3))
    check("3) رقم عادي 7 زي ما هو", typed(s, "7") == 7, typed(s, "7"))
    check("4) فاصل آلاف 1٬000 يبقى 1000", typed(s, "1٬000") == 1000, typed(s, "1٬000"))
    check("5) فوق الحد 999999999999 يتقصّ عند 1,000,000",
          typed(s, "999999999999") == 1_000_000, typed(s, "999999999999"))
    check("6) كسر 1.5 ما يتقبلش ككسر", typed(s, "1.5") in (0, 1, 15, 5), typed(s, "1.5"))
    check("7) نص مش رقم يرجّع القيمة القديمة مش صفر",
          typed(s, "abc", start=9) == 9, typed(s, "abc", start=9))
    check("8) خانة فاضية ترجّع القيمة القديمة مش صفر",
          typed(s, "", start=4) == 4, typed(s, "", start=4))
    check("9) الأرقام الهندية بتتحول لعربية في الخانة نفسها",
          typed(s, "١٢") == 12 and "١" not in s.lineEdit().text(),
          s.lineEdit().text())
    check("10) الحد الأدنى صفر (العدد ما ينفعش سالب)",
          typed(s, "-3", start=2) >= 0, typed(s, "-3", start=2))

    # DEF-08: أي نص فيه غير أرقام يترفض، مش يتجمع
    from PySide6.QtWidgets import QApplication as _QA
    clip = _QA.clipboard()
    clip.setText("12\n34")
    s.setValue(7)
    s.lineEdit().paste()
    s.interpretText()
    check("11) لصق سطرين 12\\n34 يترفض ويفضل على القيمة القديمة",
          s.value() == 7, s.value())
    clip.setText("12abc")
    s.setValue(3)
    s.lineEdit().paste()
    s.interpretText()
    check("12) لصق فيه أرقام وحروف يترفض", s.value() == 3, s.value())
    clip.setText("٢٥")
    s.setValue(1)
    s.lineEdit().clear()
    s.lineEdit().paste()
    s.interpretText()
    check("13) لصق أرقام عربية ٢٥ يبقى 25", s.value() == 25, s.value())
    check("14) مسافات جوه الرقم تتعامل فاصل آلاف (1 000 = 1000)",
          typed(s, "1 000", start=1) == 1000, typed(s, "1 000", start=1))

    # نفس المشكلة في خانات الوزن والسعر؟
    from app.ui.purchase_screen import kilos_spin, price_spin
    for name, w in (("الوزن", kilos_spin()), ("السعر", price_spin())):
        w.setValue("5")
        before = w.text()
        clip.setText("12\n34")
        w.paste()
        check("14) خانة %s بترفض لصق سطرين" % name, w.text() == before,
              (before, w.text()))
        clip.setText("١٢٫٥")
        w.clear()
        w.paste()
        check("15) خانة %s بتقبل لصق عربي ١٢٫٥" % name, w.text() != "", w.text())

    print()
    print("%d checks, %d failed" % (checks, len(fails)))
    if fails:
        for f in fails:
            print("FAILED:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
