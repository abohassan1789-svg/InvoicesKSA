"""«الجهني» (v42) — the replica of the ActiveReports invoice of «شركة المحرك المتميز»."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.ui.screens import saudi_invoice_print_v42 as v42
from app.ui.screens.saudi_invoice_print_v42 import _kashida_word, build_invoice_html_v42

T = "ـ"


@pytest.mark.parametrize(
    "word, expected",
    [
        # Seen first (the last one in the word), then final Ha, Alef, Ba+Ra, Ra, Ba+Ya, last joint —
        # every case read off the source PDF.
        ("شركة", f"ش{T}ركة"),
        ("شماسية", f"شماس{T}ية"),
        ("استشوار", f"استش{T}وار"),
        ("الجملة", f"الجمل{T}ة"),
        ("حماية", f"حماي{T}ة"),
        ("لتجارة", f"لتج{T}ارة"),
        ("جلاد", f"ج{T}لاد"),
        ("ماليزي", f"م{T}اليزي"),
        ("المتميز", f"المتم{T}يز"),
        ("الخبير", f"الخب{T}ير"),
        ("المحرك", f"المح{T}رك"),
        ("المركز", f"الم{T}ركز"),
        ("الجهني", f"الجه{T}ني"),
        ("المبدع", f"المب{T}دع"),
        ("نقد", f"نق{T}د"),
        ("هواء", f"ه{T}واء"),
    ],
)
def test_kashida_goes_where_the_source_puts_it(word, expected):
    assert _kashida_word(word, 1) == expected


@pytest.mark.parametrize("word", ["ريال", "رل", "KBR-773", "1867", "لا", "و"])
def test_words_the_source_never_stretches(word):
    assert _kashida_word(word, 3) == word


def test_lam_alef_is_never_split():
    assert f"ل{T}ا" not in _kashida_word("الاصناف", 3)


def _data(n: int = 2, **over):
    lines = []
    for i in range(n):
        lines.append({"code": str(1867 + i), "name": "جلاد حماية انوار 3 سم شفاف", "unit": "حبة",
                      "qty": Decimal("40"), "price": Decimal("20"), "before": Decimal("800"),
                      "vat_rate": Decimal("15"), "vat_amount": Decimal("120"), "total": Decimal("920")})
    data = {
        "invoice_number": "1001", "issue_datetime": "2024-10-23", "payment_label": "نقدي",
        "seller": {"name": "شركة المحرك المتميز لتجارة الجملة والتجزئة", "address": "الرياض - ظلم 14263",
                   "vat": "311565091800003", "cr": "1010862411"},
        "customer": {"name": "محل عيد سعيد سعد الجهني للتجارة", "address": "", "vat": "301045173800003"},
        "lines": lines,
        "totals": {"subtotal": Decimal("13643.50"), "discount": Decimal(0), "taxable": Decimal("13643.50"),
                   "vat": Decimal("2046.52"), "total": Decimal("15690.02")},
        "qr_payload": "QR",
    }
    data.update(over)
    return data


def test_the_source_number_formats_and_fields():
    html = build_invoice_html_v42(_data())
    for text in ("13,643.50", ">2046.52<", ">15690.02<", "40.000", "20.00", "120.00", "920.00", "15%",
                 "311565091800003", "301045173800003", "1010862411", "2024/10/23", ", ,",
                 'data-hijri="2024-10-23"', "عدد الاصناف", "المبلغ كتابة", "ملاحظات"):
        assert text in html, text
    assert f"نق{'ـ' * 3}د" in html             # «نقد» stretched like the source
    assert ">80<" in html                      # عدد الاصناف = the quantities' sum (2 × 40)


def test_paid_is_the_total_for_cash_only():
    cash = build_invoice_html_v42(_data())
    credit = build_invoice_html_v42(_data(payment_label="آجل"))
    assert cash.count(">15690.02<") == 2       # صافي الفاتورة + المبلغ المدفوع
    assert credit.count(">15690.02<") == 1
    assert "آج" in credit


def test_amount_in_words_reads_like_the_source():
    assert v42._words(Decimal("15690.02")) == "فقط خمسة عشر ألف و ستمائة و تسعون ريال واثنان هلله لا غير"
    assert v42._words(Decimal("300")) == "فقط ثلاثمائة ريال لا غير"


def test_a_long_invoice_paginates_with_the_totals_on_the_last_page():
    html = build_invoice_html_v42(_data(40))
    assert html.count("data-sheet") == 2
    assert html.count("المبلغ كتابة") == 1
    assert "1 من 2" in html and "2 من 2" in html


def test_a_short_invoice_is_one_page_and_numbered():
    html = build_invoice_html_v42(_data(9, show_stamp=True))
    assert html.count("data-sheet") == 1
    assert "1 من 1" in html


def test_seller_logo_and_stamp_are_live():
    png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f"
           b"\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND"
           b"\xaeB`\x82")
    with_logo = _data(show_stamp=True)
    with_logo["seller"] = {**with_logo["seller"], "logo": png, "logo_mime": "image/png",
                           "stamp": png, "stamp_mime": "image/png"}
    html = build_invoice_html_v42(with_logo)
    assert html.count("data:image/png;base64") >= 2
    assert "data-company-stamp" in html
    assert "data-company-stamp" not in build_invoice_html_v42(_data())


def test_description_prints_under_the_name():
    data = _data(1, show_description=True)
    data["lines"][0]["description"] = "لون اسود"
    html = build_invoice_html_v42(data)
    assert "<br><bdi>" in html
