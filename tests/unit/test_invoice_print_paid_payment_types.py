"""تحويل / شيك / نقاط بيع are paid on the invoice, like نقدي (user 2026-11-08):
the templates that print a paid amount or «مدفوع» must treat them as paid."""

from __future__ import annotations

import pytest

from app.ui.screens import (
    saudi_invoice_print_v31 as v31,
    saudi_invoice_print_v32 as v32,
    saudi_invoice_print_v33 as v33,
    saudi_invoice_print_v34 as v34,
    saudi_invoice_print_v42 as v42,
)

MODULES = [v31, v32, v33, v34, v42]


@pytest.mark.parametrize("module", MODULES, ids=lambda m: m.__name__.rsplit("_", 1)[-1])
@pytest.mark.parametrize("label", ["نقدي", "تحويل", "شيك", "نقاط بيع"])
def test_paid_types_count_as_paid(module, label):
    assert module._is_paid({"payment_label": label})


@pytest.mark.parametrize("module", MODULES, ids=lambda m: m.__name__.rsplit("_", 1)[-1])
def test_credit_is_not_paid(module):
    assert not module._is_paid({"payment_label": "آجل"})


@pytest.mark.parametrize("module", [v32, v34], ids=["v32", "v34"])
def test_the_cash_word_stays_for_cash_only(module):
    # «نقدا» is the source's word for نقدي; a transfer prints its own label.
    assert module._is_cash({"payment_label": "نقدي"})
    assert not module._is_cash({"payment_label": "تحويل"})
