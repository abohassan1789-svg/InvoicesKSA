"""«الفتج2» (v39) — the replica of the user's «مؤسسة فؤاد صالح بن يحيى مهدي التجارية»
Access invoice: live data binding, the source's captions, the tight letterhead frame,
the unit / description columns, the QR size and place, the footer, the stamp and
pagination."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v39 import QR_PX, build_invoice_html_v39


def _line(code: str, name: str, qty: int, price: str, **over) -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    line = {"code": code, "name": name, "unit": "حبة", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15.00"), "vat_amount": vat, "total": before + vat}
    line.update(over)
    return line


def _data(n: int = 1, **over) -> dict:
    lines = [_line("1014", "شراع سنتافي", 15, "115.00") for _ in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "1187", "issue_datetime": datetime.datetime(2026, 9, 30, 19, 26),
        "payment_label": "نقدي",
        "seller": {"name": "مؤسسة فؤاد صالح بن يحيى مهدي التجارية", "name_en": "Fouad Saleh Bin Yahya Mahdi",
                   "address": "جدة", "address_en": "Jeddah", "vat": "310354671800003", "cr": "7025973780",
                   "logo": b"\x89PNG-logo", "logo_mime": "image/png",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"name": "مؤسسة الفتح داش لزينة السيارات", "address": "مكة المكرمة - 4361 بطحا قريش",
                     "vat": "311927986500003", "cr": "4030000000", "phone": "0551234567"},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": False, "show_description": False, "show_stamp": False, "qr_payload": "AQZzZWxsZXI=",
        "printed_by": "مدير النظام", "printed_at": datetime.datetime(2026, 9, 30, 19, 26, 28),
    }
    data.update(over)
    return data


def _sheets(html: str) -> list[str]:
    return html.split("data-sheet")[1:]


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v39(_data())
    for needle in (
        "مؤسسة فؤاد صالح بن يحيى مهدي التجارية", "Fouad Saleh Bin Yahya Mahdi", ">CR :<", "سجل تجارى :",
        "7025973780", ">VAT NO :<", "الرقم الضريبى :", "310354671800003", ">Adress :<", ">Jeddah<", ">جدة<",
        'alt="logo"', ">فاتورة ضريبية<", ">Payment Method<", "طريقة الدفع :", ">نقدى<",
        ">Date :<", "التاريخ :", "30-09-2026", "Mobile :", "رقم الجوال :", "0551234567",
        "Client Vat", "رقم ضريبى للعميل :", "311927986500003", ">INvoice No :<", "رقم الفاتورة :", ">1187<",
        ">Client Name :<", "اسم العميل :", "مؤسسة الفتح داش لزينة السيارات", ">Client Address :<",
        "عنوان العميل :", "مكة المكرمة - 4361 بطحا قريش",
        "م.س", ">S.N<", "رقم الصنف", "Product<br>Code", "اسم الصنف", "Product Name", "الكميه", ">QTY<",
        "السعر", ">Price<", "المبلغ الخاضع<br>للضريبة", "Taxable<br>Amount", "نسبة<br>الضريبة", ">Tax Rate<",
        "مبلغ<br>الضريبة", "Tax<br>Amount", "إجمالى شامل الضريبة", "Total With Tax",
        ">1014<", "شراع سنتافي", ">15<", ">115.00<", ">1,725.00<", ">15.00%<", ">258.75<", ">1,983.75<",
        ">Total<", "الإجمالى", ">Total Discount<", "إجمالى الخصومات", ">Total Taxable Amount<",
        "الإجمالى الخاضع للضريبة", ">Total Tax<", "إجمالى الضريبة", "الإجمالى شامل الضريبة", 'alt="QR"',
        "30-09-2026 7:26:28 PM", "تاريخ الطباعة", "صفحة رقم ( <bdi>1</bdi> / <bdi>1</bdi> )", "مدير النظام",
        "طباعة بواسطة :", "العنوان :", "أرقام التواصل :",
    ):
        assert needle in html, needle
    assert html.count("data-sheet") == 1
    # The source prints neither the buyer's CR nor a unit column.
    assert "4030000000" not in html and "الوحدة" not in html and ">حبة<" not in html


def test_letterhead_frame_is_tight_on_the_seller_lines():
    """The dashed frame is the source's 26.5–582.6 × 28.9–135.1 pt — no extra room under the address."""
    html = build_invoice_html_v39(_data())
    assert "left:35.33px; top:38.53px; width:741.47px; height:141.6px;" in html
    assert "stroke-dasharray" in html


def test_closing_row_and_totals_come_from_the_data():
    data = _data(2)
    data["totals"] = {"subtotal": Decimal("3450.00"), "discount": Decimal("50.00"), "taxable": Decimal("3400.00"),
                      "vat": Decimal("510.00"), "total": Decimal("3910.00")}
    html = build_invoice_html_v39(data)
    for figure in (">30.0<", ">3,450.00<", ">50.00<", ">3,400.00<", ">510.00<", ">3,910.00<"):
        assert figure in html, figure


