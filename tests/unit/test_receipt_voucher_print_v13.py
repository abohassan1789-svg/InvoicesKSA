"""«سند النخبة» (``build_receipt_voucher_html_v13``) — the عبير النخبة PDF replica."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_receipt_voucher_print_v13 import (
    _FONT_FILE,
    _words,
    build_receipt_voucher_html_v13,
)

_DATA = {
    "number": "SP2026/0348",
    "issue_date": datetime.datetime(2026, 8, 18, 9, 55),
    "amount": Decimal("13110.00"),
    "received_from": "مؤسسة رواع الفرسان التجارية",
    "received_from_address": "المملكة العربية السعودية - جازان - حي الشامية",
    "received_from_vat": "310942886800003",
    "received_from_phone": "000000",
    "purpose": "مقابل سداد فاتورة رقم 0095",
    "payment_type": "نقدي",
    "seller": {
        "name": "شركة عبير النخبة",
        "name_en": "Abeer Al-Nokhba Company",
        "cr": "7054818195",
        "vat": "314909764300003",
        "address": "حي البغدادية الغربية - المدارس, جدة, المملكة العربية السعوديه",
    },
}


def test_bundled_font_is_embedded():
    assert _FONT_FILE.is_file()
    html = build_receipt_voucher_html_v13(_DATA)
    assert "data:font/woff;base64," in html
    assert "size-adjust:91%" in html  # the source's smaller Latin / digits


def test_live_fields_are_printed():
    html = build_receipt_voucher_html_v13(_DATA)
    for text in (
        "شركة عبير النخبة", "Abeer Al-Nokhba Company", "7054818195", "314909764300003",
        "حي البغدادية الغربية - المدارس, جدة, المملكة العربية السعوديه",
        "مؤسسة رواع الفرسان التجارية,", "الرقم الضريبي: 310942886800003", "رقم الجوال: 000000",
        "رقم الضريبي: 314909764300003", "13,110.00", "ثلاثة عشر ألف ومئة وعشرة ريالات",
        "حرر في: 18/08/2026 09:55 AM", "الرقم المرجعي: SP2026/0348", "مقابل سداد فاتورة رقم 0095",
    ):
        assert text in html, text
    assert "<b>طريقة الدفع :</b> نقدا" in html


def test_qr_cell_is_left_empty():
    """No QR code and, at the user's request, no frame for it either."""
    html = build_receipt_voucher_html_v13(_DATA)
    assert '<td class="qr" rowspan="2"></td>' in html
    assert "qrbox" not in html
    assert "<img" not in html  # no QR, no logo, and no stamp stored here


def test_stamp_is_printed_when_stored():
    seller = {**_DATA["seller"], "stamp": b"\x89PNG-test", "stamp_mime": "image/png"}
    html = build_receipt_voucher_html_v13({**_DATA, "seller": seller})
    assert len(re.findall(r'<img class="stamp"', html)) == 1


def test_missing_payer_details_leave_no_empty_lines():
    data = {k: v for k, v in _DATA.items() if not k.startswith("received_from_")}
    html = build_receipt_voucher_html_v13(data)
    assert "310942886800003" not in html
    assert "رقم الجوال: " not in html
    assert '<td class="blk">مؤسسة رواع الفرسان التجارية,</td>' in html


def test_seller_without_phone_keeps_the_source_mobile_row():
    html = build_receipt_voucher_html_v13(_DATA)
    assert '<span dir="rtl">Mobile :</span>' in html
    assert "رقم الجوال :<" in html or "رقم الجوال :</div>" in html


def test_plain_date_and_other_payment_types():
    html = build_receipt_voucher_html_v13(
        {**_DATA, "issue_date": datetime.date(2026, 10, 26), "payment_type": "تحويل"}
    )
    assert "حرر في: 26/10/2026</td>" in html
    assert "<b>طريقة الدفع :</b> تحويل" in html


def test_words_follow_the_source_wording():
    assert _words(Decimal("13110")) == "ثلاثة عشر ألف ومئة وعشرة ريالات"
    assert "هللة" in _words(Decimal("13110.50"))
    assert not _words(Decimal("250")).startswith("فقط")


def test_text_is_escaped():
    html = build_receipt_voucher_html_v13({**_DATA, "purpose": "<script>x</script>"})
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;" in html
