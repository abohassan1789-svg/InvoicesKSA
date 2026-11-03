"""«متكاملة جديد» — a replica of the Odoo tax invoice the user supplied
(``invoice_1935.pdf``, INV/2026/00026 of «Oil Integrated Industrial Company» /
شركة الزيوت المتكاملة الصناعية, 2026-11-03).

A NEW template next to «المتكاملة» (:mod:`saudi_invoice_print_v9`), which stays as
it is (user: «ما تغيرش … هو ده نموذج جديد تماما»). Offered last in BOTH pickers:
Phase-2 prints it with the signed QR (``data["qr_payload"]``), «مرحلة أولى» through
``build_phase1_invoice_mutakamila_new`` with the tags 1–5 QR.

Fixed brand, like «المتكاملة»: the OIIC logo (``oiic_logo.png``, extracted 1:1 from
the source PDF) and the English name «Oil Integrated Industrial Company» print on
every page whatever company is selected. Everything else is LIVE from ``data``:
the customer block, the QR, the meta rows, the items, the totals and the footer's
seller VAT number.

Geometry was measured off the source with PyMuPDF (A4 points) and is scaled
×1056/841.89 onto the Letter sheet, centred, like «ثمار اليرموك» (v31). The page
chrome (logo + name at the top, rule + seller VAT + timestamp + «Page x / y» at the
foot) repeats on every page; the items head repeats too; the totals block follows
the last row on the last page (:mod:`invoice_pagination`).

Fonts as the source: Lato Medium/Bold for Latin and DejaVu Sans / DejaVu Sans Bold
for Arabic — bundled (SIL OFL / Bitstream Vera licences) as ``lato_medium_latin.woff``,
``lato_bold_latin.woff``, ``dejavu_sans_arabic.woff2`` and
``dejavu_sans_bold_arabic.woff`` so printing needs no internet.

Field mapping (our system has no due/supply date or sales-order source):
Invoice/Due/Supply Date = the invoice date; «Source» and «Payment Reference» = the
invoice number; «Taxes» = «Sales Tax <rate>%»; the description is
``[code] name`` followed by the name again (or the «وصف الصنف» when it is shown),
as Odoo prints it.
"""

from __future__ import annotations

import base64
import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import sheet_style
from app.ui.screens.saudi_invoice_print import (
    QR_PRINT_PX,
    _ASSETS_DIR,
    _asset_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)
from app.ui.screens.saudi_invoice_print_v31 import address_lines

# ---------------------------------------------------------------------------
# Geometry — source points (A4, 595.28 × 841.89), scaled onto the Letter sheet.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = _SHEET_H / 841.89
_OFF_X = round((_SHEET_W - 595.276 * _SCALE) / 2, 2)


def _p(pt: float) -> float:
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 2)


def _x(pt: float) -> float:
    return round(_OFF_X + pt * _SCALE, 2)


_INK = "#111827"
_BLUE = "#0d4a8c"            # meta labels
_GOLD = "#af7106"            # «Invoice Total» label
_MUTED = "#5f636f"           # footer timestamp / page
_RULE_H = 0.64               # the source's rule thickness, pt

_LEFT, _RIGHT, _MID = 10.24, 584.96, 297.6
_FS = 10.24                  # body font size, pt
_LH = 15.36                  # body line height (1.5)
_HEAD_FS = 9.0               # items head font size
_HEAD_LH = 13.4
_PAD = 5.12                  # cell padding

# Items table columns, physical left → right: key, Arabic head, English head, right edge.
_COLS = (
    ("incl", "المجموع شامل ضريبة<br>القيمة المضافة", "Subtotal<br>(inclusive of VAT)", 121.60),
    ("vat", "قيمة<br>الضريبة", "VAT Amount", 186.88),
    ("excl", "المجموع الفرعي<br>بدون الضريبة", "Subtotal<br>(exclusive of VAT)", 277.76),
    ("tax", "نسبة<br>الضريبة", "Taxes", 325.12),
    ("price", "سعر الوحدة", "Unit price", 390.40),
    ("qty", "الكمية", "Quantity", 462.08),
    ("desc", "الوصف", "Description", 584.96),
)
_HEAD_TOP_FIRST = 430.30     # items head box top on page 1 (rule at 492.16)
_HEAD_TOP_NEXT = 149.34      # … and on every following page (rule at 211.20)
_HEAD_H = 61.86
_ROWS_LIMIT = 745.0          # rows never run past this (footer rule at 752)
_TAX_LINES = 3               # «Sales / Tax / 15%» always takes three lines
_BAND_GAP = 5.12
_PAY_GAP = 10.0

