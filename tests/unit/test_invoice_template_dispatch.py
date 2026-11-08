"""Every template-picker choice must reach *its own* builder.

This mapping broke silently once already: ``on_preview`` and ``on_export_pdf``
each open-coded ``build_invoice_html if choice == 1 else build_invoice_html_v2``,
so picking النموذج الثالث quietly printed النموذج الثاني. The picker looked fine
and nothing failed — the wrong layout simply came out. The dispatch now lives in
one place (:meth:`SaudiSalesInvoicePage._choose_invoice_builder`); this pins it.

The picker dialog is patched out, so no window opens and the tests stay headless.
"""

from __future__ import annotations

import os
from decimal import Decimal

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtWidgets import QApplication

from app.services.saudi_sales_invoice_service import SaudiSalesInvoiceService
from app.ui.screens import saudi_invoice_print
from app.ui.screens.saudi_invoice_print import (
    _DEFAULT_TEMPLATE_OPTIONS,
    build_invoice_html,
)
from app.ui.screens.saudi_invoice_print_v2 import build_invoice_html_v2
from app.ui.screens.saudi_invoice_print_v3 import build_invoice_html_v3
from app.ui.screens.saudi_invoice_print_v4 import build_invoice_html_v4
from app.ui.screens.saudi_invoice_print_v5 import build_invoice_html_v5
from app.ui.screens.saudi_invoice_print_v6 import build_invoice_html_v6
from app.ui.screens.saudi_invoice_print_v7 import build_invoice_html_v7
from app.ui.screens.saudi_invoice_print_v8 import build_invoice_html_v8
from app.ui.screens.saudi_invoice_print_v22 import build_invoice_html_v22
from app.ui.screens.saudi_invoice_print_v23 import build_invoice_html_v23
from app.ui.screens.saudi_invoice_print_v24 import build_invoice_html_v24
from app.ui.screens.saudi_invoice_print_v25 import build_invoice_html_v25
from app.ui.screens.saudi_invoice_print_v26 import build_invoice_html_v26
from app.ui.screens.saudi_invoice_print_v27 import build_invoice_html_v27
from app.ui.screens.saudi_invoice_print_v13 import build_invoice_html_v13
from app.ui.screens.saudi_invoice_print_v14 import build_invoice_html_v14
from app.ui.screens.saudi_invoice_print_v28 import build_invoice_html_v28
from app.ui.screens.saudi_invoice_print_v29 import build_invoice_html_v29
from app.ui.screens.saudi_invoice_print_v30 import build_invoice_html_v30
from app.ui.screens.saudi_invoice_print_v31 import build_invoice_html_v31
from app.ui.screens.saudi_invoice_print_v32 import build_invoice_html_v32
from app.ui.screens.saudi_invoice_print_v33 import build_invoice_html_v33
from app.ui.screens.saudi_invoice_print_v34 import build_invoice_html_v34
from app.ui.screens.saudi_invoice_print_v35 import build_invoice_html_v35
from app.ui.screens.saudi_invoice_print_v36 import build_invoice_html_v36
from app.ui.screens.saudi_invoice_print_v37 import build_invoice_html_v37
from app.ui.screens.saudi_invoice_print_v38 import build_invoice_html_v38
from app.ui.screens.saudi_invoice_print_v39 import build_invoice_html_v39
from app.ui.screens.saudi_invoice_print_v9 import build_invoice_html_v9
from app.ui.screens.saudi_invoice_print_v10 import build_invoice_html_v10
from app.ui.screens.saudi_invoice_print_v11 import build_invoice_html_v11
from app.ui.screens.saudi_invoice_print_v40 import build_invoice_html_v40
from app.ui.screens.saudi_invoice_print_v41 import build_invoice_html_v41
from app.ui.screens.saudi_invoice_print_v42 import build_invoice_html_v42
from app.ui.screens.saudi_invoice_print_v43 import build_invoice_html_v43
from app.ui.screens.saudi_invoice_print_v44 import build_invoice_html_v44
from app.ui.screens.saudi_invoice_print_phase1 import (
    build_phase1_design1_phase2,
    build_phase1_design2_phase2,
    build_phase1_design3_phase2,
    build_phase1_model15_phase2,
    build_phase1_model16_phase2,
    build_phase1_model17_phase2,
)
from app.ui.screens.saudi_sales_invoice_page import SaudiSalesInvoicePage

from tests.unit.test_saudi_sales_invoice_page import FakeRepo

_EXPECTED = {
    1: build_invoice_html,
    2: build_invoice_html_v2,
    3: build_invoice_html_v3,
    4: build_invoice_html_v4,
    5: build_invoice_html_v5,
    6: build_invoice_html_v6,
    7: build_invoice_html_v7,
    8: build_invoice_html_v8,
}

