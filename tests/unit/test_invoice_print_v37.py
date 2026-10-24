"""«ركن نصر» (v37) — the replica of the user's «مؤسسة الركن الذهبي النادر» Access
invoice: live data binding, the source's captions, the unit / description
columns, the QR size, the stamp and pagination."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v37 import QR_PX, build_invoice_html_v37


def _line(code: str, name: str, qty: int, price: str, **over) -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    line = {"code": code, "name": name, "unit": "حبة", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15.00"), "vat_amount": vat, "total": before + vat}
    line.update(over)
    return line


def _data(n: int = 1, **over) -> dict:
    lines = [_line("475813-8", "قميص رجالي كم", 117, "18.00") for _ in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "543", "issue_datetime": datetime.datetime(2026, 8, 26, 9, 30),
        "payment_label": "نقدي",
        "seller": {"name": "مؤسسة الركن الذهبي النادر", "address": "الرياض - هارون الرشيد - حى السلى",
                   "vat": "314144931400003", "cr": "7003247637",
                   "logo": b"\x89PNG-logo", "logo_mime": "image/png",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"code": "10004", "name": "مؤسسة بيليون اكس", "address": "جدة,جدة,3446-حي ابرق الرغامة,22371",
                     "vat": "311362950900003", "cr": "4030000000", "phone": "0500000000"},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": True, "show_description": False, "show_stamp": False, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


def _sheets(html: str) -> list[str]:
    return html.split("data-sheet")[1:]


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v37(_data())
    for needle in (
        "مؤسسة الركن الذهبي النادر", "الرياض - هارون الرشيد - حى السلى", "الرقم الضريبى : ",
        "314144931400003", "س ت ", "7003247637", 'alt="logo"', "Tax Invoice / فاتورة ضريبية",
        "رقم الفاتورة", ">543<", "تاريخ الفاتورة", "26-08-2026", "نوع الدفع", "نقدي", "Comments", "ملاحظات",
        "Customer No.", "رقم العميل", "10004", "Customer Name", "اسم العميل", "مؤسسة بيليون اكس",
        "Customer VAT No.", "الرقم الضريبى للعميل", "311362950900003", "City", "المدينة", "Adress", "العنوان",
        "جدة,جدة,3446-حي ابرق الرغامة,22371", "LINE ITEMS", "توصيف السلعة او الخدمة",
        "Item Code", "رقم الصنف", "Item Description", "اسم الصنف", "unit", "الوحدة", "Qty", "العدد",
        "Amount", "قيمة الحبة", "Total Before VAT", "الإجمالى قبل الضريبة", ">Vat<", "الضريبة",
        "Total With VAT", "الإجمالى شامل الضريبة", "475813-8", "قميص رجالي كم", ">117<", ">18.00<",
        ">2,106.00<", ">315.90<", ">2,421.90<", "Total Before Vat", "الإجمالى غير شامل ضريبة القيمة المضافة",
        "Discounts", "الخصم", "NET Before Vat", "الصافى قبل ضريبة القيمة المضافة", "VAT 15%",
        "ضريبة القيمة المضافة 15 %", "NET With Vat", "شامل ضريبة القيمة المضافة", 'alt="QR"',
    ):
        assert needle in html, needle
    assert html.count("data-sheet") == 1
    # The source prints neither the buyer's CR nor phone.
    assert "4030000000" not in html and "0500000000" not in html
    assert "صفحة" not in html                              # one page → no page strip


def test_totals_come_from_the_data():
    data = _data(2)
    data["totals"] = {"subtotal": Decimal("4212.00"), "discount": Decimal("12.00"), "taxable": Decimal("4200.00"),
                      "vat": Decimal("630.00"), "total": Decimal("4830.00")}
    html = build_invoice_html_v37(data)
    for figure in (">4,212.00<", ">12.00<", ">4,200.00<", ">630.00<", ">4,830.00<"):
        assert figure in html, figure


def test_quantity_prints_whole_or_its_own_decimals():
    line = {**_line("A", "صنف", 1, "10.00"), "qty": Decimal("2.50")}
    html = build_invoice_html_v37(_data(lines=[line]))
    assert ">2.5<" in html


def test_unit_column_follows_the_toggle():
    assert "الوحدة" in build_invoice_html_v37(_data())
    off = build_invoice_html_v37(_data(show_unit=False))
    assert "الوحدة" not in off and ">unit<" not in off and ">حبة<" not in off


def test_description_column_only_when_ticked():
    lines = [_line("A", "صنف", 1, "10.00", description="وصف <خاص>")]
    on = build_invoice_html_v37(_data(lines=lines, show_description=True))
    off = build_invoice_html_v37(_data(lines=lines))
    assert "وصف الصنف" in on and "وصف &lt;خاص&gt;" in on
    assert "وصف الصنف" not in off and "خاص" not in off
    assert off == build_invoice_html_v37(_data(lines=[_line("A", "صنف", 1, "10.00")]))


def test_qr_is_the_sources_own_size_and_place():
    html = build_invoice_html_v37(_data())
    assert QR_PX == round(90.8 * 4 / 3, 2)
    assert f"width:{QR_PX}px; height:{QR_PX}px" in html
    # QR at (42.8, 654.0) pt inside the source's 137.9 × 123.1 pt frame at (26.5, 639.1).
    assert "left:57.07px; top:872.0px; width:121.07px; height:121.07px;" in html
    assert "left:35.33px; top:852.13px; width:183.87px; height:164.13px;" in html


def test_stamp_only_when_ticked_and_stored():
    assert 'data-company-stamp="1"' not in build_invoice_html_v37(_data())
    assert build_invoice_html_v37(_data(show_stamp=True)).count('data-company-stamp="1"') == 1
    seller = {**_data()["seller"], "stamp": None}
    assert 'data-company-stamp="1"' not in build_invoice_html_v37(_data(show_stamp=True, seller=seller))


def test_ten_rows_fit_one_page_like_the_source():
    assert build_invoice_html_v37(_data(10)).count("data-sheet") == 1
    assert build_invoice_html_v37(_data(14)).count("data-sheet") == 1
    assert build_invoice_html_v37(_data(15)).count("data-sheet") == 2


def test_long_invoice_paginates_with_the_header_on_every_page():
    html = build_invoice_html_v37(_data(35))
    sheets = _sheets(html)
    assert len(sheets) >= 2
    for i, sheet in enumerate(sheets, start=1):
        assert "مؤسسة الركن الذهبي النادر" in sheet and "Customer No." in sheet and "Item Code" in sheet
        assert f"صفحة {i} من {len(sheets)}" in sheet
        assert sheet.count("<tr style=\"height:") >= 1      # never a page without rows
        assert ('alt="QR"' in sheet) == (i == len(sheets))  # the band on the last page only
    assert html.count(">475813-8<") == 35                   # every row printed once
    assert html.count("break-after:page") == len(sheets) - 1


def test_stamp_takes_room_from_the_last_page():
    assert build_invoice_html_v37(_data(10, show_stamp=True)).count("data-sheet") == 1
    assert build_invoice_html_v37(_data(13, show_stamp=True)).count("data-sheet") == 2


def test_long_names_grow_their_rows():
    long_name = "قميص رجالي كم قطن مصري فاخر مقاس كبير لون ازرق سماوي " * 2
    html = build_invoice_html_v37(_data(lines=[_line("A", long_name, 1, "10.00")]))
    heights = [float(h) for h in re.findall(r'<tr style="height:([\d.]+)px;"><td class="c-code">', html)]
    assert heights and heights[0] > 18.7 * 4 / 3 + 1