def test_nil_discount_prints_a_bare_zero_like_access():
    assert ">0<" in build_invoice_html_v39(_data())


def test_credit_payment_label_prints_as_it_is():
    html = build_invoice_html_v39(_data(payment_label="آجل"))
    assert ">آجل<" in html and ">نقدى<" not in html


def test_quantity_prints_whole_or_its_own_decimals():
    line = {**_line("A", "صنف", 1, "10.00"), "qty": Decimal("2.50")}
    html = build_invoice_html_v39(_data(lines=[line]))
    assert ">2.5<" in html and ">2.5<" in html.split('class="sum"')[1]


def test_unit_column_only_when_ticked():
    on = build_invoice_html_v39(_data(show_unit=True))
    assert "الوحدة" in on and ">حبة<" in on
    assert "الوحدة" not in build_invoice_html_v39(_data())


def test_description_column_only_when_ticked():
    lines = [_line("A", "صنف", 1, "10.00", description="وصف <خاص>")]
    on = build_invoice_html_v39(_data(lines=lines, show_description=True))
    off = build_invoice_html_v39(_data(lines=lines))
    assert "وصف الصنف" in on and "وصف &lt;خاص&gt;" in on
    assert "وصف الصنف" not in off and "خاص" not in off


def test_qr_is_the_sources_own_size_and_place():
    html = build_invoice_html_v39(_data(8))
    assert QR_PX == round(82.4 * 4 / 3, 2)
    assert f"width:{QR_PX}px; height:{QR_PX}px" in html
    # Eight rows, as in the source: the QR frame's top lands within 0.3 pt of the source's 624.7 pt.
    assert "left:44.93px; top:832.57px; width:126.93px; height:112.4px;" in html


def test_stamp_only_when_ticked_and_stored():
    assert 'data-company-stamp="1"' not in build_invoice_html_v39(_data())
    assert build_invoice_html_v39(_data(show_stamp=True)).count('data-company-stamp="1"') == 1
    seller = {**_data()["seller"], "stamp": None}
    assert 'data-company-stamp="1"' not in build_invoice_html_v39(_data(show_stamp=True, seller=seller))


def test_eight_rows_fit_one_page_like_the_source():
    assert build_invoice_html_v39(_data(8)).count("data-sheet") == 1
    assert build_invoice_html_v39(_data(9)).count("data-sheet") == 2


def test_long_invoice_paginates_with_header_and_footer_on_every_page():
    html = build_invoice_html_v39(_data(35))
    sheets = _sheets(html)
    assert len(sheets) >= 3
    for i, sheet in enumerate(sheets, start=1):
        assert "مؤسسة فؤاد صالح بن يحيى مهدي التجارية" in sheet and ">INvoice No :<" in sheet and ">S.N<" in sheet
        assert f"صفحة رقم ( <bdi>{i}</bdi> / <bdi>{len(sheets)}</bdi> )" in sheet
        assert sheet.count('<tr class="item"') >= 1          # never a page without rows
        assert ('alt="QR"' in sheet) == (i == len(sheets))   # the band on the last page only
        assert ('class="sum"' in sheet) == (i == len(sheets))
    assert html.count(">1014<") == 35                         # every row printed once
    assert ">36<" not in html and ">35<" in html              # S.N runs on across pages


def test_stamp_takes_room_from_the_last_page():
    assert build_invoice_html_v39(_data(6, show_stamp=True)).count("data-sheet") == 1
    assert build_invoice_html_v39(_data(8, show_stamp=True)).count("data-sheet") == 2


def test_full_national_address_wraps_instead_of_being_cut():
    address = ("مكة المكرمة - حي بطحاء قريش - شارع علي بن منظور - مبنى 2978 - الرقم الفرعي 8394"
               " - الرمز البريدي 24361")
    html = build_invoice_html_v39(_data(customer={**_data()["customer"], "address": address}))
    cell = re.search(r'<div style="([^"]*)">' + re.escape(address) + "</div>", html)
    assert cell, "address printed whole, in one wrapping block"
    style = cell.group(1)
    assert "overflow-wrap:anywhere" in style and "white-space:nowrap" not in style
    assert float(re.search(r"font-size:([\d.]+)px", style).group(1)) >= 8.0 * 4 / 3


def test_long_names_grow_their_rows():
    long_name = "شراع سنتافي اصلي مع كامل الملحقات والتركيب لون اسود " * 2
    html = build_invoice_html_v39(_data(lines=[_line("A", long_name, 1, "10.00")]))
    heights = [float(h) for h in re.findall(r'<tr class="item" style="height:([\d.]+)px;">', html)]
    assert heights and heights[0] > 22.15 * 4 / 3 + 1