# Phase-2 picker tail after النماذج الأول→الثامن (user requests, 2026-09-16):
# 9‑11 = the three native مرحلة-أولى designs re-QR'd for Phase-2; 12‑13 = copies of
# مرحلة أولى «النموذج الخامس عشر/السابع عشر».
# المتكاملة/الإسناد الماسي/اقاسيم/الخطوط السعودية were hidden from THIS picker, and
# مواسم الفاكهة + the v15–v21 replicas (دروب الاتحاد…نوافذ) too (user 2026-10-17).
# المتكاملة/الإسناد الماسي/اقاسيم came back at the end on 2026-10-29.
_PHASE2_EXTRA_OPTIONS = (
    "النموذج التاسع",
    "النموذج العاشر",
    "النموذج الحادي عشر",
    "النموذج الثاني عشر",
    "النموذج الثالث عشر",
    "النموذج الرابع عشر",
    "النموذج الخامس عشر",
    "النموذج السادس عشر",
    "النموذج السابع عشر",
    "النموذج الثامن عشر",
    "النموذج التاسع عشر",
    "النموذج العشرون",
    "نهلة الخليج",
    "النموذج الثاني والعشرون",
    "موسم الفاكهة",
    "أفنان جيزان",
    "بنشر",
    "ثمار اليرموك",
    # the six Access-invoice replicas, named after the user's PDF files (2026-10-23)
    "شيم5",
    "غيوم",
    "شراكة المستقبل3",
    "جود اكسسوار",
    "جود اقمشة",
    "ركن نصر",
    "تموينات",  # «تموينات مناير المهد» replica, added 2026-10-24
    "الفتج2",  # «مؤسسة فؤاد صالح» Access replica, added 2026-10-25
    # المتكاملة/الإسناد الماسي/اقاسيم re-shown at the end (user 2026-10-29)
    "المتكاملة",
    "الإسناد الماسي",
    "اقاسيم",
    "نموذج الذهب",  # gold invoice replica (v40), added 2026-10-30
    "متكاملة جديد",  # Odoo «Oil Integrated Industrial Company» replica (v41), added 2026-11-03
    "الجهني",  # ActiveReports «شركة المحرك المتميز» replica (v42), added 2026-11-04
    "البساتين",  # «المتكامل» «مؤسسه بيت البساتين» replica (v43), added 2026-11-08
    "فاكهة الصيف",  # Odoo «شركة فاكهة الصيف للتجارة» replica (v44), added 2026-11-08
)

_PHASE2_EXTRA_BUILDERS = {
    9: build_phase1_design1_phase2,
    10: build_phase1_design2_phase2,
    11: build_phase1_design3_phase2,
    12: build_phase1_model15_phase2,
    13: build_phase1_model16_phase2,
    14: build_phase1_model17_phase2,
    15: build_invoice_html_v22,
    16: build_invoice_html_v23,
    17: build_invoice_html_v24,
    18: build_invoice_html_v25,
    19: build_invoice_html_v26,
    20: build_invoice_html_v27,
    21: build_invoice_html_v14,  # «نهلة الخليج», re-shown 2026-10-20
    22: build_invoice_html_v28,  # «زيادة البركة» replica, added 2026-10-20
    23: build_invoice_html_v13,  # «موسم الفاكهة», re-shown 2026-10-21
    24: build_invoice_html_v29,  # «أفنان جيزان» replica, added 2026-10-21
    25: build_invoice_html_v30,  # «بنشر» replica, added 2026-10-22
    26: build_invoice_html_v31,  # «ثمار اليرموك» replica, added 2026-10-22
    27: build_invoice_html_v32,  # «شيم5» replica, added 2026-10-23
    28: build_invoice_html_v33,  # «غيوم» replica, added 2026-10-23
    29: build_invoice_html_v34,  # «شراكة المستقبل3» replica, added 2026-10-23
    30: build_invoice_html_v35,  # «جود اكسسوار» replica, added 2026-10-23
    31: build_invoice_html_v36,  # «جود اقمشة» replica, added 2026-10-23
    32: build_invoice_html_v37,  # «ركن نصر» replica, added 2026-10-23
    33: build_invoice_html_v38,  # «تموينات» replica, added 2026-10-24
    34: build_invoice_html_v39,  # «الفتج2» replica, added 2026-10-25
    35: build_invoice_html_v9,  # «المتكاملة», re-shown 2026-10-29
    36: build_invoice_html_v10,  # «الإسناد الماسي», re-shown 2026-10-29
    37: build_invoice_html_v11,  # «اقاسيم», re-shown 2026-10-29
    38: build_invoice_html_v40,  # «نموذج الذهب», added 2026-10-30
    39: build_invoice_html_v41,  # «متكاملة جديد», added 2026-11-03
    40: build_invoice_html_v42,  # «الجهني», added 2026-11-04
    41: build_invoice_html_v43,  # «البساتين», added 2026-11-08
    42: build_invoice_html_v44,  # «فاكهة الصيف», added 2026-11-08
}

# Hidden from BOTH pickers (Phase-2 and «مرحلة أولى») on 2026-10-17 —
# الخطوط السعودية/نموذج أطياف were only in «مرحلة أولى» and are hidden there too.
# (نموذج أطياف came back on 2026-10-20 under the name «نهلة الخليج», in both;
# مواسم الفاكهة came back on 2026-10-21 as «موسم الفاكهة», in both.)
_HIDDEN_REPLICAS = (
    "دروب الاتحاد",
    "إنتار الغربيا",
    "موضي عقيل",
    "ميج السعودية",
    "الامل الناجح",
    "قصر نصار",
    "نوافذ",
    "الخطوط السعودية",
    "نموذج أطياف",
)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def page(qapp):
    return SaudiSalesInvoicePage(service=SaudiSalesInvoiceService(repository=FakeRepo()))


def test_every_option_has_a_builder():
    """A new option in the picker without a builder falls back to النموذج الأول."""
    assert len(_DEFAULT_TEMPLATE_OPTIONS) == len(_EXPECTED)


