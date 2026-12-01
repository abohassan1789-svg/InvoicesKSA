"""«عرض سعر» (quotation) — print any Phase-2 invoice template as a price quote.

User request (2026-11-16): a «عرض سعر» button in the «طباعة» window that offers
the SAME Phase-2 invoice templates, and prints the chosen one with only these
differences:

* NO QR code (the code and the captions that explain it are gone);
* «فاتورة ضريبية» / «Tax Invoice» (and every other title wording) →
  «عرض سعر» / «Quotation»;
* «رقم الفاتورة» / «Invoice No.» → «رقم العرض» / «Quotation No.» and
  «تاريخ الفاتورة» / «Invoice Date» → «تاريخ العرض» / «Quotation Date» — in
  whichever language(s) the template prints them;
* the footer sentence «فاتورة ضريبية صادرة وفق أحكام …» is removed entirely.

The quote number defaults to the open invoice's number and can be typed over
before printing. Nothing is saved and nothing is sent to ZATCA.

How it works — ONE layer over all ~40 templates instead of 40 edited files:

1. :func:`quotation_data` copies the print payload, sets the quote number, and
   puts :data:`QUOTATION_NO_QR` in ``qr_payload``. Every template draws its QR
   through ``qr_data_uri`` / ``qr_vector_data_uri``, which then return a blank
   1×1 SVG (:data:`QUOTATION_BLANK_QR_URI`).
2. :func:`to_quotation_html` rewrites the wording in the rendered HTML's TEXT
   nodes only (never tags, attributes, ``<style>`` or ``<script>``); patches the
   two templates whose title is part of an image (:data:`_HTML_RULES`); and adds
   a tiny script that hides the blank QR together with the now-empty frame it
   sat in (:data:`_HIDE_QR_FRAME_JS`), keeping each layout's spacing as-is.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from app.ui.screens.saudi_invoice_print import QUOTATION_BLANK_QR_URI, QUOTATION_NO_QR

QUOTATION_TITLE_AR = "عرض سعر"
QUOTATION_TITLE_EN = "Quotation"

# Whitespace between words as it appears in template text: spaces, newlines,
# &nbsp; (raw or as an entity).
_WS = r"(?:\s|&nbsp;| )+"


def _k(word: str) -> str:
    """Regex for an Arabic word that tolerates kashida (ـ) between its letters
    (some replicas stretch their titles, e.g. «فـاتـورة ضـريـبـيـة»)."""
    return "ـ*".join(re.escape(ch) for ch in word)


# «فاتورة» / «فاتوره».
_FATURA = _k("فاتور") + r"ـ*[ةه]"

# Applied IN ORDER to every text node. Removals first, then the long title
# phrases, then the generic word swaps.
_TEXT_RULES: tuple[tuple["re.Pattern[str]", str], ...] = tuple(
    (re.compile(pattern), repl)
    for pattern, repl in (
        # --- removed: the ZATCA footer sentence and every QR caption ---------
        (_FATURA + _WS + _k("ضريبية") + _WS + r"صادرة" + _WS + r"وفق[^<]*", ""),
        (r"رمز" + _WS + r"ال[اإ]ستجابة(?:" + _WS + r"السريعة)?(?:" + _WS + r"مشفّر[^<]*)?", ""),
        (r"امسح" + _WS + r"الرمز[^<]*", ""),
        (r"This QR code is encoded[^<]*", ""),
        (r"Scan to verify this invoice\.?", ""),
        (r"ZATCA:\s*", ""),
        # --- Arabic titles ---------------------------------------------------
        (_FATURA + _WS + _k("مبيعات") + _WS + _k("ضريبية"), QUOTATION_TITLE_AR),
        (_FATURA + _WS + _k("ضريبية") + r"(?:" + _WS + _k("مبسطة") + r")?", QUOTATION_TITLE_AR),
        (_FATURA + _WS + _k("مبيعات") + r"(?:" + _WS + r"(?:نقدي|نقدية|آجل|آجلة))?", QUOTATION_TITLE_AR),
        # --- Arabic labels -----------------------------------------------------
        (r"تاريخ" + _WS + _FATURA + _WS + r"العميل", "تاريخ العرض"),
        # «فاتورة من / إلى», «مفوترة من / إلى», «فوتر من / إلى» (Bill From / To) → «من / إلى»
        (r"(?<![؀-ۿ])(?:" + _FATURA + r"|مفوتر[ةه]|فوتر)" + _WS + r"(?=(?:من|إلى|الى)\b)", ""),
        (r"ال" + _FATURA, "العرض"),            # رقم/تاريخ/خصم/إجمالي الفاتورة …
        (_FATURA, QUOTATION_TITLE_AR),           # any bare «فاتورة» left
        # --- English -----------------------------------------------------------
        (r"(?i)Simplified\s+Tax\s+Invoice", QUOTATION_TITLE_EN),
        (r"Tax\s+Invoice", QUOTATION_TITLE_EN),
        (r"TAX\s+INVOICE", QUOTATION_TITLE_EN.upper()),
        (r"(?i)tax\s+invoice", QUOTATION_TITLE_EN),
        (r"\bINVOICE\b", QUOTATION_TITLE_EN.upper()),
        (r"\binvoice\b", QUOTATION_TITLE_EN.lower()),
        (r"(?i)\binvoice\b", QUOTATION_TITLE_EN),  # Invoice / odd casing («INVoiCe»)
    )
)

# Per-template rewrites of the raw HTML, for titles that are part of an IMAGE
# (so the text rules cannot reach them). Keyed by builder ``__name__``.
_TITLE_TEXT_BLOCK = (
    '<div style="height:46px; display:flex; flex-direction:column; justify-content:center; '
    'font-family:Arial, Tahoma, sans-serif; color:#111; line-height:1.05; text-align:center;">'
    f'<div style="font-size:21px; font-weight:800;">{QUOTATION_TITLE_AR}</div>'
    f'<div style="font-size:15px; font-weight:800; letter-spacing:.5px;">{QUOTATION_TITLE_EN.upper()}</div>'
    "</div>"
)
_HTML_RULES: dict[str, tuple[tuple["re.Pattern[str]", str], ...]] = {
    # النموذج الأول: the bilingual title is the «tax-invoice-title.png» image.
    "build_invoice_html": (
        (re.compile(r'<img[^>]*alt="فاتورة ضريبية Tax Invoice"[^>]*>'), _TITLE_TEXT_BLOCK),
    ),
    # «اقاسيم»: «فاتورة ضريبية» is baked into the bottom-centre of the header
    # image — cover that spot with a white patch carrying «عرض سعر».
    "build_invoice_html_v11": (
        (
            re.compile(r'(<img[^>]*alt="اقاسيم"[^>]*>)'),
            r'<div style="position:relative; container-type:inline-size;">\1'
            r'<div style="position:absolute; left:37.5%; top:73.5%; width:25.5%; height:19%; '
            r"background:#fff; display:flex; align-items:center; justify-content:center; "
            r"font-family:Arial, Tahoma, sans-serif; font-weight:700; font-size:4.1cqw; "
            rf'color:#000; line-height:1;">{QUOTATION_TITLE_AR}</div></div>',
        ),
    ),
}

# Hides the QR's leftover frame: from every blank QR image, climb to the highest
# ancestor that holds nothing else (no text, no other picture) and make it
# invisible. ``visibility:hidden`` (not ``display:none``) keeps every template's
# layout exactly as designed — the spot simply prints blank, with no empty box.
# Table cells/rows are never hidden (that would break the table grid).
_HIDE_QR_FRAME_JS = """
(function () {
  var B = %s;
  function blank(el) { return el.tagName === "IMG" && el.getAttribute("src") === B; }
  function qrOnly(el) {
    if ((el.textContent || "").replace(/[\\s\\u00a0]/g, "") !== "") return false;
    var media = el.querySelectorAll("img,svg,canvas,video,object,iframe,input");
    for (var i = 0; i < media.length; i++) { if (!blank(media[i])) return false; }
    return true;
  }
  var imgs = document.getElementsByTagName("img");
  for (var i = 0; i < imgs.length; i++) {
    if (!blank(imgs[i])) continue;
    var top = imgs[i], p = top.parentElement;
    while (p && !/^(BODY|HTML|TD|TH|TR|TBODY|THEAD|TFOOT|TABLE)$/.test(p.tagName) && qrOnly(p)) {
      top = p; p = p.parentElement;
    }
    top.style.visibility = "hidden";
  }
})();
"""

# The blank QR image itself never shows (even before the script above runs).
_BASE_CSS = f'img[src="{QUOTATION_BLANK_QR_URI}"]{{visibility:hidden !important;}}'

_TAG_SPLIT = re.compile(r"(<!--.*?-->|<[^>]+>)", re.S)
_RAW_TEXT_OPEN = re.compile(r"<(style|script)\b", re.I)


def _rewrite_text(text: str) -> str:
    for pattern, repl in _TEXT_RULES:
        text = pattern.sub(repl, text)
    return text


def to_quotation_html(html: str, builder_name: str = "") -> str:
    """Turn a rendered invoice template into its «عرض سعر» version."""
    for pattern, repl in _HTML_RULES.get(builder_name, ()):
        html = pattern.sub(repl, html)
    parts = _TAG_SPLIT.split(html)
    out: list[str] = []
    raw_until: str | None = None  # inside <style>/<script>: leave text alone
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            out.append(part)
            if part.startswith("<!--"):
                continue
            if raw_until is not None:
                if part.lower().startswith(f"</{raw_until}"):
                    raw_until = None
                continue
            m = _RAW_TEXT_OPEN.match(part)
            if m and not part.endswith("/>"):
                raw_until = m.group(1).lower()
            continue
        out.append(part if raw_until is not None else _rewrite_text(part))
    result = "".join(out)

    style = f'<style id="quotation">{_BASE_CSS}</style>'
    script = f'<script id="quotation">{_HIDE_QR_FRAME_JS % json.dumps(QUOTATION_BLANK_QR_URI)}</script>'
    result = result.replace("</head>", style + "</head>", 1) if "</head>" in result else style + result
    idx = result.rfind("</body>")
    return result[:idx] + script + result[idx:] if idx >= 0 else result + script


def quotation_data(data: dict[str, Any], quote_number: str | None = None) -> dict[str, Any]:
    """A copy of the invoice print payload, re-labelled as a quotation."""
    quote = dict(data)
    if quote_number is not None and str(quote_number).strip():
        quote["invoice_number"] = str(quote_number).strip()
    quote["qr_payload"] = QUOTATION_NO_QR
    quote["show_qr"] = False
    quote["is_quotation"] = True
    return quote


def quotation_builder(
    builder: Callable[[dict[str, Any]], str],
) -> Callable[[dict[str, Any]], str]:
    """Wrap an invoice template builder so it renders a «عرض سعر»."""
    name = getattr(builder, "__name__", "")

    def build(data: dict[str, Any]) -> str:
        if not data.get("is_quotation"):
            data = quotation_data(data)
        return to_quotation_html(builder(data), name)

    build.__name__ = f"quotation_{name}"
    build.__wrapped__ = builder  # type: ignore[attr-defined]
    return build


__all__ = [
    "QUOTATION_TITLE_AR",
    "QUOTATION_TITLE_EN",
    "quotation_builder",
    "quotation_data",
    "to_quotation_html",
]
