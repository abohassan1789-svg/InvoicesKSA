"""«شيم5» (v32) — the replica of the user's «شركة شيم المجد للتجارة» Access invoice:
live data binding, the paid / balance line, the QR size, the stamp, the optional
columns and the Access-style pagination (header and totals footer on every page)."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v32 import QR_PX_V32, amount_in_words_shiyam, build_invoice_html_v32


def _line(code: str, name: str, qty: int, price: str, unit: str = "درزن") -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    return {"code": code, "name": name, "unit": unit, "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15"), "vat_amount": vat, "total": before + vat}


def _data(n: int = 1, **over) -> dict:
    lines = [_line("6291109762539", "مجموعة العناية في الجسم", 48, "15.00", "صندوق") for _ in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "4427", "issue_datetime": datetime.datetime(2026, 8, 6, 10, 0),
        "payment_label": "نقدي",
        "seller": {"name": "شركة شيم المجد للتجارة", "address": "الرياض،الرياض،عبدالعزيز بن عبدالملك1492",
                   "vat": "312425692100003", "cr": "1009077960",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"name": "شركة خبراء الجمال المتطورة", "address": "مكة المكرمة،حي الاندلس،شارع 218",
                     "vat": "314221454200003", "cr": "", "phone": "0551234567"},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": True, "show_description": False, "show_stamp": True, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


def _sheets(html: str) -> list[str]:
    return html.split("<div data-sheet")[1:]


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v32(_data())
    for needle in (
        "شركة شيم المجد للتجارة", "عبدالعزيز بن عبدالملك1492", "الرقم الضريبى : <bdi>312425692100003",
        "س ت&nbsp;&nbsp;: <bdi>1009077960", "فاتورة ضريبية", "Tax Invoice", "Invoice No", "رقم الفاتورة",
        ">4427<", "Date / <bdi>تاريخ", "06-08-2026", "Paymentn Mode", "طريقة الدفع", "نقدا",
        "Mr / Mrs/ <bdi>السيد / السيدة", "Addre /<bdi>العنوان", "Mobile / <bdi>رقم الجوال", "0551234567",
        "Vat / <bdi>الرقم الضريبى", "شركة خبراء الجمال المتطورة", "314221454200003",
        "رقم الصنف /", "Cpde", "Description / <bdi>البيان", "unit", "الوحدة", "Qty", "الكمية",
        "Unit price", "سعر الوحدة", "Vat Rate", "قيمة الضريبة", "Total Amount", "المبلغ الإجمالى",
        "6291109762539", "مجموعة العناية في الجسم", "صندوق", ">48<", ">15.00<", ">108.00<", ">828.00<",
        "Amount (in Words)", "Eight hundred and twenty-eight Saudi Riyals", "Sub Total", "حاصل جمع",
        "ضريبة", "Discount", "خصم", "مجموع", "Advance 0.00 Paid", "Balance 0.00",
        "Resiever Sign", "توقيع المستلم", "Salesman Sign", "توقيع البائع", 'alt="QR"', 'data-company-stamp="1"',
    ):
        assert needle in html, needle
    assert len(_sheets(html)) == 1
    assert 'alt="logo"' not in html                    # the source has no logo


def test_credit_invoice_owes_the_total_and_prints_its_payment_label():
    html = build_invoice_html_v32(_data(payment_label="آجل"))
    assert "نقدا" not in html and "آجل" in html
    assert "Balance 828.00" in html


def test_amount_in_words():
    assert amount_in_words_shiyam(Decimal("7173.70")) == (
        "Seven thousand one hundred and seventy-three Saudi Riyals and seventy Halalas")
    assert amount_in_words_shiyam(Decimal("92000")) == "Ninety-two thousand Saudi Riyals"


def test_unit_column_follows_the_toggle():
    assert "صندوق" in build_invoice_html_v32(_data())
    html = build_invoice_html_v32(_data(show_unit=False))
    assert "صندوق" not in html and "<bdi>الوحدة</bdi>" not in html


def test_description_column_only_when_ticked():
    lines = [{**_line("A1", "صنف", 1, "10.00"), "description": "وصف <b>"}]
    on = build_invoice_html_v32(_data(lines=lines, show_description=True))
    off = build_invoice_html_v32(_data(lines=lines, show_description=False))
    assert "وصف الصنف" in on and "وصف &lt;b&gt;" in on
    assert "وصف الصنف" not in off and "وصف &lt;b&gt;" not in off


def test_qr_is_the_sources_own_size_and_place():
    tag = next(t for t in re.findall(r"<img[^>]*>", build_invoice_html_v32(_data())) if 'alt="QR"' in t)
    assert QR_PX_V32 == 121.07                          # 90.8pt, the source's QR
    assert f"left:614.53px; top:227.33px; width:{QR_PX_V32}px; height:{QR_PX_V32}px" in tag


def test_stamp_only_when_ticked_and_stored():
    assert "data-company-stamp" not in build_invoice_html_v32(_data(show_stamp=False))
    seller = {**_data()["seller"], "stamp": None}
    assert "data-company-stamp" not in build_invoice_html_v32(_data(seller=seller))


def test_ten_design_rows_fit_one_page_even_with_the_stamp():
    assert len(_sheets(build_invoice_html_v32(_data(10)))) == 1


def test_long_invoice_repeats_header_and_totals_footer_on_every_page():
    html = build_invoice_html_v32(_data(31))
    sheets = _sheets(html)
    assert len(sheets) == 4                            # 10 + 10 + 10 + 1, like the source
    for sheet in sheets:
        assert "Tax Invoice" in sheet and 'alt="QR"' in sheet and "شركة خبراء الجمال المتطورة" in sheet
        assert "Amount (in Words)" in sheet and "Total Amount" in sheet
    assert html.count("6291109762539") == 31
    assert sheets[-1].count("6291109762539") == 1      # no blank trailing page
    assert all("data-company-stamp" not in s for s in sheets[:-1])
    assert "data-company-stamp" in sheets[-1]