@pytest.mark.parametrize("choice", sorted(_EXPECTED))
def test_choice_reaches_its_own_builder(page, monkeypatch, choice):
    monkeypatch.setattr(
        "app.ui.screens.saudi_invoice_print.choose_invoice_template",
        lambda *a, **k: choice,
    )
    assert page._choose_invoice_builder("المعاينة") is _EXPECTED[choice]


@pytest.mark.parametrize("choice", sorted(_PHASE2_EXTRA_BUILDERS))
def test_phase2_extra_choice_reaches_its_own_builder(page, monkeypatch, choice):
    """Each Phase-2 tail option (9‑14) must reach its own builder, never fall back."""
    monkeypatch.setattr(
        "app.ui.screens.saudi_invoice_print.choose_invoice_template",
        lambda *a, **k: choice,
    )
    assert page._choose_invoice_builder("المعاينة") is _PHASE2_EXTRA_BUILDERS[choice]


def test_phase2_picker_offers_exactly_the_expected_options(page, monkeypatch):
    """The Phase-2 picker = النماذج الأول→الثامن + the six-option tail, nothing else.

    Pins that الخطوط السعودية and the v15–v21 replicas stay hidden here and that
    «اقاسيم» (re-shown 2026-10-29) is the last option."""
    captured = {}

    def capture_options(_parent, _label, options, **_kwargs):
        captured["options"] = tuple(options)
        return None

    monkeypatch.setattr(
        "app.ui.screens.saudi_invoice_print.choose_invoice_template", capture_options
    )

    assert page._choose_invoice_builder("المعاينة") is None
    assert captured["options"] == tuple(_DEFAULT_TEMPLATE_OPTIONS) + _PHASE2_EXTRA_OPTIONS
    assert len(captured["options"]) == len(_EXPECTED) + len(_PHASE2_EXTRA_BUILDERS)
    for hidden in _HIDDEN_REPLICAS:
        assert hidden not in captured["options"]
    assert captured["options"][-1] == "فاكهة الصيف"




def test_cancelling_the_picker_builds_nothing(page, monkeypatch):
    monkeypatch.setattr(
        "app.ui.screens.saudi_invoice_print.choose_invoice_template",
        lambda *a, **k: None,
    )
    assert page._choose_invoice_builder("المعاينة") is None


# ======================================================================
# Receipt voucher (سند قبض) — printed from two different screens
# ======================================================================
from app.ui.screens.saudi_receipt_voucher_print import (  # noqa: E402
    VOUCHER_TEMPLATE_OPTIONS,
    build_receipt_voucher_html,
    build_receipt_voucher_html_v2,
    build_receipt_voucher_html_v3,
    build_receipt_voucher_html_v4,
    build_receipt_voucher_html_v5,
    build_receipt_voucher_html_v6,
    build_receipt_voucher_html_v7,
    build_receipt_voucher_html_v8,
    build_receipt_voucher_html_v9,
    choose_voucher_builder,
)
from app.ui.screens.saudi_receipt_voucher_print_v10 import build_receipt_voucher_html_v10  # noqa: E402
from app.ui.screens.saudi_receipt_voucher_print_v11 import build_receipt_voucher_html_v11  # noqa: E402
from app.ui.screens.saudi_receipt_voucher_print_v12 import build_receipt_voucher_html_v12  # noqa: E402
from app.ui.screens.saudi_receipt_voucher_print_v13 import build_receipt_voucher_html_v13  # noqa: E402
from app.ui.screens.saudi_receipt_voucher_print_v14 import build_receipt_voucher_html_v14  # noqa: E402
from app.ui.screens.saudi_receipt_voucher_print_v15 import build_receipt_voucher_html_v15  # noqa: E402
from app.ui.screens.saudi_receipt_voucher_print_gallery import (  # noqa: E402
    GALLERY_VOUCHER_TEMPLATES,
    build_receipt_voucher_html_bronze,
    build_receipt_voucher_html_panel,
    build_receipt_voucher_html_slant,
    build_receipt_voucher_html_slip,
    build_receipt_voucher_html_swiss,
    build_receipt_voucher_html_tiles,
    build_receipt_voucher_html_tinted,
    build_receipt_voucher_html_wave,
)
from app.ui.screens.saudi_voucher_print_phase1 import (  # noqa: E402
    build_phase1_voucher_html,
    build_phase1_voucher_html_v2,
    build_phase1_voucher_html_v4,
)

_VOUCHER_EXPECTED = {
    1: build_receipt_voucher_html,
    2: build_receipt_voucher_html_v2,
    3: build_receipt_voucher_html_v3,
    4: build_receipt_voucher_html_v4,
    5: build_receipt_voucher_html_v5,
    6: build_receipt_voucher_html_v6,
    7: build_receipt_voucher_html_v7,
    8: build_receipt_voucher_html_v8,
    9: build_receipt_voucher_html_v9,
    # النماذج العاشر/الحادي عشر/الثاني عشر = Phase-1 layouts reused in Phase-2.
    10: build_phase1_voucher_html,
    11: build_phase1_voucher_html_v2,
    12: build_phase1_voucher_html_v4,
    13: build_receipt_voucher_html_v10,  # «سند عقيل»
    14: build_receipt_voucher_html_v11,  # «سند الامل»
    15: build_receipt_voucher_html_v12,  # «سند القصر»
    # 16–23: the eight 2026-10-20 gallery picks.
    16: build_receipt_voucher_html_slant,
    17: build_receipt_voucher_html_panel,
    18: build_receipt_voucher_html_wave,
    19: build_receipt_voucher_html_tiles,
    20: build_receipt_voucher_html_bronze,
    21: build_receipt_voucher_html_tinted,
    22: build_receipt_voucher_html_slip,
    23: build_receipt_voucher_html_swiss,
    24: build_receipt_voucher_html_v13,  # «سند النخبة»
    25: build_receipt_voucher_html_v14,  # «سند الذهب»
    26: build_receipt_voucher_html_v15,  # «سند المتكاملة»
}


