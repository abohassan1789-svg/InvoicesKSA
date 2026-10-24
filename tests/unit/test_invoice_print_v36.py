"""«جود اقمشة» (v36) — the replica of the user's «مؤسسة جود محمد صالح للتجارة»
fabrics invoice: live data binding, the optional columns, the QR size, the stamp
and pagination."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v36 import amount_in_words_jood, build_invoice_html_v36


def _line(code: str, name: str, qty: int, price: str) -> dict:
    before = Decimal(qty) * Decimal(price)
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    return {"code": code, "name": name, "unit": "حبة", "qty": Decimal(qty), "price": Decimal(price),
            "before": before, "vat_rate": Decimal("15"), "vat_amount": vat, "total": before + vat}


def _data(n: int = 2, **over) -> dict:
    rows = [("004-06-0116", "مخاوير", 155, "40"), ("004-06-0117", "مخاوير", 174, "40")]
    lines = [_line(*rows[i % 2]) for i in range(n)]
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "845", "issue_datetime": datetime.datetime(2026, 9, 22, 10, 0),
        "payment_label": "نقدي",
        "seller": {"name": "جود محمد صالح للتجارة", "name_en": "Joud Mohammed Saleh Trading",
                   "address": "جدة: طريق الملك عبدالله", "address_en": "Jeddah: King Abdullah Road",
                   "vat": "311932655600003", "cr": "4030000000",
                   "logo": b"\x89PNG-logo", "logo_mime": "image/png",
                   "stamp": b"\x89PNG-stamp", "stamp_mime": "image/png"},
        "customer": {"name": "مؤسسة خالد محمد عبدالرحمن العبيدي للتجارة",
                     "address": "ابها 62521 حى النزهة المدينة المنورة 4576", "vat": "312632556800003", "cr": ""},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": Decimal("0"), "taxable": sub, "vat": vat, "total": sub + vat},
        "show_unit": False, "show_description": False, "show_stamp": False, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


def test_prints_the_live_invoice_like_the_source():
    html = build_invoice_html_v36(_data())
    for needle in (
        "EST: Joud Mohammed Saleh Trading", "Selling fabrics and ready-made clothe", "Jeddah: King Abdullah Road",
        "Vat No.: 311932655600003", "مؤسسة: جود محمد صالح للتجارة", "لبيع الأقمشة والملابس الجاهزة",
        "جدة: طريق الملك عبدالله", "الرقم الضريبي:", 'alt="logo"', "فاتورة ضريبية", "Customer", "Vat No:",
        "الضريبي للعميل", "312632556800003", "VAT Reg", "Cert.:", "Inv :", "رقم الفاتورة", ">845<",
        "Date:.", "التاريخ", "22-09-2026", "Customer Name:.", "اسم العميل",
        "مؤسسة خالد محمد عبدالرحمن العبيدي للتجارة", "Adress:.", "العنوان", "ابها 62521 حى النزهة",
        "Salles Type", "نوع البيع", ">نقدا<", "رقم الصنف", "Item No", "Description", "البيان", "الكميه",
        "Quantity", "السعر", "Price", "المبلغ الاجمالي", "Total Amount", "004-06-0116", ">155<", ">40<",
        ">6200<", ">6960<", "الإجمالى", "13,160.00", "Discount", "الخصم", ">0.00<", "ضريبة القيمة المضافة",
        '<bdi dir="ltr">%15</bdi>', "1,974.00", "Net Total", "الصافى", "15,134.00",
        "فقط خمسة عشر ألف ومائة وأربعة وثلاثون ريال", 'alt="QR"',
    ):
        assert needle in html, needle
    assert html.count("data-sheet") == 1
    assert "4030000000" not in html                     # the source prints no seller CR
    assert 'data-company-stamp="1"' not in html
    assert "الوحدة" not in html                         # no unit column unless ticked


def test_names_already_carrying_the_prefix_are_not_doubled():
    seller = {**_data()["seller"], "name": "مؤسسة: جود محمد صالح للتجارة", "name_en": "EST: Joud Trading"}
    html = build_invoice_html_v36(_data(seller=seller))
    assert "مؤسسة: مؤسسة" not in html and "EST: EST:" not in html


def test_credit_invoice_prints_its_payment_label():
    html = build_invoice_html_v36(_data(payment_label="آجل"))
    assert ">آجل<" in html and ">نقدا<" not in html


def test_general_number_quirk_keeps_fractions():
    data = _data(1)
    data["lines"][0].update(price=Decimal("34.79"), before=Decimal("2400.51"))
    html = build_invoice_html_v36(data)
    assert ">34.79<" in html and ">2400.51<" in html


def test_amount_in_words_matches_the_source_wording():
    assert amount_in_words_jood(Decimal("15134.00")) == "فقط خمسة عشر ألف ومائة وأربعة وثلاثون ريال"
    assert amount_in_words_jood(Decimal("12.50")) == "فقط اثنا عشر ريال وخمسون هللة"


def test_unit_column_only_when_ticked():
    html = build_invoice_html_v36(_data(show_unit=True))
    assert "الوحدة" in html and ">Unit<" in html and ">حبة<" in html
    # Between «الكميه» and «السعر», as the sister «جود اكسسوار» sample has it.
    assert html.index("Quantity") < html.index(">Unit<") < html.index(">Price<")


def test_qr_keeps_the_source_size_and_place():
    html = build_invoice_html_v36(_data())
    # 77.1, 206.4 pt, 90.8pt square → ×4/3 px, as the source.
    assert "left:102.8px; top:275.2px; width:121.07px; height:121.07px" in html


def test_stamp_prints_only_when_ticked_and_stored():
    assert 'data-company-stamp="1"' in build_invoice_html_v36(_data(show_stamp=True))
    seller = {**_data()["seller"], "stamp": None}
    assert 'data-company-stamp="1"' not in build_invoice_html_v36(_data(show_stamp=True, seller=seller))


def test_long_invoice_paginates_with_the_header_on_every_page():
    html = build_invoice_html_v36(_data(40))
    sheets = html.count("data-sheet")
    assert sheets == 4
    assert html.count("فاتورة ضريبية") == sheets       # letterhead + frame repeat
    assert html.count("Net Total") == 1                 # totals on the last page only
    assert html.count("004-06-01") == 40                # every row printed once
    assert html.rindex("data-sheet") < html.index("Net Total")


def test_rows_never_run_past_the_page():
    html = build_invoice_html_v36(_data(40, show_stamp=True))
    for sheet in html.split("data-sheet")[1:]:
        heights = [float(h) for h in re.findall(r'<tr style="height:([\d.]+)px;">', sheet)]
        assert 400 * 4 / 3 + sum(heights) <= 770 * 4 / 3 + 0.5


def test_one_page_invoice_has_no_trailing_blank_sheet():
    html = build_invoice_html_v36(_data(10))
    assert html.count("data-sheet") == 1
    assert "break-after:page" not in html
