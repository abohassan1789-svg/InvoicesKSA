"""Per-install template hiding (``hidden_templates.txt``, user request 2026-11-16).

The limited installer ships ``installer_final/profiles/hidden_templates_21.txt``
next to the exe. With it, every picker (فاتورة مرحلة أولى / ثانية / عرض سعر,
السندات, كشف الحساب, الفاتورة المبسطة) leaves the listed labels out, while the
picked template still reaches its own builder. Without it nothing changes.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtWidgets import QApplication

from app.services.saudi_sales_invoice_service import SaudiSalesInvoiceService
from app.ui.screens import customer_statement_print as csp
from app.ui.screens import template_visibility as tv
from app.ui.screens.saudi_invoice_print_phase1 import PHASE1_TEMPLATE_OPTIONS
from app.ui.screens.saudi_invoice_print_v28 import build_invoice_html_v28
from app.ui.screens.saudi_invoice_print_v27 import build_invoice_html_v27
from app.ui.screens.saudi_receipt_voucher_print import VOUCHER_TEMPLATE_OPTIONS, choose_voucher_builder
from app.ui.screens.saudi_voucher_print_phase1 import PHASE1_VOUCHER_TEMPLATE_OPTIONS
from app.ui.screens.saudi_sales_invoice_page import SaudiSalesInvoicePage

from tests.unit.test_saudi_sales_invoice_page import FakeRepo

PROFILE = Path(__file__).resolve().parents[2] / "installer_final" / "profiles" / "hidden_templates_21.txt"

_SHOWN_INVOICE = tuple(PHASE1_TEMPLATE_OPTIONS[:20]) + ("النموذج الثاني والعشرون",)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def page(qapp):
    return SaudiSalesInvoicePage(service=SaudiSalesInvoiceService(repository=FakeRepo()))


@pytest.fixture()
def limited(monkeypatch):
    """Run as the limited install: the profile file is the hidden list."""
    monkeypatch.setenv(tv.HIDDEN_TEMPLATES_ENV, str(PROFILE))
    tv.hidden_template_labels.cache_clear()
    yield
    tv.hidden_template_labels.cache_clear()


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch):
    monkeypatch.delenv(tv.HIDDEN_TEMPLATES_ENV, raising=False)
    tv.hidden_template_labels.cache_clear()
    yield
    tv.hidden_template_labels.cache_clear()


def _capture(monkeypatch, target, pick=None):
    seen = {}

    def chooser(_parent, _label, options, **_kw):
        seen["options"] = tuple(options)
        return pick(options) if pick else None

    monkeypatch.setattr(target, chooser)
    return seen


def test_parse_ignores_comments_blanks_and_bom():
    assert tv.parse_hidden_templates("﻿# x\n\n  غيوم  \n#بنشر\nالجهني\n") == {"غيوم", "الجهني"}


def test_no_file_hides_nothing(page, monkeypatch):
    assert tv.hidden_template_labels() == frozenset()
    seen = _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template")
    page._choose_invoice_builder("x")
    assert seen["options"] == PHASE1_TEMPLATE_OPTIONS  # all 42


def test_profile_labels_all_exist():
    """Every hidden label is a real picker label (a typo would silently hide nothing)."""
    labels = tv.parse_hidden_templates(PROFILE.read_text(encoding="utf-8"))
    every = set(PHASE1_TEMPLATE_OPTIONS) | set(VOUCHER_TEMPLATE_OPTIONS) | set(PHASE1_VOUCHER_TEMPLATE_OPTIONS) \
        | set(csp.STATEMENT_TEMPLATE_OPTIONS)
    assert labels <= every, labels - every
    assert len(labels) == 24


def test_limited_phase2_and_quotation_picker_shows_the_21(page, monkeypatch, limited):
    seen = _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template")
    page._choose_invoice_builder("x")
    assert seen["options"] == _SHOWN_INVOICE


def test_limited_pick_still_reaches_its_own_builder(page, monkeypatch, limited):
    # 21st shown = «النموذج الثاني والعشرون» (original position 22 → v28)
    _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template", lambda o: 21)
    assert page._choose_invoice_builder("x") is build_invoice_html_v28
    _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template", lambda o: 20)
    assert page._choose_invoice_builder("x") is build_invoice_html_v27


def test_limited_phase1_invoice_picker_shows_the_21(page, monkeypatch, limited):
    seen = _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template")
    monkeypatch.setattr(page.service, "load", lambda _id: {"header": {}, "lines": []})
    page.export_saved_invoice_phase1(1)  # picker cancelled → nothing exported, no window
    assert seen["options"] == _SHOWN_INVOICE


def test_limited_voucher_and_statement_pickers(monkeypatch, limited):
    seen = _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template")
    choose_voucher_builder(None)
    assert "سند الذهب" not in seen["options"] and "سند المتكاملة" not in seen["options"]
    assert len(seen["options"]) == len(VOUCHER_TEMPLATE_OPTIONS) - 2
    seen = _capture(monkeypatch, "app.ui.screens.customer_statement_print.choose_invoice_template")
    csp.choose_statement_builder(None, "x")
    assert seen["options"] == tuple(csp.STATEMENT_TEMPLATE_OPTIONS[:24])


def test_cancel_returns_none(monkeypatch, limited):
    assert tv.choose_visible_template(lambda *a, **k: None, None, "x", PHASE1_TEMPLATE_OPTIONS) is None


# --- «@first N» profile (user request 2026-12-01): only the first 20 of EVERY picker ---

PROFILE_20 = PROFILE.with_name("hidden_templates_20.txt")


@pytest.fixture()
def limited20(monkeypatch):
    monkeypatch.setenv(tv.HIDDEN_TEMPLATES_ENV, str(PROFILE_20))
    tv.hidden_template_labels.cache_clear()
    yield
    tv.hidden_template_labels.cache_clear()


def test_parse_first_limit():
    assert tv.parse_first_limit("# c\n@first 20\nغيوم\n") == 20
    assert tv.parse_first_limit("غيوم\n") is None
    assert tv.parse_hidden_templates("@first 20\nغيوم\n") == {"غيوم"}
    for bad in ("@first", "@first x", "@first 0", "@first 2 3"):
        with pytest.raises(ValueError):
            tv.parse_first_limit(bad)


def test_profile_20_is_first_20_only():
    text = PROFILE_20.read_text(encoding="utf-8")
    assert tv.parse_first_limit(text) == 20
    assert tv.parse_hidden_templates(text) == frozenset()


def test_first20_invoice_pickers(page, monkeypatch, limited20):
    seen = _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template")
    page._choose_invoice_builder("x")  # Phase-2 + «عرض سعر»
    assert seen["options"] == tuple(PHASE1_TEMPLATE_OPTIONS[:20])
    assert seen["options"][-1] == "النموذج العشرون"
    monkeypatch.setattr(page.service, "load", lambda _id: {"header": {}, "lines": []})
    seen = _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template")
    page.export_saved_invoice_phase1(1)  # Phase-1 PDF export
    assert seen["options"] == tuple(PHASE1_TEMPLATE_OPTIONS[:20])
    _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template", lambda o: 20)
    assert page._choose_invoice_builder("x") is build_invoice_html_v27


def test_first20_voucher_and_statement_pickers(monkeypatch, limited20):
    seen = _capture(monkeypatch, "app.ui.screens.saudi_invoice_print.choose_invoice_template")
    choose_voucher_builder(None)
    assert seen["options"] == tuple(VOUCHER_TEMPLATE_OPTIONS[:20])
    assert tv.visible_positions(PHASE1_VOUCHER_TEMPLATE_OPTIONS) == list(range(1, 21))
    seen = _capture(monkeypatch, "app.ui.screens.customer_statement_print.choose_invoice_template")
    csp.choose_statement_builder(None, "x")
    assert seen["options"] == tuple(csp.STATEMENT_TEMPLATE_OPTIONS[:20])
    assert tv.visible_positions(("أ", "ب", "ج")) == [1, 2, 3]  # simplified: shorter list untouched


def test_bad_directive_in_install_file_never_crashes(tmp_path, monkeypatch):
    f = tmp_path / "hidden_templates.txt"
    f.write_text("@first many\nغيوم\n", encoding="utf-8")
    monkeypatch.setenv(tv.HIDDEN_TEMPLATES_ENV, str(f))
    tv.hidden_template_labels.cache_clear()
    assert tv.first_template_limit() is None
    assert tv.hidden_template_labels() == {"غيوم"}