def test_every_voucher_option_has_a_builder():
    assert len(VOUCHER_TEMPLATE_OPTIONS) == len(_VOUCHER_EXPECTED)


@pytest.mark.parametrize("choice", sorted(_VOUCHER_EXPECTED))
def test_voucher_choice_reaches_its_own_builder(qapp, monkeypatch, choice):
    monkeypatch.setattr(
        "app.ui.screens.saudi_invoice_print.choose_invoice_template",
        lambda *a, **k: choice,
    )
    assert choose_voucher_builder(None) is _VOUCHER_EXPECTED[choice]


def test_cancelling_the_voucher_picker_builds_nothing(qapp, monkeypatch):
    monkeypatch.setattr(
        "app.ui.screens.saudi_invoice_print.choose_invoice_template",
        lambda *a, **k: None,
    )
    assert choose_voucher_builder(None) is None


# ======================================================================
# Phase-1 «مرحلة أولى» rosters (فواتير + سندات) — النموذج الأول → السادس
# ======================================================================
from app.ui.screens.saudi_invoice_print_phase1 import (  # noqa: E402
    PHASE1_TEMPLATE_OPTIONS,
    _PHASE1_BUILDERS,
    build_phase1_invoice_html,
    build_phase1_invoice_html_v2,
    build_phase1_invoice_html_v3,
    build_phase1_invoice_html_v7,
    build_phase1_p2_model1,
    build_phase1_p2_model6,
    phase1_builder_for,
)
from app.ui.screens.saudi_voucher_print_phase1 import (  # noqa: E402
    PHASE1_VOUCHER_TEMPLATE_OPTIONS,
    _PHASE1_VOUCHER_BUILDERS,
    build_phase1_voucher_html_v6,
    phase1_voucher_builder_for,
)


def test_phase1_rosters_are_complete():
    """Every «مرحلة أولى» picker label (invoice + voucher) must have a builder, so a
    new option can never silently fall through to «قيد الإنشاء». The invoice roster
    now mirrors the first 11 Phase-2 templates (المتكاملة/الإسناد الماسي/اقاسيم
    hidden per user request)."""
    assert len(PHASE1_TEMPLATE_OPTIONS) == len(_PHASE1_BUILDERS) == 42
    for hidden in _HIDDEN_REPLICAS:
        assert hidden not in PHASE1_TEMPLATE_OPTIONS
    assert len(PHASE1_VOUCHER_TEMPLATE_OPTIONS) == len(_PHASE1_VOUCHER_BUILDERS) == 23


def test_phase1_voucher_7to9_reuse_phase2_designs():
    """«سندات» مرحلة أولى now also offers Phase-2's النموذج السابع/الثامن/التاسع, as-is
    (vouchers carry no QR/phase distinction), appended after the six native ones."""
    from app.ui.screens.saudi_receipt_voucher_print import (
        build_receipt_voucher_html_v7,
        build_receipt_voucher_html_v8,
        build_receipt_voucher_html_v9,
    )

    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[6:9] == (
        "النموذج السابع",
        "النموذج الثامن",
        "النموذج التاسع",
    )
    assert phase1_voucher_builder_for(7) is build_receipt_voucher_html_v7
    assert phase1_voucher_builder_for(8) is build_receipt_voucher_html_v8
    assert phase1_voucher_builder_for(9) is build_receipt_voucher_html_v9


def test_phase1_invoice_roster_mirrors_phase2(page, monkeypatch):
    """The Phase-1 invoice picker's first 11 labels mirror the Phase-2 picker, in
    the same order; three Phase-1-only designs follow as extra options 12–14
    (المتكاملة/الإسناد الماسي/اقاسيم hidden per user request)."""
    phase2 = tuple(_DEFAULT_TEMPLATE_OPTIONS) + (
        "النموذج التاسع",
        "النموذج العاشر",
        "النموذج الحادي عشر",
    )
    assert PHASE1_TEMPLATE_OPTIONS[:11] == phase2
    assert PHASE1_TEMPLATE_OPTIONS[11:] == (
        "النموذج الثاني عشر",
        "النموذج الثالث عشر",
        "النموذج الرابع عشر",
        "النموذج الخامس عشر",
        "النموذج السادس عشر",
        "النموذج السابع عشر",
        "النموذج الثامن عشر",
        "النموذج التاسع عشر",
        "النموذج العشرون",
        "نهلة الخليج",
        "النموذج الثاني والعشرون",
        "موسم الفاكهة",
        "أفنان جيزان",
        "بنشر",
        "ثمار اليرموك",
        # the six Access-invoice replicas, named after the user's PDF files (2026-10-23)
        "شيم5",
        "غيوم",
        "شراكة المستقبل3",
        "جود اكسسوار",
        "جود اقمشة",
        "ركن نصر",
        "تموينات",
        "الفتج2",
        "المتكاملة",
        "الإسناد الماسي",
        "اقاسيم",
        "نموذج الذهب",
        "متكاملة جديد",
        "الجهني",
        "البساتين",
        "فاكهة الصيف",
    )


