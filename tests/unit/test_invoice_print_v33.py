"""«غيوم» (v33) — the replica of the user's «مؤسسة غيوم المنارة» tax invoice:
live data binding, invoice type / paid by, the words, the QR size, the stamp
and pagination."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v33 import amount_in_words_ghuyum, build_invoice_html_v33


def _line(code: str, name: str, qty: int, price: str) -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    return {"code": code, "name": name, "unit": "حبة", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15"), "vat_amount": vat, "total": before + vat}


def _data(n: int = 1, **over) -> dict:
    lines = [_line("84353-3", "بنطلون", 69, "34.79") for _ in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "1277", "issue_datetime": datetime.datetime(2026, 9, 19, 11, 0),
        "payment_label": "نقدي",
        "seller": {"name": "مؤسسة غيوم المنارة", "name_en": "Qoyoum Al-Manara Est",
                   "address": "طريق احمر الهمداني\nحي نخب – 89874 – الدرب",
                   "address_en": "Ahmar Al Hamdani Rd – Nakhab District",
                   "vat": "310391847600003", "cr": "7050910343",
                   "logo": b"\x89PNG-logo", "logo_mime": "image/png",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"name": "شركة اطياف القمة التجارية", "address": "جدة،حي البلد،الملك عبد العزيز22233",
                     "vat": "311295947100003", "cr": "", "phone": "0551234567"},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": True, "show_description": False, "show_stamp": True, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v33(_data())
    for needle in (
        "مؤسسة غيوم المنارة", "Qoyoum Al-Manara Est", "VAT N.O :  310391847600003", "Cr: 7050910343",
        "الرقم الضريبى : 310391847600003", "س ت  : 7050910343", 'alt="logo"',
        "Customer :", "العميل :", "شركة اطياف القمة التجارية", "Vat No : ", "311295947100003",
        "Mobile:", "0551234567", "Adress : ", "العنوان :", "جدة،حي البلد،الملك عبد العزيز22233",
        "INVoiCe  NO:", "رقم الفاتورة :", ">1277<", " Date : ", "19-09-2026", "INVoiCe  Type :",
        "نوع الفاتوره :", "مدفوع", "paid By : ", "طريقة الدفع :", "نقدي",
        "NO.", "الرقم", "SKU", "الرمز", "Description البيان", "Qty", "الكمية", "U.Price", "سعر الوحدة",
        "T.price", "سعر الاجمالي", "VAT 15%", "الضريبة", "Total With Vat", "اجمالي مع الضريبة",
        "84353-3", "بنطلون", ">69<", "34.79", "2,400.51", "360.08", "2,760.59",
        "Notes       ملاحظات", "Total Bfore Vat", "الاجمالي قبل الضريبة", "Grand Total", "المبلغ الاجمالي",
        "فقط ألفان وسبعمائة وستون ريال", "المدير العام",
        "طريق احمر الهمداني – حي نخب – 89874 – الدرب", "Ahmar Al Hamdani Rd – Nakhab District",
        "تفاصيل البنك : بنك الأهلي", "SA73 1000 0047 1000 0062 6800", 'alt="QR"', 'data-company-stamp="1"',
    ):
        assert needle in html, needle
    assert html.count("data-sheet") == 1
    assert "Discount" not in html                     # no discount → no discount row


def test_credit_invoice_and_discount():
    data = _data(payment_label="آجل")
    data["totals"].update(discount=Decimal("100.00"))
    html = build_invoice_html_v33(data)
    assert "مدفوع" not in html
    assert html.count("آجل") == 2                     # invoice type + paid by
    assert "Discount" in html and "100.00" in html


def test_footer_skips_an_english_address_that_is_the_arabic_one():
    data = _data()
    data["seller"]["address_en"] = data["seller"]["address"]
    html = build_invoice_html_v33(data)
    assert html.count("طريق احمر الهمداني – حي نخب") == 1


def test_words_follow_the_source():
    assert amount_in_words_ghuyum(Decimal("31625.00")) == "فقط واحد وثلاثون ألف وستمائة وخمسة وعشرون ريال"
    assert amount_in_words_ghuyum(Decimal("10.50")).endswith("ريال وخمسون هللة")


def test_qr_logo_and_stamp_take_the_source_rects():
    html = build_invoice_html_v33(_data())
    # QR: the source's 57.9,593.2 – 157.5,692.5 pt (× 4/3 px), not QR_PRINT_PX.
    assert re.search(r'alt="QR" style="position:absolute; left:77.2px; top:790.93px; width:132.8px; '
                     r'height:132.4px;', html)
    # logo: the source's 231.3,34.1 – 375.4,120.3 pt.
    assert "left:308.4px; top:45.47px; width:192.13px; height:114.93px;" in html
    # stamp: the source's stamp rect, stopping above «المدير العام» (top 666 pt).
    assert re.search(r'data-company-stamp="1"[^>]*left:580.13px; top:806.53px; width:140.13px; '
                     r'height:79.47px;', html)


def test_a_discount_row_keeps_the_qr_in_place_and_carries_a_row_over():
    data = _data(8)
    data["totals"].update(discount=Decimal("100.00"))
    html = build_invoice_html_v33(data)
    assert 'alt="QR" style="position:absolute; left:77.2px; top:790.93px;' in html
    assert html.count("data-sheet") == 2               # 8 rows + 4 totals rows no longer fit one page


def test_stamp_only_when_asked():
    assert 'data-company-stamp="1"' not in build_invoice_html_v33(_data(show_stamp=False))
    data = _data()
    data["seller"]["stamp"] = None
    assert 'data-company-stamp="1"' not in build_invoice_html_v33(data)
    assert "المدير العام" in build_invoice_html_v33(data)


def test_the_source_eight_rows_fit_one_page():
    assert build_invoice_html_v33(_data(8)).count("data-sheet") == 1


def test_a_long_invoice_paginates_with_header_and_footer_on_every_page():
    html = build_invoice_html_v33(_data(40))
    sheets = html.count("data-sheet")
    assert sheets >= 2
    assert html.count("INVoiCe  NO:") == sheets
    assert html.count("Total With Vat") == sheets
    assert html.count("تفاصيل البنك") == sheets
    assert html.count('alt="QR"') == 1 and html.count("Grand Total") == 1
    # every row printed once, numbered on across pages; no blank trailing sheet
    assert html.count("<tr ") == 40
    assert ">40</td>" in html
    assert html.rsplit("data-sheet", 1)[1].count("<tr ") >= 1


def test_nine_rows_carry_one_row_onto_the_totals_page():
    html = build_invoice_html_v33(_data(9))
    assert html.count("data-sheet") == 2
    assert html.rsplit("data-sheet", 1)[1].count("<tr ") == 1
