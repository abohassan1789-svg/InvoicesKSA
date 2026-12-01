"""«شراكة المستقبل3» (v34) — the replica of the user's Access tax invoice of
«مجموعة شراكة المستقبل للتجارة»: live data binding, the source's number quirks,
the paid row, the unit / description columns, the QR size, the stamp and
pagination."""

from __future__ import annotations

import datetime
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v34 import amount_in_words_sharaka, build_invoice_html_v34


def _line(code: str, name: str, qty: int, price: str, description: str = "") -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    return {"code": code, "name": name, "unit": "حبة", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15"), "vat_amount": vat, "total": before + vat,
            "description": description}


def _data(n: int = 1, **over) -> dict:
    lines = [_line("1019", "لمبات مشفر", 1, "150.00") for _ in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "100201", "issue_datetime": datetime.datetime(2026, 1, 3, 10, 0),
        "payment_label": "نقدي",
        "seller": {"name": "مجموعة شراكة المستقبل للتجارة", "address": "الرياض - طريق الحاير",
                   "vat": "310221720700003", "cr": "1010000000",
                   "logo": b"\x89PNG-logo", "logo_mime": "image/png",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"name": "مؤسسة الفتح داش لزينة السيارات", "address": "مكة المكرمة - 4361 بطحا قريش - م",
                     "vat": "311927986500003", "cr": "", "phone": "0551234567"},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": True, "show_description": False, "show_stamp": True, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v34(_data())
    for needle in (
        "مجموعة شراكة المستقبل للتجارة", "الرياض - طريق الحاير", 'س ت : <bdi dir="ltr">1010000000</bdi>',
        'alt="logo"',
        "الفرع", "المركز الرئيسى", "فاتورة ضريبية", "التاريخ الميلادى", "03-01-2026",
        "اسم العميل", "مؤسسة الفتح داش لزينة السيارات", "عنوان العميل", "بطحا قريش",
        "الرقم الضريبى", "310221720700003", "رقم الفاتورة", "100201", "طريقة الدفع", ">نقدا<",
        "الرقم الضريبى للعميل", "311927986500003", "جوال العميل", "0551234567",
        "رقم الصنف", "وصف الصنف", "الوحدة", "الكمية", "السعر", "اجمالى السعر", "الضريبة", "اجمالى القيمة",
        "1019", "لمبات مشفر", "حبة", ">1<", ">150.00<", ">150.0<", ">22.50<", ">172.5<",
        "إجمالى الفاتورة", "القيمة المضافة", "صافى الفاتورة", "المبلغ المدفوع", "المبلغ كتابة", "ملاحظات",
        "فقط مائة واثنان وسبعون ريال وخمسون هللة", 'alt="QR"', 'data-company-stamp="1"',
    ):
        assert needle in html, needle
    assert html.count("data-sheet") == 1
    assert "الخصم" not in html                         # no discount → no discount row


def test_total_columns_keep_the_access_one_decimal_style():
    html = build_invoice_html_v34(_data(lines=[_line("1020", "لمبات مشفر لد", 8, "200.00")]))
    assert ">1,600.0<" in html and ">1,840.0<" in html and ">240.00<" in html and ">200.00<" in html
    odd = _line("1", "صنف", 1, "10.01")
    html = build_invoice_html_v34(_data(lines=[odd]))
    assert ">10.01<" in html and ">11.51<" in html     # a second decimal prints when there is one


def test_amount_in_words_matches_the_source_wording():
    assert amount_in_words_sharaka("13731") == "فقط ثلاثة عشر ألف وسبعمائة وواحد وثلاثون ريال"


def test_credit_invoice_pays_nothing_and_prints_its_label():
    html = build_invoice_html_v34(_data(payment_label="آجل"))
    assert ">آجل<" in html and ">نقدا<" not in html
    assert ">0.00<" in html


def test_discount_row_only_when_there_is_one():
    data = _data()
    data["totals"]["discount"] = Decimal("10.00")
    assert "الخصم" in build_invoice_html_v34(data)


def test_unit_column_follows_the_toggle():
    assert "الوحدة" in build_invoice_html_v34(_data())
    assert "الوحدة" not in build_invoice_html_v34(_data(show_unit=False))


def test_description_column_only_when_ticked():
    lines = [_line("1", "صنف", 1, "10.00", "وصف للطباعة")]
    off = build_invoice_html_v34(_data(lines=lines))
    on = build_invoice_html_v34(_data(lines=lines, show_description=True))
    assert "وصف للطباعة" not in off and "الوصف<" not in off
    assert "وصف للطباعة" in on and ">الوصف<" in on


def test_qr_keeps_the_source_box():
    # The source's own 90.7 × 90.4pt code at (55.8, 34.1)pt, ×4/3 — not QR_PRINT_PX.
    html = build_invoice_html_v34(_data())
    assert 'alt="QR" style="position:absolute; left:74.4px; top:45.47px; width:120.93px; height:120.53px;' in html


def test_seller_line_is_the_cr_not_a_fixed_phone():
    html = build_invoice_html_v34(_data())
    assert "0112647789" not in html and "هـاتف" not in html
    data = _data()
    data["seller"] = {**data["seller"], "cr": ""}
    assert "س ت :" not in build_invoice_html_v34(data)   # no CR → no line


def test_qr_can_be_left_out():
    assert 'alt="QR"' in build_invoice_html_v34(_data())
    assert 'alt="QR"' not in build_invoice_html_v34(_data(show_qr=False))


def test_stamp_only_when_asked():
    assert 'data-company-stamp="1"' not in build_invoice_html_v34(_data(show_stamp=False))


def test_long_invoice_paginates_with_the_header_on_every_page():
    html = build_invoice_html_v34(_data(35))
    sheets = html.count("data-sheet")
    assert sheets >= 3
    assert html.count("التاريخ الميلادى") == sheets      # header repeats
    assert html.count("المبلغ كتابة") == 1               # totals band once, on the last page
    assert html.rindex("المبلغ كتابة") > html.rindex("data-sheet")
    assert f"{sheets} / {sheets}" in html


def test_sample_sized_invoice_is_one_page():
    # The source's 9 rows + totals fit one page, with room for two more rows.
    assert build_invoice_html_v34(_data(9)).count("data-sheet") == 1
    assert build_invoice_html_v34(_data(11)).count("data-sheet") == 1
    assert build_invoice_html_v34(_data(12)).count("data-sheet") == 2