_QR_PT = QR_PRINT_PX / _SCALE
_QR_TOP = 172.0

# Fixed brand (the source's header): logo + English company name.
_LOGO_ASSET = "oiic_logo.png"
_BRAND_NAME = "Oil Integrated Industrial Company"
_BRAND_VAT = "312070423600003"

# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
_LATIN = "U+0000-00FF,U+2010-2027,U+2030-203A,U+20AC,U+2122"
_ARABIC = "U+0600-06FF,U+0750-077F,U+08A0-08FF,U+FB50-FDFF,U+FE70-FEFF,U+200C-200F"
_FONT = "'OIIC41','DejaVu Sans','Arial',sans-serif"
_FONT_CACHE: dict[str, str] = {}


def _font_uri(name: str) -> str:
    if name not in _FONT_CACHE:
        mime = "font/woff2" if name.endswith(".woff2") else "font/woff"
        try:
            raw = (_ASSETS_DIR / name).read_bytes()
            _FONT_CACHE[name] = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
        except OSError:
            _FONT_CACHE[name] = ""
    return _FONT_CACHE[name]


def font_face_css() -> str:
    """One family «OIIC41»: Lato for Latin, DejaVu Sans for Arabic, 400 + 700."""
    faces = (
        ("lato_medium_latin.woff", 400, _LATIN),
        ("lato_bold_latin.woff", 700, _LATIN),
        ("dejavu_sans_arabic.woff2", 400, _ARABIC),
        ("dejavu_sans_bold_arabic.woff", 700, _ARABIC),
    )
    css = []
    for name, weight, rng in faces:
        uri = _font_uri(name)
        if uri:
            fmt = "woff2" if name.endswith(".woff2") else "woff"
            css.append(f"@font-face {{ font-family:'OIIC41'; font-weight:{weight}; "
                       f"src:url({uri}) format('{fmt}'); unicode-range:{rng}; }}")
    return "\n  ".join(css)


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _num(value: Any) -> str:
    return f"{_dec(value).quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"


def _sr(value: Any) -> str:
    """«26,496.00 SR», as the source."""
    return f"{_num(value)}&nbsp;SR"


def _rate(value: Any) -> str:
    rate = _dec(value if value not in (None, "") else 15).normalize()
    return f"{rate:f}%"


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _date(value: Any) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%Y-%m-%d")
    return str(value or "")[:10]


