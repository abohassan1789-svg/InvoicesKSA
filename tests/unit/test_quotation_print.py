"""«عرض سعر» — any Phase-2 invoice template printed as a price quotation.

User request (2026-11-16): a «عرض سعر» button in the «طباعة» window offering the
same Phase-2 templates, printed WITHOUT a QR, titled «عرض سعر / Quotation», with
«رقم العرض / تاريخ العرض» instead of the invoice number/date labels, and without
the «فاتورة ضريبية صادرة وفق أحكام …» footer sentence. The quote number defaults
to the open invoice's number and can be edited.
"""

from __future__ import annotations

import datetime
import os
import re
from decimal import Decimal

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtWidgets import QApplication

from app.services.saudi_sales_invoice_service import SaudiSalesInvoiceService
from app.ui.screens import saudi_invoice_print
from app.ui.screens.saudi_invoice_print import (
    QUOTATION_BLANK_QR_URI,
    QUOTATION_NO_QR,
    _default_pdf_name,
    qr_data_uri,
    qr_vector_data_uri,
)
from app.ui.screens.saudi_quotation_print import (
    quotation_builder,
    quotation_data,
    to_quotation_html,
)
from app.ui.screens.saudi_sales_invoice_page import SaudiSalesInvoicePage

from tests.unit.test_saudi_sales_invoice_page import FakeRepo

_PHASE2_TEMPLATE_COUNT = 42


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def page(qapp):
    return SaudiSalesInvoicePage(service=SaudiSalesInvoiceService(repository=FakeRepo()))


def _line(name, qty, price):
    qty, price = Decimal(qty), Decimal(price)
    before = qty * price
    vat = (before * Decimal("0.15")).quantize(Decimal("0.01"))
    return {"code": "", "name": name, "unit": "برميل", "qty": qty, "price": price, "before": before,
            "vat_rate": Decimal("15"), "vat_amount": vat, "total": before + vat}


def _data():
    lines = [_line("برميل بترومين هيدروليك", "24", "1580"), _line("برميل بترومين ديزل 15/40", "25", "1700")]
    before = sum((ln["before"] for ln in lines), Decimal(0))
    vat = sum((ln["vat_amount"] for ln in lines), Decimal(0))
    return {
        "invoice_number": "22390",
        "issue_datetime": datetime.datetime(2026, 11, 11, 12, 30),
        "payment_label": "نقدي",
        "seller": {"name": "مؤسسة سلل أيوب لتجارة الجملة والتجزئة", "name_en": "Ayoub Establishment",
                   "vat": "314500186200003", "cr": "7037371593", "address": "سكاكا - حي السالم",
                   "address_en": "Sakaka"},
        "customer": {"code": "29717", "name": "شركة النصر العربية للمنتجات البترولية",
                     "vat": "300169865600003", "cr": "4030172496", "address": "الغراء"},
        "lines": lines,
        "totals": {"subtotal": before, "discount_rate": Decimal("0"), "discount": Decimal("0"),
                   "taxable": before, "vat": vat, "total": before + vat},
        "qr_payload": "AQVTZWxsZXICDzMxNDUwMDE4NjIwMDAwMw==",
        "show_stamp": False, "show_unit": True, "show_description": False,
    }


def _phase2_builders(page, monkeypatch):
    out = []
    for k in range(1, _PHASE2_TEMPLATE_COUNT + 1):
        monkeypatch.setattr(saudi_invoice_print, "choose_invoice_template", lambda *a, k=k, **kw: k)
        out.append(page._choose_invoice_builder("x"))
    return out


def _visible_text(html: str) -> str:
    body = re.sub(r"<style.*?</style>|<script.*?</script>|<!--.*?-->", "", html, flags=re.S)
    return re.sub(r"<[^>]+>", " ", body)


# ----------------------------------------------------------------------------
# The QR helpers
# ----------------------------------------------------------------------------
def test_quotation_sentinel_draws_a_blank_image_not_a_qr():
    assert qr_vector_data_uri(QUOTATION_NO_QR) == QUOTATION_BLANK_QR_URI
    assert qr_data_uri(QUOTATION_NO_QR) == QUOTATION_BLANK_QR_URI
    # a normal payload is untouched
    assert qr_vector_data_uri("AQVTZWxsZXI=") != QUOTATION_BLANK_QR_URI


