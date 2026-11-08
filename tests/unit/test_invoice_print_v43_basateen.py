"""«البساتين» (v43) — the replica of the «المتكامل» invoice of «مؤسسه بيت البساتين للتجارة»."""

from __future__ import annotations

import datetime
from decimal import Decimal

from app.ui.screens import saudi_invoice_print_v43 as v43
from app.ui.screens.saudi_invoice_print_phase1 import build_phase1_invoice_basateen
from app.ui.screens.saudi_invoice_print_v43 import build_invoice_html_v43


def _line(name="برتقال عصير", qty="80", price="40", **over):
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    line = {"code": "1001", "name": name, "unit": "كرتون", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15"), "vat_amount": vat, "total": before + vat}
    line.update(over)
    return line


def _data(lines=None, **over):
    lines = lines if lines is not None else [_line()]
    before = sum((ln["before"] for ln in lines), Decimal(0))
    vat = sum((ln["vat_amount"] for ln in lines), Decimal(0))
    data = {
        "invoice_number": "273", "issue_datetime": datetime.datetime(2026, 3, 3, 13, 54),
        "payment_label": "آجل",
        "seller": {"name": "مؤسسه بيت البساتين للتجارة", "vat": "300024028400003", "cr": "1010884952"},
        "customer": {"code": "2260", "name": "مؤسسة موسي حمد على شاجري التجارية", "vat": "310497121900003"},
        "lines": lines,
        "totals": {"subtotal": before, "discount": Decimal("0"), "taxable": before, "vat": vat,
                   "total": before + vat},
        "qr_payload": "AQVTZWxsZXI=",
    }
    data.update(over)
    return data


def test_prints_the_source_invoice_live_from_data():
    html = build_invoice_html_v43(_data())
    for text in ("مؤسسه بيت البساتين للتجارة", "300024028400003", "مؤسسة موسي حمد على شاجري التجارية",
                 "310497121900003", "2026/03/03", "آجل", "برتقال عصير", "كرتون", "3,680.00", "3,200.00",
                 "480.00", "فقط ثلاثة آلاف وستمائة وثمانون ريال سعودي"):
        assert text in html, text
    # The source's own captions.
    for caption in ("رقم المستند", "رقم الحساب", "طريقة الدفع", "المستودع", "الرئيسي", "الخصم المقطوع",
                    "الضريبة المضافة", "صافي الفاتورة", "Discreption", "Print Date", "Page NO.", "مبيعات"):
        assert caption in html, caption


def test_tel_prints_the_seller_cr_and_numbers_are_zero_padded():
    html = build_invoice_html_v43(_data())
    assert "هاتف / Tel" in html and "1010884952" in html
    assert ">0273<" in html          # رقم المستند
    assert ">02260<" in html         # رقم الحساب
    assert v43._padded("INV-7", 4) == "INV-7"


def test_any_seller_can_use_it():
    html = build_invoice_html_v43(_data(seller={"name": "شركة أخرى", "vat": "399999999900003", "cr": "7000000001"}))
    assert "شركة أخرى" in html and "399999999900003" in html and "7000000001" in html
    assert "البساتين" not in html


def test_no_report_vendor_line():
    html = build_invoice_html_v43(_data())
    assert "Stcc" not in html and "Al-Motkamel" not in html


def test_cash_payment_label():
    assert ">نقدي<" in build_invoice_html_v43(_data(payment_label="نقدي"))


def test_words_with_halalas():
    assert v43._words(Decimal("3680.50")) == "فقط ثلاثة آلاف وستمائة وثمانون ريال سعودي وخمسون هللة"


def test_summary_row_sums_the_lines():
    html = build_invoice_html_v43(_data([_line(qty="10", price="12"), _line(qty="6", price="3")]))
    assert ">16.00<" in html     # quantities
    assert ">15.00<" in html     # prices
    assert ">158.70<" in html    # 138.00 + 20.70, totals incl. VAT


def test_long_invoices_paginate_with_page_numbers():
    html = build_invoice_html_v43(_data([_line() for _ in range(60)]))
    pages = html.count("data-sheet")
    assert pages >= 2
    assert f">{pages}<" in html
    # The summary row / totals print once, on the last page.
    assert html.count("صافي الفاتورة") == 1


def test_stamp_only_when_ticked():
    stamp = {"stamp": b"\x89PNG\r\n\x1a\n" + b"0" * 32, "stamp_mime": "image/png"}
    seller = {**_data()["seller"], **stamp}
    assert "data-company-stamp" not in build_invoice_html_v43(_data(seller=seller))
    assert "data-company-stamp" in build_invoice_html_v43(_data(seller=seller, show_stamp=True))


def test_unit_and_description_switches():
    lines = [_line(description="عصير طازج")]
    assert "كرتون" not in build_invoice_html_v43(_data(lines, show_unit=False))
    assert "عصير طازج" not in build_invoice_html_v43(_data(lines))
    assert "عصير طازج" in build_invoice_html_v43(_data(lines, show_description=True))


def test_amiri_is_bundled_for_mabiat():
    assert "Basateen Amiri" in v43._font_face_css()
    assert "data:font/woff2;base64," in v43._font_face_css()


def test_phase1_wrapper_swaps_the_qr():
    data = _data(qr_payload="PHASE2-SIGNED-PAYLOAD")
    assert build_phase1_invoice_basateen(data) != build_invoice_html_v43(data)