def test_phase1_extra_designs_13to15_are_native_phase1(page):
    """النموذج الخامس عشر/السادس عشر/السابع عشر are the restored Phase-1-only designs
    (build_phase1_invoice_html_v4/_v5/_v6), reached from the Phase-1 picker."""
    from app.ui.screens.saudi_invoice_print_phase1 import (
        build_phase1_invoice_html_v4,
        build_phase1_invoice_html_v5,
        build_phase1_invoice_html_v6,
    )

    assert phase1_builder_for(12) is build_phase1_invoice_html_v4
    assert phase1_builder_for(13) is build_phase1_invoice_html_v5
    assert phase1_builder_for(14) is build_phase1_invoice_html_v6




















def test_phase1_first_template_is_phase2_v1_with_a_phase1_qr():
    """«النموذج الأول» of مرحلة أولى is Phase-2's النموذج الأول (build_invoice_html)
    re-QR'd — it must reach its own wrapper, never the Phase-2 builder directly."""
    from app.ui.screens import saudi_invoice_print

    assert PHASE1_TEMPLATE_OPTIONS[0] == "النموذج الأول"
    assert phase1_builder_for(1) is build_phase1_p2_model1
    assert build_phase1_p2_model1 is not saudi_invoice_print.build_invoice_html


def test_phase1_sixth_template_is_phase2_v6_with_a_phase1_qr():
    """Under the full mirror, النموذج السادس is Phase-2's v6 (not the old Phase-1
    design) re-QR'd; the voucher sixth is unchanged."""
    assert PHASE1_TEMPLATE_OPTIONS[5] == "النموذج السادس"
    assert phase1_builder_for(6) is build_phase1_p2_model6
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[5] == "النموذج السادس"
    assert phase1_voucher_builder_for(6) is build_phase1_voucher_html_v6


def test_phase1_eighth_template_is_phase2_v8_with_a_phase1_qr():
    """«النموذج الثامن» of مرحلة أولى is Phase-2's النموذج الثامن re-QR'd.

    It must reach its own wrapper — never ``build_invoice_html_v8`` directly —
    because the wrapper is what replaces the signed tags 1–9 payload with the
    Phase-1 tags 1–5 code before the layout reads it.
    """
    from app.ui.screens import saudi_invoice_print_v8

    assert PHASE1_TEMPLATE_OPTIONS[7] == "النموذج الثامن"
    assert phase1_builder_for(8) is build_phase1_invoice_html_v7
    assert build_phase1_invoice_html_v7 is not saudi_invoice_print_v8.build_invoice_html_v8


def test_phase1_ninth_to_eleventh_are_native_phase1_designs():
    """النموذج التاسع/العاشر/الحادي عشر of مرحلة أولى are the three native Phase-1
    designs (build_phase1_invoice_html/_v2/_v3), matching Phase-2's positions 9–11."""
    assert PHASE1_TEMPLATE_OPTIONS[8] == "النموذج التاسع"
    assert phase1_builder_for(9) is build_phase1_invoice_html
    assert phase1_builder_for(10) is build_phase1_invoice_html_v2
    assert phase1_builder_for(11) is build_phase1_invoice_html_v3


def test_phase1_seventh_template_never_prints_the_signed_qr(monkeypatch):
    """The Phase-2 signed payload must not survive into the Phase-1 sheet."""
    from app.ui.screens import saudi_invoice_print_phase1 as phase1

    seen: dict[str, object] = {}
    monkeypatch.setattr(
        phase1, "build_invoice_html_v8", lambda data: seen.update(data) or ""
    )
    monkeypatch.setattr(phase1, "_phase1_qr_payload", lambda data: "TAGS-1-5")

    phase1.build_phase1_invoice_html_v7({"qr_payload": "SIGNED-TAGS-1-9", "seller": {}})
    assert seen["qr_payload"] == "TAGS-1-5"


def test_both_voucher_screens_share_one_dispatch():
    """Neither screen may re-open-code the option list or the builder map.

    They each used to carry their own copy, so a template added to one screen was
    silently missing from the other. Both must go through choose_voucher_builder.
    """
    import inspect

    from app.ui.screens import receipt_vouchers_screen, saudi_sales_invoice_page

    for module in (receipt_vouchers_screen, saudi_sales_invoice_page):
        src = inspect.getsource(module)
        assert "choose_voucher_builder" in src, f"{module.__name__} bypasses the shared dispatch"
        assert "build_receipt_voucher_html_v2" not in src, (
            f"{module.__name__} open-codes a voucher builder map again"
        )


def test_aqeel_voucher_in_both_pickers():
    """«سند عقيل» is the last option of BOTH voucher pickers and reaches the
    same builder (vouchers carry no QR, so Phase-1 needs no wrapper)."""
    assert VOUCHER_TEMPLATE_OPTIONS[12] == "سند عقيل"
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[9] == "سند عقيل"
    assert phase1_voucher_builder_for(10) is build_receipt_voucher_html_v10


def test_amal_voucher_in_both_pickers():
    """«سند الامل» is the last option of BOTH voucher pickers, same builder."""
    assert VOUCHER_TEMPLATE_OPTIONS[13] == "سند الامل"
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[10] == "سند الامل"
    assert phase1_voucher_builder_for(11) is build_receipt_voucher_html_v11