def test_quotation_data_copies_and_relabels():
    data = _data()
    quote = quotation_data(data, " Q-77 ")
    assert quote["invoice_number"] == "Q-77"
    assert quote["qr_payload"] == QUOTATION_NO_QR and quote["is_quotation"] is True
    assert data["invoice_number"] == "22390" and data["qr_payload"] != QUOTATION_NO_QR  # original untouched
    # blank number → keeps the open invoice's number
    assert quotation_data(data, "  ")["invoice_number"] == "22390"
    assert _default_pdf_name(quote) == "عرض_سعر_Q-77.pdf"
    assert _default_pdf_name(data) == "فاتورة_22390.pdf"


# ----------------------------------------------------------------------------
# The wording rewrite
# ----------------------------------------------------------------------------
def test_wording_is_rewritten_in_text_only():
    html = (
        "<html><head><style>.invoice-no{color:red} /* فاتورة */</style></head><body>"
        '<div class="invoice-title" title="Tax Invoice">فاتورة ضريبية</div><div>TAX INVOICE</div>'
        "<span>رقم الفاتورة</span><span>Invoice No.</span><span>تاريخ الفاتورة</span>"
        "<span>Invoice Date</span><span>فـاتـورة ضـريـبـيـة</span><span>فاتورة من</span>"
        "<span>فاتورة ضريبية صادرة وفق أحكام ضريبة القيمة المضافة في المملكة العربية السعودية</span>"
        "<span>رمز الاستجابة السريعة</span><span>INVoiCe NO:</span><span>إجمالي الفاتورة</span>"
        "</body></html>"
    )
    out = to_quotation_html(html)
    text = _visible_text(out)
    assert "فاتور" not in text and not re.search(r"(?i)\binvoice\b", text)
    for want in ("عرض سعر", "QUOTATION", "رقم العرض", "Quotation No.", "تاريخ العرض", "Quotation Date",
                 "إجمالي العرض", "Quotation NO:"):
        assert want in text, want
    assert "صادرة وفق" not in text and "الاستجابة" not in text
    # attributes and CSS are never touched
    assert 'class="invoice-title"' in out and 'title="Tax Invoice"' in out
    assert ".invoice-no{color:red} /* فاتورة */" in out


def test_footer_sentence_is_removed_entirely():
    out = to_quotation_html(
        "<body><span>فاتورة ضريبية صادرة وفق أحكام ضريبة القيمة المضافة في المملكة العربية السعودية</span></body>"
    )
    assert "<span></span>" in out


# ----------------------------------------------------------------------------
# Every Phase-2 template
# ----------------------------------------------------------------------------
def test_every_phase2_template_prints_a_quote_without_qr(page, monkeypatch):
    data = _data()
    real_qr = qr_vector_data_uri(data["qr_payload"])
    quote = quotation_data(data, "Q-1234")
    builders = _phase2_builders(page, monkeypatch)
    assert len(builders) == _PHASE2_TEMPLATE_COUNT
    for k, builder in enumerate(builders, start=1):
        html = quotation_builder(builder)(dict(quote))
        name = builder.__name__
        assert real_qr not in html, (k, name)
        assert QUOTATION_BLANK_QR_URI in html or 'alt="QR"' not in html, (k, name)
        assert "Q-1234" in html, (k, name)
        text = _visible_text(html)
        assert "فاتور" not in text, (k, name)
        assert "صادرة وفق" not in text, (k, name)
        assert not re.search(r"(?i)\binvoice\b", text), (k, name)


def test_invoice_printing_is_unchanged(page, monkeypatch):
    """The plain invoice path never sees the quotation layer."""
    data = _data()
    real_qr = qr_vector_data_uri(data["qr_payload"])
    monkeypatch.setattr(saudi_invoice_print, "choose_invoice_template", lambda *a, **kw: 8)
    html = page._choose_invoice_builder("x")(dict(data))
    assert real_qr in html and "فاتورة ضريبية" in html and QUOTATION_BLANK_QR_URI not in html


def test_quotation_button_is_in_the_print_window(page):
    labels = [text for text, *_rest in page.print_menu_actions()]
    assert labels[-1] == "عرض سعر"
    assert dict((t, a) for t, _i, _c, a in page.print_menu_actions())["عرض سعر"] == page.on_quotation