def _stamp(value: Any) -> str:
    if isinstance(value, datetime.datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return _date(value)


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _text(left: float, top: float, width: float, body: str, *, size: float = _FS, color: str = _INK,
          weight: int = 400, align: str = "left", rtl: bool = False, line: float = _LH) -> str:
    """One absolutely placed line box (top = the source's line-box top)."""
    direction = "rtl" if rtl else "ltr"
    return (f'<div style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'direction:{direction}; text-align:{align}; font-size:{_p(size)}px; line-height:{_p(line)}px; '
            f'font-weight:{weight}; color:{color}; white-space:nowrap;">{body}</div>')


def _chrome_html(data: dict[str, Any], index: int, count: int) -> str:
    """Logo + brand name at the top and the rule / seller VAT / timestamp / page at
    the foot — on every page, as the source."""
    out = []
    logo = _asset_data_uri(_LOGO_ASSET)
    if logo:
        out.append(f'<img src="{logo}" alt="logo" style="position:absolute; left:{_x(_LEFT)}px; '
                   f'top:{_p(-0.45)}px; width:{_p(40.96)}px; height:{_p(40.96)}px; display:block;">')
    out.append(_text(_LEFT, 45.5, 300, _esc(_BRAND_NAME)))
    out.append(_text(_LEFT, 60.9, 300, "Saudi Arabia"))

    seller_vat = (data.get("seller") or {}).get("vat") or _BRAND_VAT
    out.append(f'<div style="position:absolute; left:{_x(_LEFT)}px; top:{_p(752.0)}px; '
               f'width:{_p(_RIGHT - _LEFT)}px; height:{_p(_RULE_H)}px; background:{_INK};"></div>')
    out.append(_text(_LEFT, 757.7, 250, f"<bdi>{_esc(seller_vat)}</bdi>"))
    out.append(_text(_RIGHT - 250, 757.7, 250, _esc(_stamp(data.get("issue_datetime"))),
                     color=_MUTED, align="right"))
    out.append(_text(_RIGHT - 250, 773.0, 250, f"Page {index} / {count}", color=_MUTED, align="right"))
    return "".join(out)


def _first_page_html(data: dict[str, Any]) -> str:
    """QR + customer block, the title row and the four meta rows (page 1 only)."""
    out = []
    qr = qr_vector_data_uri(data.get("qr_payload"))
    if qr:
        out.append(f'<img src="{qr}" alt="QR" style="position:absolute; left:{_x(_LEFT)}px; '
                   f'top:{_p(_QR_TOP)}px; width:{QR_PRINT_PX}px; height:{QR_PRINT_PX}px; display:block; '
                   'background:#ffffff;">')

    # Customer: name, address lines, country, an empty line, «VAT Number: …» — right aligned.
    customer = data.get("customer") or {}
    rows = [f"<bdi>{_esc(customer.get('name'))}</bdi>"]
    rows += [f"<bdi>{_esc(line)}</bdi>" for line in address_lines(customer.get("address"), 3)]
    rows.append("Saudi Arabia")
    if customer.get("vat"):
        rows.append("&nbsp;")
        rows.append(f'<span dir="ltr">VAT Number: {_esc(customer.get("vat"))}</span>')
    body = "".join(f"<div>{row}</div>" for row in rows)
    out.append(f'<div style="position:absolute; left:{_x(_RIGHT - 280)}px; top:{_p(175.6)}px; '
               f'width:{_p(280)}px; direction:rtl; text-align:right; font-size:{_p(_FS)}px; '
               f'line-height:{_p(12.97)}px; color:{_INK}; overflow-wrap:anywhere;">{body}</div>')

    # Title row: «Tax Invoice» left · number centred on the page · «فاتورة ضريبية» right.
    number = _esc(data.get("invoice_number"))
    out.append(_text(_LEFT, 325.2, 200, "Tax Invoice", size=17.92, line=26.88))
    out.append(_text(_MID - 150, 325.2, 300, f"<bdi>{number}</bdi>", size=17.92, line=26.88, align="center"))
    out.append(_text(_RIGHT - 200, 325.2, 200, "فاتورة ضريبية", size=17.92, line=26.88, align="right",
                     rtl=True))

    day = _esc(_date(data.get("issue_datetime")))
    meta = (
        ("Invoice Date:", day, "تاريخ الفاتورة :"),
        ("Due Date:", day, "تاريخ الاستحقاق :"),
        ("Supply Date:", day, "تاريخ التوريد :"),
        ("Source:", f"<bdi>{number}</bdi>", "المصدر :"),
    )
    for i, (en, value, ar) in enumerate(meta):
        top = 356.4 + 15.37 * i
        out.append(_text(_MID, top, 95, en, color=_BLUE, weight=700))
        out.append(_text(393.0, top, 110, value))
        out.append(_text(_RIGHT - 90, top, 90, ar, color=_BLUE, weight=700, align="right", rtl=True))
    return "".join(out)


def _desc_lines(line: dict[str, Any]) -> list[str]:
    """«[code] name» then the name again (Odoo's label + description), or the
    «وصف الصنف» in its place when it is shown."""
    code = str(line.get("code") or "").strip()
    name = str(line.get("name") or "").strip()
    extra = str(line.get("print_description") or "").strip()
    first = f"[{code}] {name}" if code else name
    second = extra or (name if code else "")
    return [t for t in (first, second) if t]


# Lato Medium advance widths (ems) for U+0020…U+007E, read off the bundled font, so
# the row estimate wraps the description where the browser will (the shared
# estimator in invoice_pagination is tuned for Arial Bold and over-counts Lato by a
# line on most rows, which pushed a source row onto the next page).
_LATO_EM = dict(zip(
    " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~",
    (0.253, 0.272, 0.377, 0.58, 0.58, 0.806, 0.715, 0.206, 0.269, 0.269, 0.425, 0.58, 0.229, 0.372, 0.236,
     0.456, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58, 0.252, 0.264, 0.58, 0.58, 0.58,
     0.451, 0.839, 0.681, 0.649, 0.666, 0.76, 0.577, 0.566, 0.73, 0.765, 0.284, 0.424, 0.668, 0.515, 0.932,
     0.765, 0.802, 0.605, 0.802, 0.63, 0.544, 0.593, 0.738, 0.681, 1.04, 0.654, 0.63, 0.603, 0.308, 0.456,
     0.308, 0.58, 0.461, 0.4, 0.499, 0.562, 0.478, 0.562, 0.529, 0.352, 0.522, 0.559, 0.243, 0.243, 0.514,
     0.239, 0.827, 0.559, 0.569, 0.562, 0.561, 0.366, 0.434, 0.362, 0.559, 0.519, 0.789, 0.504, 0.518,
     0.454, 0.302, 0.253, 0.302, 0.58),
))
_EM_OTHER = 0.53             # DejaVu Sans Arabic (measured 0.50 per glyph on a render) / anything else
_EM_SAFETY = 1.0             # advance sums without kerning already round Lato up slightly
_DESC_W = _RIGHT - _COLS[-2][3] - _PAD   # the description cell has no right padding


def _wrapped(text: str, width_pt: float, size_pt: float = _FS) -> int:
    """Lines ``text`` takes in a ``width_pt`` cell — greedy word wrap on Lato metrics."""
    limit = width_pt / size_pt
    space = _LATO_EM[" "]
    lines, used = 1, 0.0
    for word in text.split():
        width = sum(_LATO_EM.get(ch, _EM_OTHER) for ch in word) * _EM_SAFETY
        if used and used + space + width > limit:
            lines, used = lines + 1, 0.0
        if width > limit:                       # breaks mid-word (overflow-wrap:anywhere)
            extra = int(width // limit)
            lines += extra
            used = width - extra * limit
        else:
            used += (space if used else 0.0) + width
    return lines


def _row_lines(line: dict[str, Any]) -> int:
    desc = sum(_wrapped(t, _DESC_W) for t in _desc_lines(line))
    return max(_TAX_LINES, desc)


def _row_h(line: dict[str, Any]) -> float:
    return 2 * _PAD + _LH * _row_lines(line)


def _row_html(line: dict[str, Any]) -> str:
    desc = "".join(f'<div dir="auto">{_esc(t)}</div>' for t in _desc_lines(line))
    cells = {
        "incl": _sr(line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))),
        "vat": _sr(line.get("vat_amount")),
        "excl": _sr(line.get("before")),
        "tax": f"Sales<br>Tax<br>{_rate(line.get('vat_rate'))}",
        "price": _sr(line.get("price")),
        "qty": _num(line.get("qty")),
        "desc": desc,
    }
    return "<tr>" + "".join(f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in _COLS) + "</tr>"