def test_qasr_voucher_in_both_pickers():
    """«سند القصر» is in BOTH voucher pickers, same builder."""
    assert VOUCHER_TEMPLATE_OPTIONS[14] == "سند القصر"
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[11] == "سند القصر"
    assert phase1_voucher_builder_for(12) is build_receipt_voucher_html_v12


def test_nokhba_voucher_is_in_both_pickers():
    """«سند النخبة» is in BOTH voucher pickers, same builder."""
    assert VOUCHER_TEMPLATE_OPTIONS[23] == "سند النخبة"
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[20] == "سند النخبة"
    assert phase1_voucher_builder_for(21) is build_receipt_voucher_html_v13


def test_gold_voucher_is_in_both_pickers():
    """«سند الذهب» (2026-10-30) is in BOTH voucher pickers, same builder."""
    assert VOUCHER_TEMPLATE_OPTIONS[24] == "سند الذهب"
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[21] == "سند الذهب"
    assert phase1_voucher_builder_for(22) is build_receipt_voucher_html_v14


def test_mutakamila_voucher_closes_both_pickers():
    """«سند المتكاملة» (2026-11-03) is the last option of BOTH voucher pickers, same builder."""
    assert VOUCHER_TEMPLATE_OPTIONS[-1] == "سند المتكاملة"
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[-1] == "سند المتكاملة"
    assert len(VOUCHER_TEMPLATE_OPTIONS) == 26
    assert phase1_voucher_builder_for(23) is build_receipt_voucher_html_v15


def test_gallery_vouchers_follow_qasr_in_both_pickers():
    """The eight 2026-10-20 gallery picks follow «سند القصر» in BOTH voucher
    pickers, in the gallery roster's order, each label reaching the same builder."""
    labels = tuple(label for label, _builder in GALLERY_VOUCHER_TEMPLATES)
    assert len(labels) == 8
    assert VOUCHER_TEMPLATE_OPTIONS[15:23] == labels
    assert PHASE1_VOUCHER_TEMPLATE_OPTIONS[12:20] == labels
    for i, (_label, builder) in enumerate(GALLERY_VOUCHER_TEMPLATES):
        assert phase1_voucher_builder_for(13 + i) is builder
        assert _VOUCHER_EXPECTED[16 + i] is builder


_GALLERY_DATA = {
    "number": "172", "amount": "12486.75", "received_from": "شركة النقيب للإنارة الحديثة",
    "reference": "877", "purpose": "دفعة من قيمة فاتورة المبيعات رقم 877",
    "seller": {"name": "شركة زيادة البركة التجارية", "cr": "7009631370", "vat": "311369317100003",
               "address": "جدة - العزيزية"},
}


@pytest.mark.parametrize("label, builder", GALLERY_VOUCHER_TEMPLATES)
def test_gallery_voucher_prints_every_requested_field(label, builder):
    """Seller + logo slot on top; customer, amount (figures + words in riyals and
    halalas), the sales invoice number and the purpose; the signature line."""
    import datetime

    import re

    html = builder({**_GALLERY_DATA, "issue_date": datetime.date(2026, 10, 20)})
    # Read it as printed text: «سند<br>قبض» and the one-digit-per-box slip.
    html = re.sub(r"<[^>]+>", "", html.replace("<br>", " "))
    for needle in ("شركة زيادة البركة التجارية", "7009631370", "311369317100003",
                   "سند قبض", "172", "20/10/2026", "شركة النقيب للإنارة الحديثة",
                   "ريالاً سعودياً", "هللة", "877", "دفعة من قيمة فاتورة المبيعات", "التوقيع"):
        assert needle in html, (label, needle)
    assert "12,486.75" in html or "12486.75" in html, label


@pytest.mark.parametrize("label, builder", GALLERY_VOUCHER_TEMPLATES)
def test_gallery_voucher_logo_only_when_the_company_has_one(label, builder):
    """No logo → no «الشعار» placeholder box at all; a stored logo → its <img>."""
    bare = builder(_GALLERY_DATA)
    assert "الشعار" not in bare and 'alt="logo"' not in bare, label
    seller = {**_GALLERY_DATA["seller"], "logo": b"\x89PNG-test", "logo_mime": "image/png"}
    with_logo = builder({**_GALLERY_DATA, "seller": seller})
    assert 'alt="logo"' in with_logo and "data:image/png;base64," in with_logo, label


@pytest.mark.parametrize("label, builder", GALLERY_VOUCHER_TEMPLATES)
def test_gallery_voucher_without_invoice_number_prints_a_dash(label, builder):
    """The vouchers screen passes no ``reference``: رقم فاتورة البيع shows «—»."""
    data = {k: v for k, v in _GALLERY_DATA.items() if k != "reference"}
    data["purpose"] = ""
    assert "—" in builder(data), label


