"""The VAT rate a print names on its totals row, now that rates are per line."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.models.sales_invoice import headline_vat_rate, vat_category_for_rate


@pytest.mark.parametrize(
    ("rates", "expected"),
    [
        ([], "15"),
        ([None, ""], "15"),
        (["15.00", "15"], "15"),
        (["0.00"], "0"),
        ([Decimal("15.00"), Decimal("0.00")], "15"),   # exempt items mixed in
        (["5.5"], "5.5"),
    ],
)
def test_headline_vat_rate(rates, expected):
    assert headline_vat_rate([{"vat_rate": r} for r in rates]) == expected


def test_vat_category_follows_the_rate():
    assert vat_category_for_rate(Decimal("0.00")) == "E"
    assert vat_category_for_rate(Decimal("15.00")) == "S"
