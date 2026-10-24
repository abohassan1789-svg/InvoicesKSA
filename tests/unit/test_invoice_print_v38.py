"""«تموينات» (v38) — the replica of the user's «تموينات مناير المهد للتجارة»
invoice: live data binding, the source's captions and number format, the
unit / description columns, the ruled empty rows, the QR size, the stamp and
pagination."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v38 import QR_PX, build_invoice_html_v38


def _line(code: str, name: str, qty: int, price: str, **over) -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    line = {"code": code, "name": name, "unit": "كرتون", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15.00"), "vat_amount": vat, "total": before + vat}
    line.update(over)
    return line


def _data(n: int = 1, **over) -> dict:
    lines = [_line("2400", "مسحوق غسيل ملابس", 163, "130.43") for _ in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "7610", "issue_datetime": datetime.datetime(2026, 7, 8, 9, 30),
        "payment_label": "آجل",
        "seller": {"name": "تموينات مناير المهد للتجارة", "name_en": "Manayer Al Mahd Trading Supplies",
                   "address": "جدة - حي النزهة", "address_en": "Jeddah, Al Nuzhah",
                   "vat": "311435985100003", "cr": "4025466421",
                   "logo": b"\x89PNG-logo", "logo_mime": "image/png",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"code": "7", "name": "أسواق عبدالله بن مسحل بن محمد العصيمي للتجارة",
                     "address": "مكة المكرمة-4361-حي الخضراء", "vat": "310891176200003",
                     "cr": "4030000000", "phone": "0500000000"},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": True, "show_description": False, "show_stamp": False, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


def _sheets(html: str) -> list[str]:
    return html.split("data-sheet")[1:]


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v38(_data())
    for needle in (
        "تموينات مناير المهد للتجارة", "Manayer Al Mahd Trading Supplies", "TAX NO :", "311435985100003",
        "الرقم الضريبي : ", "CR NO : 4025466421", "السجل التجاري:", "4025466421", "Jeddah, Al Nuzhah",
        "العنوان :", "جدة - حي النزهة", "فاتورة ضريبية", "التاريخ : ", "2026/07/08", "فاتورة مبيعات آجل",
        "رقم الفاتورة: ", ">7610<", "اســــم العميل : ", "أسواق عبدالله بن مسحل بن محمد العصيمي للتجارة",
        "عنوان العميل : ", "مكة المكرمة-4361-حي الخضراء", "الرقم الضريبي للعميل : ", "310891176200003",
        "الإجمالي", "قيمة", "الضريبة", "السعر بعد", "الكمية", "السعر", "الوحدة", "اســـــم الصنف",
        "رمز الصنف", ">م<", ">2400<", "مسحوق غسيل ملابس", ">كرتون<", ">163<", ">130.43<", ">149.99<",
        ">3189.01<", ">21260.09<", "المجموع", "الإجمالي غير شامل ضريبة القيمة المضافة :",
        "إجمالي الضريبة : ", "المجموع شامل ضريبة القيمة المضافة : ", "الإجمالي : ", "لا غير",
        'alt="QR"', "Lalezar38",
    ):
        assert needle in html, needle
    assert html.count("data-sheet") == 1
    # The source has no logo, and prints neither the buyer's CR nor phone.
    assert 'alt="logo"' not in html
    assert "4030000000" not in html and "0500000000" not in html
    assert "صفحة" not in html                              # one page → no page strip


def test_numbers_use_the_sources_general_format():
    lines = [_line("1", "صنف", 110, "95.65"), _line("2", "صنف", 301, "43")]
    html = build_invoice_html_v38(_data(lines=lines))
    # 110 × 95.65 = 10521.5 (no trailing zero), 301 × 43 = 12943 (no decimals),
    # no thousands separator; 95.65 × 1.15 = 110 after VAT.
    for figure in (">10521.5<", ">12943<", ">110<", ">43<", ">49.45<"):
        assert figure in html, figure
    assert ">10,521.5<" not in html and ">12,943<" not in html


def test_sum_row_totals_the_columns():
    lines = [_line("1", "صنف", 10, "5"), _line("2", "صنف", 20, "2.5")]
    html = build_invoice_html_v38(_data(lines=lines))
    row = re.search(r'<tr class="sum".*?</tr>', html).group(0)
    for figure in (">المجموع<", ">0<", ">30<", ">15<", ">100<"):     # qty · VAT · pre-VAT
        assert figure in row, figure


def test_totals_and_words_come_from_the_data():
    data = _data(2)
    data["totals"] = {"subtotal": Decimal("4212.00"), "discount": Decimal("12.00"), "taxable": Decimal("4200.00"),
                      "vat": Decimal("630.00"), "total": Decimal("4830.13")}
    html = build_invoice_html_v38(data)
    for figure in (">4212<", "الخصم : ", ">12<", ">630<", ">4830.13<"):
        assert figure in html, figure
    assert "فقط أربعة آلاف و ثمانمائة و ثلاثون ريال سعودي و ثلاثة عشر هللة لا غير" in html
    assert "الخصم" not in build_invoice_html_v38(_data())


def test_title_follows_the_payment_type():
    assert "فاتورة مبيعات نقدي" in build_invoice_html_v38(_data(payment_label="نقدي"))


def test_unit_column_follows_the_toggle():
    assert "الوحدة" in build_invoice_html_v38(_data())
    off = build_invoice_html_v38(_data(show_unit=False))
    assert "الوحدة" not in off and ">كرتون<" not in off


def test_description_column_only_when_ticked():
    lines = [_line("A", "صنف", 1, "10.00", description="وصف <خاص>")]
    on = build_invoice_html_v38(_data(lines=lines, show_description=True))
    off = build_invoice_html_v38(_data(lines=lines))
    assert "وصف الصنف" in on and "وصف &lt;خاص&gt;" in on
    assert "وصف الصنف" not in off and "خاص" not in off
    assert off == build_invoice_html_v38(_data(lines=[_line("A", "صنف", 1, "10.00")]))


def test_short_invoice_keeps_the_sources_fifteen_ruled_rows():
    html = build_invoice_html_v38(_data(3))
    assert html.count('<tr class="blank"') == 12
    assert html.count('<tr class="sum"') == 1


def test_qr_is_the_sources_own_size_and_place():
    html = build_invoice_html_v38(_data())
    assert QR_PX == round(90.23 * 1056 / 841.92, 2)
    assert f"width:{QR_PX}px; height:{QR_PX}px" in html


def test_stamp_only_when_ticked_and_stored():
    assert 'data-company-stamp="1"' not in build_invoice_html_v38(_data())
    assert build_invoice_html_v38(_data(show_stamp=True)).count('data-company-stamp="1"') == 1
    seller = {**_data()["seller"], "stamp": None}
    assert 'data-company-stamp="1"' not in build_invoice_html_v38(_data(show_stamp=True, seller=seller))


def test_fifteen_rows_fit_one_page_like_the_source():
    assert build_invoice_html_v38(_data(15)).count("data-sheet") == 1
    assert build_invoice_html_v38(_data(16)).count("data-sheet") == 2


def test_long_invoice_paginates_with_the_header_on_every_page():
    html = build_invoice_html_v38(_data(50))
    sheets = _sheets(html)
    assert len(sheets) >= 2
    for i, sheet in enumerate(sheets, start=1):
        assert "تموينات مناير المهد للتجارة" in sheet and "اســـــم الصنف" in sheet and "اســــم العميل" in sheet
        assert f"صفحة {i} من {len(sheets)}" in sheet
        assert re.search(r'<tr style="height:', sheet)          # never a page without rows
        assert ('alt="QR"' in sheet) == (i == len(sheets))      # the band on the last page only
        assert ('class="sum"' in sheet) == (i == len(sheets))
    assert html.count(">2400<") == 50                           # every row printed once
    assert ">50<" in html                                        # numbered across the pages
    assert html.count("break-after:page") == len(sheets) - 1


def test_long_names_grow_their_rows():
    long_name = "مسحوق غسيل ملابس عبوة عائلية كبيرة الحجم مع غطاء محكم الإغلاق ومقبض " * 3
    html = build_invoice_html_v38(_data(lines=[_line("A", long_name, 1, "10.00")]))
    heights = [float(h) for h in re.findall(r'<tr style="height:([\d.]+)px;"><td class="c-no">', html)]
    assert heights and heights[0] > 16.56 * 1056 / 841.92 + 1
