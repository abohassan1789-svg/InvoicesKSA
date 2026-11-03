"""«نموذج الذهب» (v40): the gold-invoice replica prints weight / charge / karat and
the per-karat weight summary from the ordinary invoice data (added 2026-10-30)."""

from __future__ import annotations

import datetime
from decimal import Decimal

from app.ui.screens.saudi_invoice_print_v40 import _charge, _columns, _measure, _plain, build_invoice_html_v40


def _line(name, karat, weight, charge):
    before = (Decimal(weight) * Decimal(charge)).quantize(Decimal("0.01"))
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    return {"code": "", "name": name, "karat": karat, "qty": Decimal(weight), "price": Decimal(charge),
            "before": before, "vat_amount": vat, "vat_rate": Decimal("15"), "total": before + vat}


def _data(lines, **kw):
    sub = sum(ln["before"] for ln in lines)
    vat = sum(ln["vat_amount"] for ln in lines)
    data = {
        "invoice_number": "317", "issue_datetime": datetime.datetime(2026, 1, 12, 20, 2, 25),
        "payment_label": "نقدي",
        "seller": {"name": "شركة أصداف لانا للمعادن الثمينة", "name_en": "Asdaf Lana",
                   "vat": "311165720100003", "cr": "1010292897", "phone": "0550000000"},
        "customer": {"name": "شركة المميزة للذهب والمجوهرات", "vat": "311305943100003"},
        "lines": lines,
        "totals": {"subtotal": sub, "discount": 0, "taxable": sub, "vat": vat, "total": sub + vat},
    }
    data.update(kw)
    return data


def test_source_invoice_figures():
    html = build_invoice_html_v40(_data([_line("ذهب عيار 21", "21K", "1015.01", "486")]))
    for needle in ("الوزن", "WEIGHT", "الأجور", "MK-Charge", "العيار", "PURITY", "صافى القيمة",
                   "Total AMT", ">21k<", ">1,015.01<", ">486.0<", ">493,294.9<", ">15%<", ">567,289.1<",
                   ">493,294.86<", ">73,994.23<", ">567,289.09<", "إجمالى الضريبة 15 %",
                   "Summary TransctionS / الملخص", ">1015.01<", "12-01-2026", "20:02:25", "نقدية",
                   "0550000000", "data:image/png;base64,"):
        assert needle in html, needle
    assert html.count('data-sheet') == 1


def test_karat_summary_sums_weight_per_karat():
    lines = [_line("أ", "18K", "2.5", "10"), _line("ب", "18k", "1.25", "10"),
             _line("ج", "24K", "3", "10"), _line("د", None, "9", "10")]
    html = build_invoice_html_v40(_data(lines))
    assert ">3.75<" in html and ">3<" in html
    assert ">9<" not in html          # a line without a karat is not summed


def test_formats():
    assert _measure(Decimal("1015")) == "1,015.0"
    assert _measure(Decimal("1015.010")) == "1,015.01"
    assert _plain(Decimal("1015.50")) == "1015.5"
    assert _charge(Decimal("486")) == "486.0"
    assert _charge(Decimal("480.271979")) == "480.27"


def test_unit_and_description_columns_keep_the_table_width():
    base = sum(w for *_r, w in _columns(False, False))
    both = _columns(True, True)
    assert [k for k, *_r in both][-5:] == ["karat", "unit", "pdesc", "name", "sn"]
    assert abs(sum(w for *_r, w in both) - base) < 1e-6


def test_discount_adds_two_totals_rows():
    lines = [_line("أ", "21K", "10", "100")]
    data = _data(lines)
    data["totals"].update(discount=Decimal("100"), taxable=Decimal("900"), vat=Decimal("135"),
                          total=Decimal("1035"))
    html = build_invoice_html_v40(data)
    assert "الخصم" in html and "الإجمالى بعد الخصم" in html and ">900.00<" in html


def test_long_invoice_paginates_and_keeps_the_band_on_the_last_sheet():
    lines = [_line(f"سلسلة ذهب {i}", "21K", "10", "50") for i in range(40)]
    html = build_invoice_html_v40(_data(lines))
    assert html.count("data-sheet") >= 3
    assert html.count("Summary TransctionS") == 1
    assert html.rindex("Summary TransctionS") > html.rindex("data-sheet")
