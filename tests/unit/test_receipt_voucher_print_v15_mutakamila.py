"""«سند المتكاملة» (voucher v15) — the Odoo «Payment Receipt» replica."""

import datetime
from decimal import Decimal

from app.ui.screens.saudi_receipt_voucher_print_v15 import build_receipt_voucher_html_v15


def _data(**extra) -> dict:
    data = {
        "number": "1124", "issue_date": datetime.date(2026, 10, 31), "amount": Decimal("21000"),
        "received_from": "شركة كيان لزيوت التشحيم", "purpose": "تحويل بنكي", "payment_type": "تحويل",
        "seller": {"name": "شركة الزيوت المتكاملة الصناعية", "vat": "312070423600003"},
    }
    data.update(extra)
    return data


def test_prints_the_receipt_fields_like_odoo() -> None:
    html = build_receipt_voucher_html_v15(_data())
    for text in ("Payment Receipt:", "1124", "Payment Date: <bdi>10/31/2026</bdi>", "شركة كيان لزيوت التشحيم",
                 "Manual Payment", "21,000.00&nbsp;SR", "Memo: <bdi>تحويل بنكي</bdi>",
                 "Oil Integrated Industrial Company", "312070423600003", "Page 1 / 1"):
        assert text in html, text


def test_table_is_empty_without_a_settled_invoice() -> None:
    html = build_receipt_voucher_html_v15(_data())
    assert "<tbody></tbody>" in html
    assert "Invoice Number" in html


def test_table_lists_the_settled_invoice() -> None:
    html = build_receipt_voucher_html_v15(_data(reference="1001"))
    body = html.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert "1001" in body and "10/31/2026" in body and "21,000.00&nbsp;SR" in body


def test_bundles_its_fonts_and_has_no_qr() -> None:
    html = build_receipt_voucher_html_v15(_data())
    assert "@font-face" in html and "OIIC41" in html
    assert "<svg" not in html and "alt=\"qr" not in html.lower()   # no QR image


def test_stamp_prints_only_when_the_seller_has_one() -> None:
    assert "data-company-stamp" not in build_receipt_voucher_html_v15(_data())
    seller = {"name": "x", "stamp": b"\x89PNG\r\n\x1a\n", "stamp_mime": "image/png"}
    assert "data-company-stamp" in build_receipt_voucher_html_v15(_data(seller=seller))
