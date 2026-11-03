"""«سند الذهب» (v14): the gold receipt voucher drawn like «نموذج الذهب» (2026-10-30)."""

from __future__ import annotations

import datetime
from decimal import Decimal

from app.ui.screens.saudi_receipt_voucher_print_v14 import build_receipt_voucher_html_v14


def _data(**kw):
    data = {
        "number": "113", "issue_date": datetime.datetime(2026, 8, 10, 12, 0),
        "receipt_type": "ذهب كسر عيار 21", "quantity": Decimal("382.5"),
        "purpose": "لكم قبض ذهب كسر عيار 21", "amount": Decimal("0"),
        "received_from": "شركة الالماس الخاص الذهبيه للتجارة", "received_from_vat": "314679148600003",
        "received_from_address": "جدة - حي مشرفة",
        "seller": {"name": "شركة أصداف لانا للمعادن الثمينة", "name_en": "Asdaf Lana", "vat": "311165720100003",
                   "cr": "1010292897"},
    }
    data.update(kw)
    return data


def test_prints_the_sheet_columns_and_the_gold_layout():
    html = build_receipt_voucher_html_v14(_data())
    for needle in ("سند قبض", "تاريخ السند", "رقم السند", "نوع القبض", "الكمية", "البيان", "Voucher N#",
                   "استلمنا من", "ذهب كسر عيار 21", ">382.5<", "لكم قبض ذهب كسر عيار 21", "10-08-2026",
                   "إجمالى الكمية المستلمة", "Summary TransctionS / الملخص", "المستلم", "المسلم",
                   "شركة الالماس الخاص الذهبيه للتجارة", "314679148600003", "1010292897", "@page { size:A4"):
        assert needle in html, needle
    assert "QR" not in html


def test_karat_comes_from_the_receipt_type_when_not_given():
    html = build_receipt_voucher_html_v14(_data(receipt_type="ذهب كسر عيار 18", quantity=Decimal("10")))
    assert html.count(">10<") == 1        # the summary cell under 18K only


def test_money_voucher_falls_back_to_amount_and_payment_type():
    html = build_receipt_voucher_html_v14(_data(quantity=None, receipt_type=None, amount=Decimal("1500"),
                                                payment_type="نقدي"))
    assert ">1,500.0<" in html and "نقدي" in html