@pytest.mark.parametrize("payment, ticked", [("نقدي", "cash"), ("شيك", "cheque"), ("تحويل", "transfer"), ("", None)])
def test_qasr_voucher_prints_live_data_and_ticks_the_method(payment, ticked):
    import datetime
    from decimal import Decimal

    html = build_receipt_voucher_html_v12({
        "number": "166", "issue_date": datetime.date(2026, 2, 3), "amount": Decimal("148000"),
        "received_from": "عميل تجريبي", "payment_type": payment, "purpose": "سداد فاتورة",
        "seller": {"name": "شركة البائع", "address": "الرياض"},
    })
    for needle in ("شركة البائع", "#166", "03/02/2026", "148,000", "عميل تجريبي", "ريال سعودي فقط لا غير",
                   "Received Voucher", "Recevied From Mr.", "Main Treasury", "سداد فاتورة", "أمين الصندوق"):
        assert needle in html, needle
    boxes = {key: f"{arabic}</span><span class=\"cb\">&#10003;" in html
             for key, arabic in (("cash", "نقداً"), ("cheque", "شيك"), ("transfer", "تحويل"))}
    assert boxes == {key: key == ticked for key in boxes}


def test_amal_voucher_prints_live_data():
    import datetime
    from decimal import Decimal

    html = build_receipt_voucher_html_v11({
        "number": "PYT51", "issue_date": datetime.date(2025, 10, 2), "amount": Decimal("27600"),
        "received_from": "عميل تجريبي", "reference": "INV136", "purpose": "دفعت نقدي",
        "seller": {"name": "شركة البائع", "address": "الرياض"},
    })
    for needle in ("سند قبض", "شركة البائع", "مستلم من", "عميل تجريبي", "PYT51", "2025-10-02",
                   "النقدية في الخزينة", "27,600.00", "INV136", "فاتورة مبيعات", "الوصف", "دفعت نقدي"):
        assert needle in html, needle


def test_aqeel_voucher_prints_live_data():
    import datetime
    from decimal import Decimal

    html = build_receipt_voucher_html_v10({
        "number": "113", "issue_date": datetime.date(2026, 2, 5), "amount": Decimal("105455"),
        "received_from": "عميل تجريبي", "received_from_code": "29673", "payment_type": "",
        "purpose": "سداد فواتير\nINV-0469",
        "seller": {"name": "شركة البائع", "cr": "7013655993", "vat": "310085953300003", "address": "الطائف"},
    })
    for needle in ("عملية دفع عميل", "#113", "2026/2/5", "105,455.00", "#29673</span> - عميل تجريبي",
                   "طريقة الدفع / </span>نقدي", "الخزنة الرئيسية", "سداد فواتير<br>INV-0469",
                   "Register Number : 7013655993", "Tax Number : 310085953300003",
                   "ريال سعودي لا غير.", "Accountant", "Manager"):
        assert needle in html, needle
    assert "فقط" not in html


def test_both_pickers_offer_the_same_names(page, monkeypatch):
    """Phase-2 and «مرحلة أولى» list the same 20 labels in the same order (2026-10-18);
    15‑20 are the new in-house designs (v22…v27); 12‑14 are the Phase-1 designs v4/v5/v6, re-QR'd with the signed tags 1–9 on Phase-2."""
    captured = {}
    monkeypatch.setattr(
        "app.ui.screens.saudi_invoice_print.choose_invoice_template",
        lambda _p, _l, options, **_k: captured.update(options=tuple(options)),
    )
    page._choose_invoice_builder("المعاينة")
    assert captured["options"] == PHASE1_TEMPLATE_OPTIONS
    assert len(PHASE1_TEMPLATE_OPTIONS) == 42


def test_phase2_model13_is_phase1_v5_with_the_signed_qr(monkeypatch):
    from app.ui.screens import saudi_invoice_print_phase1 as phase1

    seen = {}
    monkeypatch.setattr(phase1, "build_phase1_invoice_html_v5", lambda data: seen.update(data) or "")
    phase1.build_phase1_model16_phase2({"qr_payload": "SIGNED"})
    assert seen["use_phase2_qr"] is True


@pytest.mark.parametrize(
    "choice, wrapper_name, raw_name",
    [
        (15, "build_phase1_invoice_cards", "build_invoice_html_v22"),
        (16, "build_phase1_invoice_stripe", "build_invoice_html_v23"),
        (17, "build_phase1_invoice_hero", "build_invoice_html_v24"),
        (18, "build_phase1_invoice_boarding", "build_invoice_html_v25"),
        (19, "build_phase1_invoice_mirror", "build_invoice_html_v26"),
        (20, "build_phase1_invoice_timeline", "build_invoice_html_v27"),
        (21, "build_phase1_invoice_atyaf", "build_invoice_html_v14"),
        (22, "build_phase1_invoice_barakah", "build_invoice_html_v28"),
        (23, "build_phase1_invoice_mawsim", "build_invoice_html_v13"),
        (24, "build_phase1_invoice_afnan", "build_invoice_html_v29"),
        (25, "build_phase1_invoice_banshar", "build_invoice_html_v30"),
        (26, "build_phase1_invoice_yarmouk", "build_invoice_html_v31"),
        (27, "build_phase1_invoice_shiyam", "build_invoice_html_v32"),
        (28, "build_phase1_invoice_ghuyum", "build_invoice_html_v33"),
        (29, "build_phase1_invoice_sharaka", "build_invoice_html_v34"),
        (30, "build_phase1_invoice_jood_acc", "build_invoice_html_v35"),
        (31, "build_phase1_invoice_jood_fab", "build_invoice_html_v36"),
        (32, "build_phase1_invoice_rukn", "build_invoice_html_v37"),
        (33, "build_phase1_invoice_tamwinat", "build_invoice_html_v38"),
        (34, "build_phase1_invoice_fatg", "build_invoice_html_v39"),
        (35, "build_phase1_invoice_mutakamila", "build_invoice_html_v9"),
        (36, "build_phase1_invoice_alesnad", "build_invoice_html_v10"),
        (37, "build_phase1_invoice_aqaseem", "build_invoice_html_v11"),
        (38, "build_phase1_invoice_gold", "build_invoice_html_v40"),
        (39, "build_phase1_invoice_mutakamila_new", "build_invoice_html_v41"),
        (40, "build_phase1_invoice_jehani", "build_invoice_html_v42"),
        (41, "build_phase1_invoice_basateen", "build_invoice_html_v43"),
        (42, "build_phase1_invoice_summer_fruit", "build_invoice_html_v44"),
    ],
)
def test_phase1_new_designs_swap_in_the_phase1_qr(monkeypatch, choice, wrapper_name, raw_name):
    """«مرحلة أولى» 15‑20 reach their own wrappers, which print the tags 1–5 QR
    instead of the Phase-2 signed payload (the only difference between phases)."""
    from app.ui.screens import saudi_invoice_print_phase1 as phase1

    wrapper = getattr(phase1, wrapper_name)
    assert phase1_builder_for(choice) is wrapper
    seen = {}
    monkeypatch.setattr(phase1, raw_name, lambda data: seen.update(data) or "")
    monkeypatch.setattr(phase1, "_phase1_qr_payload", lambda data: "TAGS-1-5")
    wrapper({"qr_payload": "SIGNED-TAGS-1-9", "seller": {}})
    assert seen["qr_payload"] == "TAGS-1-5"