def _band_rows(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    totals = data.get("totals") or {}
    rows = []
    discount = _dec(totals.get("discount"))
    if discount > 0:
        rows.append(("plain", "Discount / الخصم", _sr(discount)))
    rows.append(("plain", "Invoice Taxable Amount /\nالمبلغ الخاضع للضريبة غير شامل ضريبة القيمة المضافة",
                 _sr(totals.get("taxable", totals.get("subtotal")))))
    rows.append(("vat", "VAT Taxes", _sr(totals.get("vat"))))
    rows.append(("total", "Invoice Total (inclusive of VAT) / إجمالي قيمة الفاتورة شامل ضريبة القيمة المضافة",
                 _sr(totals.get("total"))))
    return rows


def _band_height(data: dict[str, Any]) -> float:
    lines = {"plain": 1, "vat": 1, "total": 3}   # total: 2 lines in the source, 3 with a wide figure
    height = _BAND_GAP + _RULE_H * 2 + _PAY_GAP + _LH
    for kind, label, _v in _band_rows(data):
        n = 3 if label.startswith("Invoice Taxable") else lines[kind]
        height += 2 * _PAD + _LH * n
    return height


def _band_html(data: dict[str, Any]) -> str:
    """The totals block (left half) + «Payment Reference», straight under the rows."""
    trs = []
    for kind, label, value in _band_rows(data):
        label_html = _esc(label).replace("\n", "<br>")
        trs.append(f'<tr class="{kind}"><td class="v">{value}</td><td class="l">{label_html}</td></tr>')
    number = _esc(data.get("invoice_number"))
    return f"""
  <div class="band" style="width:{_p(_MID - _LEFT)}px; margin-top:{_p(_BAND_GAP)}px;">
    <table class="tot"><colgroup><col style="width:{_p(76.16 - _LEFT)}px"><col></colgroup>{''.join(trs)}</table>
    <div class="pay"><span dir="ltr">Payment Reference:&nbsp;&nbsp;&nbsp; <bdi>{number}</bdi></span>
      <span dir="rtl">رقم إشارة الدفعة:</span></div>
  </div>"""


def build_invoice_html_v41(data: dict[str, Any]) -> str:
    """Build «متكاملة جديد» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    colgroup = "".join(
        f'<col style="width:{_p(right - left)}px">'
        for (_k, _a, _e, right), left in zip(_COLS, (_LEFT,) + tuple(c[3] for c in _COLS[:-1]))
    )
    head = "<tr>" + "".join(
        f'<th class="h-{k}"><div class="ar">{ar}</div><div class="en">{en}</div></th>' for k, ar, en, _r in _COLS
    ) + "</tr>"

    first_rows = _HEAD_TOP_FIRST + _HEAD_H + _RULE_H
    next_rows = _HEAD_TOP_NEXT + _HEAD_H + _RULE_H
    band = _band_height(data)
    # Page 1 has less room than the pages after it (QR, customer, title, meta), so
    # the pages are filled here with two budgets; the rule is paginate()'s: the
    # totals follow the last row, and when they no longer fit the last row moves
    # with them to a new page (never a page of totals alone unless one row is too
    # tall to share).
    budget = _ROWS_LIMIT - first_rows
    pages: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    used = 0.0
    for line in lines:
        height = _row_h(line)
        if current and used + height > budget:
            pages.append(current)
            current, used, budget = [], 0.0, _ROWS_LIMIT - next_rows
        current.append(line)
        used += height
    pages.append(current)
    if used + band > budget:
        next_budget = _ROWS_LIMIT - next_rows
        if len(current) > 1 and _row_h(current[-1]) + band <= next_budget:
            pages.append([current.pop()])
        else:
            pages.append([])

    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        top = _HEAD_TOP_FIRST if index == 1 else _HEAD_TOP_NEXT
        body = "".join(_row_html(ln) for ln in page_lines)
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{_chrome_html(data, index, count)}
{_first_page_html(data) if index == 1 else ""}
  <div class="flow" style="left:{_x(_LEFT)}px; top:{_p(top)}px; width:{_p(_RIGHT - _LEFT)}px;">
    <table class="items">
      <colgroup>{colgroup}</colgroup>
      <thead>{head}</thead>
      <tbody>{body}</tbody>
    </table>{_band_html(data) if last else ""}
  </div>
</div>""")

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  {font_face_css()}
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_FONT}; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
  .flow {{ position:absolute; }}
  table {{ border-collapse:collapse; table-layout:fixed; }}
  .items {{ width:100%; direction:ltr; }}
  .items th {{ box-sizing:border-box; height:{_p(_HEAD_H)}px; vertical-align:middle; text-align:right;
              padding:0 {_p(_PAD)}px; font-weight:700; font-size:{_p(_HEAD_FS)}px; line-height:{_p(_HEAD_LH)}px;
              color:{_INK}; border-bottom:{_p(_RULE_H)}px solid {_INK}; white-space:nowrap; }}
  .items th .ar {{ direction:rtl; }}
  .items td {{ box-sizing:border-box; vertical-align:top; text-align:right; padding:{_p(_PAD)}px;
              font-size:{_p(_FS)}px; line-height:{_p(_LH)}px; color:{_INK}; white-space:nowrap; }}
  .items td.c-desc {{ white-space:normal; overflow-wrap:anywhere; padding-right:0; }}
  .items th.h-desc {{ padding-right:0; }}
  .items td.c-desc div {{ text-align:right; }}
  .tot {{ width:100%; table-layout:auto; }}
  .tot td {{ box-sizing:border-box; vertical-align:top; padding:{_p(_PAD)}px; font-size:{_p(_FS)}px;
            line-height:{_p(_LH)}px; color:{_INK}; }}
  .tot td.v {{ text-align:right; white-space:nowrap; padding-left:0; }}
  .tot td.l {{ text-align:right; font-weight:700; }}
  .tot tr:first-child td {{ border-top:{_p(_RULE_H)}px solid {_INK}; }}
  .tot tr.vat td {{ border-bottom:{_p(_RULE_H)}px solid {_INK}; }}
  .tot tr.total td.l {{ color:{_GOLD}; }}
  .pay {{ display:flex; justify-content:space-between; margin-top:{_p(_PAY_GAP)}px; padding:0 0 0 0;
          font-size:{_p(_FS)}px; line-height:{_p(_LH)}px; font-weight:700; white-space:nowrap; }}
  @page {{ size:Letter; margin:0; }}
  @media print {{
    body {{ background:#ffffff; }}
    .sheet {{ margin:0; box-shadow:none; }}
  }}
</style>
</head>
<body>
{"".join(sheets)}
</body>
</html>"""


__all__ = ["build_invoice_html_v41", "font_face_css"]
