"""«فاكهة الصيف» (v44) — the replica of the Odoo invoice of «شركة فاكهة الصيف للتجارة»."""

from __future__ import annotations

import datetime
from decimal import Decimal

from app.ui.screens import saudi_invoice_print_v44 as v44
from app.ui.screens.saudi_invoice_print_phase1 import build_phase1_invoice_summer_fruit
from app.ui.screens.saudi_invoice_print_v44 import address_fields, build_invoice_html_v44


def _line(name="كعب غزال كرتون 4 علب", qty="169", price="25", **over):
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
        "invoice_number": "INV/2026/4732", "issue_datetime": datetime.datetime(2026, 9, 3, 10, 0),
        "payment_label": "آجل",
        "seller": {"name": "شركة فاكهة الصيف للتجارة", "vat": "310613422700003",
                   "address": "ابي سعد الوزير حي العزيزية - الرياض 14512 - 3238 7867",
                   "address_en": "الرياض - العزيزية - سوق الجملة للخضار والفواكه"},
        "customer": {"code": "1", "name": "شركة نوره حزام سعيد الثبيتي للتجارة", "vat": "312289268700003",
                     "address": "الطائف - حي ام السباع - مبنى 4446 - الرمز البريدي 26517"},
        "lines": lines,
        "totals": {"subtotal": before, "discount": Decimal("0"), "taxable": before, "vat": vat,
                   "total": before + vat},
        "qr_payload": "AQVTZWxsZXI=",
    }
    data.update(over)
    return data


def test_prints_the_source_invoice_live_from_data():
    html = build_invoice_html_v44(_data())
    for text in ("شركة فاكهة الصيف للتجارة", "ابي سعد الوزير حي العزيزية - الرقم الضريبي",
                 "(310613422700003)", "الرياض 14512", "3238 7867", "INV/2026/4732",
                 "03 سبتمبر, 2026", "شركة نوره حزام سعيد الثبيتي للتجارة", "312289268700003",
                 "حي ام السباع", "الطائف", "26517", "4446", "المملكة", "السعودية",
                 "SR 4,858.75", "SR 4,225.00", "SR 633.75", "25.00", "169.000", "15%",
                 "الرياض - العزيزية - سوق الجملة للخضار والفواكه", "Page: 1 / 1"):
        assert text in html, text
    assert html.count('data-sheet') == 1


def test_seller_block_is_the_selected_company():
    html = build_invoice_html_v44(_data(seller={"name": "شركة أخرى", "vat": "399999999900003",
                                                "address": "جدة - حي الروضة"}))
    assert "شركة أخرى" in html and "(399999999900003)" in html
    assert "جدة - الرقم الضريبي" in html and "حي الروضة" in html
    assert "فاكهة الصيف" not in html


def test_address_fields_split_a_saudi_address():
    assert address_fields("جدة - حي البلد - شارع الملك عبدالعزيز - مبنى 6883 - الرقم الفرعي 2857 - "
                          "الرمز البريدي 22233") == {
        "city": "جدة", "district": "حي البلد", "street": "شارع الملك عبدالعزيز", "building": "6883",
        "additional": "2857", "postal": "22233"}
    assert address_fields("جدة - حي البلد - شارع الميزان - 21425")["postal"] == "21425"
    assert address_fields("المدينة - حي التطور - 7051")["building"] == "7051"
    assert address_fields("") == {k: "" for k in ("street", "building", "city", "district", "postal",
                                                  "additional")}


def test_long_invoice_paginates_with_totals_on_the_last_page():
    html = build_invoice_html_v44(_data([_line() for _ in range(45)]))
    sheets = html.split("data-sheet")[1:]
    assert len(sheets) >= 3
    assert all("Total Amount Due" not in s for s in sheets[:-1])
    assert "Total Amount Due" in sheets[-1]
    assert f"Page: {len(sheets)} / {len(sheets)}" in sheets[-1]


def test_stamp_only_when_asked():
    seller = {**_data()["seller"], "stamp": b"\x89PNG\r\n\x1a\nfake", "stamp_mime": "image/png"}
    assert "data-company-stamp" not in build_invoice_html_v44(_data(seller=seller))
    assert "data-company-stamp" in build_invoice_html_v44(_data(seller=seller, show_stamp=True))


def test_description_under_the_name_only_when_shown():
    lines = [_line(description="عصير طازج")]
    assert "عصير طازج" not in build_invoice_html_v44(_data(lines))
    assert "عصير طازج" in build_invoice_html_v44(_data(lines, show_description=True))


def test_fonts_are_bundled():
    css = v44._font_face_css()
    assert css.count("font-family:'Summer Almarai'") == 4
    assert "data:font/woff2;base64," in css


def test_phase1_wrapper_swaps_the_qr():
    data = _data()
    assert build_phase1_invoice_summer_fruit(data) != build_invoice_html_v44(data)