# ======================================================================
# Phase-1 invoices: no logo → no logo spot; invoice number kept left-to-right
# ======================================================================
def _phase1_invoice_data(**over):
    import datetime
    from decimal import Decimal

    data = {
        "invoice_number": "1-S-641",
        "issue_datetime": datetime.datetime(2026, 8, 5, 10, 12),
        "payment_label": "نقدي",
        "seller": {"name": "مؤسسة سيلا العربية للتجارة", "vat": "310775752600003", "cr": "1010667970"},
        "customer": {"name": "شركة تحالف الشرق", "address": "مكه - جبل عمر", "vat": "311409267100003"},
        "lines": [{"name": "سمن نباتي", "qty": Decimal("16"), "price": Decimal("213.05"),
                   "before": Decimal("3408.80"), "vat_amount": Decimal("511.32"), "vat_rate": Decimal("15"),
                   "total": Decimal("3920.12")}],
        "totals": {"subtotal": Decimal("3408.80"), "discount": Decimal("0"), "discount_rate": Decimal("0"),
                   "taxable": Decimal("3408.80"), "vat": Decimal("511.32"), "total": Decimal("3920.12")},
        "show_unit": False, "show_stamp": False, "qr_payload": "AQZzZWxsZXI=",
    }
    data.update(over)
    return data


# «التاسع» … «الثالث عشر» and «التاسع عشر» used to draw a placeholder emblem / «شعار» box.
@pytest.mark.parametrize("choice", [9, 10, 11, 12, 13, 19])
def test_phase1_invoice_without_logo_prints_no_logo_spot(choice):
    bare = phase1_builder_for(choice)(_phase1_invoice_data())
    assert 'alt="logo"' not in bare and "شعار" not in bare, choice
    assert '<path d="M24 4l17 10v20L24 44 7 34V14L24 4z"' not in bare, choice
    assert '<div class="medal">' not in bare, choice
    seller = {**_phase1_invoice_data()["seller"], "logo": b"\x89PNG-test", "logo_mime": "image/png"}
    with_logo = phase1_builder_for(choice)(_phase1_invoice_data(seller=seller))
    assert 'alt="logo"' in with_logo and "data:image/png;base64," in with_logo, choice


def test_isolate_invoice_number_wraps_only_the_html_value():
    from app.ui.screens.saudi_invoice_print_phase1 import isolate_invoice_number

    seen = {}
    data = _phase1_invoice_data()
    isolate_invoice_number(lambda d: seen.update(d) or "")(data)
    assert seen["invoice_number"] == "⁦1-S-641⁩"
    assert data["invoice_number"] == "1-S-641"   # the caller's data (PDF file name) is untouched
    seen.clear()
    isolate_invoice_number(lambda d: seen.update(d) or "")(_phase1_invoice_data(invoice_number=""))
    assert seen["invoice_number"] == ""


def test_phase1_vouchers_without_logo_print_no_logo_placeholder():
    """Every «مرحلة أولى» voucher: no stored logo → no «شعار» slot (user 2026-10-31)."""
    import datetime
    from decimal import Decimal

    data = {"number": "1-S-764", "issue_date": datetime.date(2026, 8, 5), "amount": Decimal("15330.24"),
            "received_from": "شركة تحالف الشرق", "reference": "1-S-641", "purpose": "قيمة فاتورة",
            "payment_type": "نقدي", "seller": {"name": "مؤسسة سيلا", "vat": "310775752600003", "cr": "1010667970"}}
    for choice, label in enumerate(PHASE1_VOUCHER_TEMPLATE_OPTIONS, 1):
        html = phase1_voucher_builder_for(choice)(dict(data))
        assert "شعار" not in html, label
        assert "M24 4l17 10v20L24 44" not in html, label   # the hexagon emblem
        assert '<circle cx="24" cy="20" r="8"/>' not in html, label   # the person mark
