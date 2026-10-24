"""«جود اكسسوار» (v35) — the replica of the user's «مؤسسة جود محمد صالح للتجارة»
Access tax invoice: live data binding, the source's labels and number style, the
unit / description toggles, the QR size, the stamp and pagination."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v35 import amount_in_words_jood, build_invoice_html_v35


def _line(code: str, name: str, qty: int, price: str, **over) -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    line = {"code": code, "name": name, "unit": "حبة", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15"), "vat_amount": vat, "total": before + vat}
    line.update(over)
    return line


_ROWS = [("9200", "سلاسل ساده", 50, "14"), ("15443", "شنط نسائي", 37, "70"), ("13220", "شنط نسائي", 51, "65"),
         ("4329", "اساور", 20, "33"), ("10932", "حلق", 31, "25"), ("22332", "حلق", 40, "9")]


def _data(n: int = 6, **over) -> dict:
    lines = [_line(*_ROWS[i % len(_ROWS)]) for i in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "740", "issue_datetime": datetime.datetime(2026, 4, 23, 10, 0), "payment_label": "نقدي",
        "seller": {"name": "مؤسسة: جود محمد صالح للتجارة", "name_en": "EST: Joud Mohammed Saleh Trading",
                   "address": "جدة: طريق الملك عبدالله", "address_en": "Jeddah: King Abdullah Road",
                   "vat": "311932655600003", "cr": "4030000000",
                   "logo": b"\x89PNG-logo", "logo_mime": "image/png",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"name": "شركة قمة حركات التجارية", "address": "جدة حي النعيم 2607",
                     "vat": "311381489700003", "cr": ""},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": True, "show_description": False, "show_stamp": True, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v35(_data())
    for needle in (
        "EST: Joud Mohammed Saleh Trading", "Selling Wholesale accessories and handbags",
        "Jeddah: King Abdullah Road", "Vat No.: 311932655600003", "مؤسسة: جود محمد صالح للتجارة",
        "لبيع الاكسسوارات والحقائب بالجملة", "جدة: طريق الملك عبدالله", "الرقم الضريبي:", 'alt="logo"',
        "Customer<br>Vat No:", "311381489700003", "الرقم<br>الضريبي للعميل", "فاتورة ضريبية",
        "VAT Reg<br>Cert.:", "الرقم<br>الضريبي", "Inv :", ">740<", "رقم الفاتورة", "Date:.", "23-04-2026",
        "التاريخ", "Customer Name:.", "شركة قمة حركات التجارية", "اسم العميل", "Salles Type", "نقدا",
        "نوع البيع", "Adress:.", "جدة حي النعيم 2607", "العنوان",
        "رقم الصنف", "Item No", "Description", "البيان", "الكميه", "Quantity", "الوحدة", "Unit",
        "السعر", "Price", "المبلغ الاجمالي", "Total Amount",
        ">14<", ">700<", ">2590<", ">3315<", "Total", "الإجمالى", "8,400.00", "Discount", "الخصم", "0.00",
        "Vat", 'ضريبة القيمة المضافة <bdi dir="ltr">%15</bdi>', "1,260.00", "Net Total", "الصافى", "9,660.00",
        "فقط تسعة الاف وستمائة وستون ريال", 'alt="QR"', 'data-company-stamp="1"',
    ):
        assert needle in html, needle
    assert html.count("data-sheet") == 1
    assert "4030000000" not in html               # the source prints no seller CR
    assert "Calibri" in html and "Arial" in html


def test_name_prefixes_are_not_doubled():
    html = build_invoice_html_v35(_data(seller={**_data()["seller"], "name": "جود محمد صالح للتجارة",
                                                  "name_en": "Joud Mohammed Saleh Trading"}))
    assert "مؤسسة: جود محمد صالح للتجارة" in html
    assert "EST: Joud Mohammed Saleh Trading" in html
    assert "مؤسسة: مؤسسة" not in build_invoice_html_v35(_data())
    assert "EST: EST" not in build_invoice_html_v35(_data())


def test_credit_invoice_prints_its_payment_label():
    html = build_invoice_html_v35(_data(payment_label="آجل"))
    assert "آجل" in html and ">نقدا<" not in html


def test_amount_in_words_matches_the_source():
    assert amount_in_words_jood(Decimal("9660")) == "فقط تسعة الاف وستمائة وستون ريال"
    assert amount_in_words_jood(Decimal("15134")) == "فقط خمسة عشر ألف ومائة وأربعة وثلاثون ريال"
    assert amount_in_words_jood(Decimal("10.50")) == "فقط عشرة ريال وخمسون هللة"


def test_item_figures_keep_the_source_number_style():
    html = build_invoice_html_v35(_data(lines=[_line("1", "صنف", 3, "12.50")]))
    assert ">12.5<" in html and ">37.5<" in html and ">3<" in html


def test_unit_column_follows_the_toggle():
    on = build_invoice_html_v35(_data())
    off = build_invoice_html_v35(_data(show_unit=False))
    assert '<div class="en">Unit</div>' in on and '<div class="en">Unit</div>' not in off
    assert 'class="c-unit"' not in off


def test_description_column_follows_the_toggle():
    lines = [_line("1", "صنف", 2, "10", description="وصف <b>خاص</b>")]
    on = build_invoice_html_v35(_data(lines=lines, show_description=True))
    off = build_invoice_html_v35(_data(lines=lines, show_description=False))
    assert "وصف الصنف" in on and "وصف &lt;b&gt;خاص&lt;/b&gt;" in on
    assert "وصف الصنف" not in off and "خاص" not in off


def test_stamp_only_when_ticked():
    assert 'data-company-stamp="1"' not in build_invoice_html_v35(_data(show_stamp=False))
    seller = {**_data()["seller"], "stamp": None}
    assert 'data-company-stamp="1"' not in build_invoice_html_v35(_data(seller=seller))


def test_qr_is_the_source_size_and_place():
    html = build_invoice_html_v35(_data())
    assert "left:98.0px; top:265.6px; width:121.07px; height:121.07px" in html


def test_no_logo_prints_no_image():
    seller = {**_data()["seller"], "logo": None}
    assert 'alt="logo"' not in build_invoice_html_v35(_data(seller=seller))


def test_long_invoice_paginates_with_the_header_on_every_page():
    html = build_invoice_html_v35(_data(45))
    sheets = html.count("data-sheet")
    assert sheets >= 3
    assert html.count("فاتورة ضريبية") == sheets           # the frame repeats
    assert html.count("EST: Joud Mohammed Saleh Trading") == sheets
    assert html.count("Net Total") == 1                       # totals once, on the last page
    assert html.rfind("Net Total") > html.rfind("data-sheet")
    assert len(re.findall(r'<td class="c-code">', html)) == 45


def test_one_page_invoice_has_no_trailing_sheet():
    for n in (1, 6, 18):
        assert build_invoice_html_v35(_data(n, show_stamp=False)).count("data-sheet") == 1, n
    for n in (1, 6, 13):                                     # the stamp needs its own room
        assert build_invoice_html_v35(_data(n)).count("data-sheet") == 1, n
    two = build_invoice_html_v35(_data(19, show_stamp=False))
    assert two.count("data-sheet") == 2
    last = two[two.rfind("data-sheet"):]
    assert '<td class="c-code">' in last                     # the last page carries a row, never totals alone


def test_empty_invoice_still_prints_its_totals():
    html = build_invoice_html_v35(_data(0, lines=[]))
    assert html.count("data-sheet") == 1 and "Net Total" in html
