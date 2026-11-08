"""«فاكهة الصيف» — a replica of the Odoo tax invoice the user supplied on 2026-11-08
(``Invoice - INV20264732``, A4 printed through PDFium: شركة فاكهة الصيف للتجارة →
شركة نوره حزام سعيد الثبيتي للتجارة, INV/2026/4732).

A *layout* replica for any seller: the logo, the seller block, the footer line, the
buyer, the items, the totals and the QR come live from the shared ``data`` dict;
every caption, rule, colour and font size is the source's. Offered last in BOTH
pickers: Phase-2 prints it with the signed QR (``data["qr_payload"]``), «مرحلة أولى»
through ``build_phase1_invoice_summer_fruit`` with the tags 1–5 QR.

Fonts, as the source: Almarai Regular / Bold for the body (Google, SIL OFL — bundled
as ``almarai_{arabic,latin}_{400,700}.woff2`` so printing needs no internet) and the
seller block in DejaVu Sans + Lato Medium (the faces «متكاملة جديد» already bundles).

Where each source field comes from (the program has no sales-order or supply date):

* the seller block is the company name, the first address part followed by
  «- الرقم الضريبي», «(VAT)», then the remaining address parts on their own lines,
  as Odoo stacks them; the footer line is the company's «العنوان (إنجليزي)» (which
  falls back to the Arabic address);
* «المستند المصدر» prints the invoice number; «تاريخ الفاتورة» and «تاريخ التوريد»
  both print the invoice date as «03 سبتمبر, 2026»;
* the buyer grid splits the customer's free-text address («المدينة - حي … - شارع … -
  مبنى N - الرقم الفرعي N - الرمز البريدي N») into its boxes; «البلد» is fixed
  «المملكة العربية السعودية»; «معرف آخر» prints the customer's CR;
* the items' «الخصم» is «SR 0.00» (the program discounts the whole invoice, which
  shows in the totals' «إجمالي الخصومات»); the unit is not printed (the source has no
  unit column); «وصف الصنف», when shown, goes under the item name;
* the stamp, which the source has none of, sits under the totals when «إظهار الختم»
  is ticked.

Geometry was measured from the A4 source with PyMuPDF and is kept in source points,
scaled ×1056/842 onto the 816×1056 Letter sheet and centred. Shapes are one SVG per
sheet; text is absolutely placed on its measured baseline. The header, the invoice
details and the buyer box repeat on every page with «Page: x / y»; the totals
follow the last row on the last page.
"""

from __future__ import annotations

import base64
import datetime
import html
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import paginate, sheet_style
from app.ui.screens.saudi_invoice_print import (
    _ASSETS_DIR,
    _STAMP_FILTER,
    company_logo_data_uri,
    company_stamp_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)
from app.ui.screens.saudi_invoice_print_v31 import address_lines
from app.ui.screens.saudi_invoice_print_v41 import font_face_css as _seller_font_css
from app.ui.screens.saudi_invoice_print_v42 import _qr_modules

# ---------------------------------------------------------------------------
# Geometry — source points (A4, 595 × 842), scaled onto the Letter sheet.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = _SHEET_H / 842.0
_OFF_X = round((_SHEET_W - 595.0 * _SCALE) / 2, 2)


def _p(pt: float) -> float:
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 3)


def _x(pt: float) -> float:
    return round(_OFF_X + pt * _SCALE, 3)


_INK = "#000000"
_GRID = "#dee2e6"            # Bootstrap's table / rule grey
_MUTED = "#6c757d"           # «Page: x / y»
_RULE = 0.6
_L, _R = 28.5, 557.25        # content edges
_MID = (_L + _R) / 2

_ALMARAI = "'Summer Almarai','Almarai',Tahoma,sans-serif"
_SELLER_FONT = "'OIIC41','DejaVu Sans',Arial,sans-serif"
# Ascent / descent (ems) the line box is built from, and the lift that seats the
# browser's baseline where PDFium put the source's (calibrated on a render).
_METRICS = {
    "almarai": (0.905, 0.211, 0.0),
    "seller": (0.928, 0.236, 0.05),
}
_FAMILY = {"almarai": _ALMARAI, "seller": _SELLER_FONT}

# Header: QR (left), logo (centre), seller block (right).
_QR_BOX = (87.92, 13.90, 60.02)
_LOGO_BOX = (263.77, 13.90, 60.02)
_SELLER_BASE, _SELLER_STEP, _SELLER_SIZE = 23.5, 14.4, 9.6
_SELLER_LINES = 6
_TOP_RULE = 99.0
_META_RULE = 146.41

# Buyer box.
_BOX_TOP = 159.02
_LEGEND_W, _LEGEND_H = 36.01, 18.01
_GRID_TOP = 204.03
_GRID_MID = 294.38
_ROW_ONE, _ROW_EMPTY, _ROW_STEP = 21.0, 19.81, 16.2
_VALUE_W = 80.0
_VALUE_CX = (165.6, 423.0)   # value column centres, left / right half
_LABEL_X = ((36.9, 288.5), (300.98, 551.85))   # (English left, Arabic right) per half
_BOX_GAP = 9.6               # box bottom → items head

# Items table (physical left → right): key, head lines, right edge.
_COLS = (
    ("incl", ("Subtotal", "with Vat", "الاجمالي", "بالضريبة"), 87.02),
    ("taxable", ("Taxable", "Amount", "المبلغ", "الخاضع", "للضريبة"), 145.23),
    ("vat", ("Tax", "Amount", "مبلغ", "الضريبة"), 198.05),
    ("rate", ("Taxes", "نسبة", "الضريبة"), 250.26),
    ("disc", ("Discount", "الخصم"), 303.08),
    ("price", ("Unit", "Price", "السعر"), 355.29),
    ("qty", ("Quantity", "الكمية"), 408.11),
    ("name", ("Name", "الصنف"), _R),
)
_HEAD_H = 83.42              # head top rule → under the thick rule
_HEAD_BASE = 15.96           # head top rule → first caption baseline
_HEAD_STEP = 14.4
_HEAD_RULE = 1.2
_ROW_H = 24.01               # one-line row, its grey rule under it
_ROW_BASE = 15.5
_LINE_STEP = 14.4
_CELL_PAD = 3.6
_ROWS_BOTTOM = 796.0         # rows / totals never run past this (footer rule at 802.5)

# Totals block.
_TOT_GAP = 19.2
_TOT_X = (59.11, 527.24)
_TOT_ROW = 24.61
_TOT_CX = (178.6, 331.3, 445.5)          # Arabic label · value · English label
_TOT_LABEL_BASE, _TOT_VALUE_BASE = 14.55, 16.2
_STAMP = (59.11, 8.0, 118.0, 92.0)        # left, gap under the totals, width, height

# Footer.
_FOOT_RULE = 802.5
_FOOT_BASE = 814.1
_PAGE_BASE = 828.57

_COUNTRY = "المملكة العربية السعودية"
_MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر",
           "أكتوبر", "نوفمبر", "ديسمبر")

# ---------------------------------------------------------------------------
# Almarai advance widths (ems), read off the bundled faces: Latin U+0020…U+007E
# per weight, Arabic letters as the mean of their joined forms.
# ---------------------------------------------------------------------------
_ASCII = "".join(chr(c) for c in range(0x20, 0x7F))
_AR_LETTERS = "ءآأؤإئابةتثجحخدذرزسشصضطظعغفقكلمنهوىي"
_LAT_EM = {
    400: dict(zip(_ASCII, (
        184, 199, 340, 609, 580, 741, 655, 209, 313, 313, 382, 517, 210, 321, 199, 350, 528, 355, 482, 475,
        530, 474, 513, 495, 531, 512, 200, 210, 508, 517, 508, 546, 803, 655, 655, 709, 709, 655, 600, 764,
        709, 273, 491, 655, 546, 818, 709, 764, 655, 764, 709, 655, 600, 709, 655, 927, 655, 655, 600, 372,
        350, 372, 460, 384, 491, 546, 546, 491, 546, 546, 273, 546, 546, 218, 218, 491, 218, 818, 546, 546,
        546, 546, 327, 491, 297, 546, 491, 709, 491, 491, 491, 382, 200, 382, 491))),
    700: dict(zip(_ASCII, (
        184, 267, 401, 609, 615, 801, 709, 240, 336, 336, 382, 526, 272, 321, 267, 381, 553, 397, 493, 499,
        536, 449, 537, 514, 547, 525, 267, 272, 517, 526, 517, 600, 812, 709, 697, 709, 709, 652, 602, 764,
        725, 294, 549, 711, 579, 844, 729, 768, 656, 770, 706, 655, 604, 714, 652, 927, 655, 643, 600, 372,
        381, 372, 573, 384, 491, 546, 604, 544, 604, 559, 327, 598, 592, 273, 275, 550, 273, 877, 601, 598,
        604, 604, 382, 546, 376, 600, 543, 764, 544, 546, 491, 382, 213, 382, 573))),
}
_AR_EM = {
    400: dict(zip(_AR_LETTERS, (
        496, 202, 202, 505, 188, 442, 202, 319, 523, 324, 324, 589, 589, 589, 479, 479, 380, 380, 1005, 1005,
        920, 920, 919, 919, 614, 614, 616, 616, 566, 319, 591, 319, 639, 505, 436, 319))),
    700: dict(zip(_AR_LETTERS, (
        519, 238, 238, 518, 224, 457, 238, 356, 536, 362, 362, 607, 607, 607, 490, 490, 396, 396, 1116, 1116,
        939, 939, 935, 935, 627, 627, 627, 627, 583, 356, 604, 356, 651, 518, 467, 356))),
}
_AR_SAFETY = 1.1             # joined Arabic runs a little wider than the mean forms


def _em(text: str, *, bold: bool = False) -> float:
    weight = 700 if bold else 400
    lat, arabic = _LAT_EM[weight], _AR_EM[weight]
    total = 0.0
    for ch in text:
        if ch in lat:
            total += lat[ch] / 1000
        elif ch in arabic:
            total += arabic[ch] / 1000 * _AR_SAFETY
        else:
            total += 0.55
    return total


def _wrap(text: str, width: float, size: float, *, bold: bool = False) -> list[str]:
    """``text`` word-wrapped to ``width`` pt at ``size`` on Almarai's advances."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}" if current else word
        if current and _em(trial, bold=bold) * size > width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current or not lines:
        lines.append(current)
    return lines


def _fit(text: str, width: float, size: float, floor: float, *, bold: bool = False) -> float:
    """The font size (pt) that keeps ``text`` on one line within ``width`` pt."""
    need = _em(text, bold=bold) * size
    return size if need <= width else max(floor, round(size * width / need, 2))


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
_ARABIC_RANGE = "U+0600-06FF,U+0750-077F,U+0870-08FF,U+200C-200E,U+2010-2011,U+FB50-FDFF,U+FE70-FEFC"
_LATIN_RANGE = "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122"
_FONT_FILES = (
    ("almarai_arabic_400.woff2", 400, _ARABIC_RANGE),
    ("almarai_arabic_700.woff2", 700, _ARABIC_RANGE),
    ("almarai_latin_400.woff2", 400, _LATIN_RANGE),
    ("almarai_latin_700.woff2", 700, _LATIN_RANGE),
)
_FONT_CACHE: dict[str, str] = {}


def _font_face_css() -> str:
    """«Summer Almarai» (Arabic + Latin, 400 + 700) and the seller block's faces."""
    css = []
    for name, weight, rng in _FONT_FILES:
        if name not in _FONT_CACHE:
            try:
                raw = (_ASSETS_DIR / name).read_bytes()
                _FONT_CACHE[name] = "data:font/woff2;base64," + base64.b64encode(raw).decode("ascii")
            except OSError:
                _FONT_CACHE[name] = ""
        if _FONT_CACHE[name]:
            css.append(f"@font-face {{ font-family:'Summer Almarai'; font-weight:{weight}; "
                       f"src:url({_FONT_CACHE[name]}) format('woff2'); unicode-range:{rng}; }}")
    css.append(_seller_font_css())
    return "\n  ".join(css)


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _num(value: Any, places: int = 2) -> str:
    quantum = Decimal(1).scaleb(-places)
    return f"{_dec(value).quantize(quantum, ROUND_HALF_UP):,.{places}f}"


def _sr(value: Any) -> str:
    """«SR 4,858.75», as the source."""
    return f"SR {_num(value)}"


def _rate(value: Any) -> str:
    rate = _dec(value if value not in (None, "") else 15).normalize()
    return f"{rate:f}%"


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _one_line(value: Any) -> str:
    return " ".join(str(value or "").split())


def _as_date(value: Any) -> datetime.date | None:
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _date(value: Any) -> str:
    """«03 سبتمبر, 2026», as the source."""
    day = _as_date(value)
    if day is None:
        return str(value or "")
    return f"{day.day:02d} {_MONTHS[day.month - 1]}, {day.year}"


_NUM = r"([0-9٠-٩]+)"
_ADDRESS_RULES = (
    ("postal", re.compile(r"^(?:الرمز\s*البريدي|رمز\s*بريدي|ص\.?\s*ب)\s*:?\s*" + _NUM + r"$")),
    ("additional", re.compile(r"^(?:الرقم\s*(?:الفرعي|الإضافي|الاضافي)|رقم\s*(?:فرعي|إضافي|اضافي))\s*:?\s*"
                              + _NUM + r"$")),
    ("building", re.compile(r"^(?:رقم\s*)?(?:المبنى|المبني|مبنى|مبني)\s*:?\s*" + _NUM + r"$")),
)


def address_fields(text: Any) -> dict[str, str]:
    """The buyer grid's boxes from a free-text Saudi address.

    «جدة - حي البلد - شارع الملك عبدالعزيز - مبنى 6883 - الرقم الفرعي 2857 - الرمز
    البريدي 22233» → city / district / street / building / additional / postal. A bare
    5-digit number is the postal code and a bare 4-digit one the building (then the
    additional number); the first other part is the city, the rest the street."""
    out = {k: "" for k in ("street", "building", "city", "district", "postal", "additional")}
    for part in address_lines(text, 99):
        for key, rule in _ADDRESS_RULES:
            match = rule.match(part)
            if match and not out[key]:
                out[key] = match.group(1)
                break
        else:
            if part.startswith(("حي ", "حى ")) and not out["district"]:
                out["district"] = part
            elif part.startswith(("شارع", "طريق")) and not out["street"]:
                out["street"] = part
            elif re.fullmatch(r"[0-9٠-٩]{5}", part) and not out["postal"]:
                out["postal"] = part
            elif re.fullmatch(r"[0-9٠-٩]{4}", part) and not (out["building"] and out["additional"]):
                out["building" if not out["building"] else "additional"] = part
            elif not out["city"]:
                out["city"] = part
            else:
                out["street"] = f"{out['street']} - {part}" if out["street"] else part
    return out


# ---------------------------------------------------------------------------
# Drawing primitives
# ---------------------------------------------------------------------------
def _text(left: float, right: float, base: float, body: str, *, size: float = 9.6, bold: bool = False,
          align: str = "center", face: str = "almarai", color: str = _INK, rtl: bool = True) -> str:
    """One text line between ``left`` and ``right`` (pt) sitting on ``base``."""
    asc, desc, lift = _METRICS[face]
    top = base - (asc - lift) * size
    return (f'<div style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'direction:{"rtl" if rtl else "ltr"}; text-align:{align}; font-family:{_FAMILY[face]}; '
            f'font-size:{_p(size)}px; font-weight:{700 if bold else 400}; color:{color}; '
            f'line-height:{_p((asc + desc) * size)}px; white-space:nowrap;">{body}</div>')


def _bar(x0: float, y0: float, x1: float, y1: float, fill: str = _INK) -> str:
    return (f'<rect x="{round(x0, 3)}" y="{round(y0, 3)}" width="{round(x1 - x0, 3)}" '
            f'height="{round(y1 - y0, 3)}" fill="{fill}"/>')


def _svg(shapes: str) -> str:
    """The sheet's shapes, drawn in source points over the whole Letter sheet."""
    view = f"{round(-_OFF_X / _SCALE, 4)} 0 {round(_SHEET_W / _SCALE, 4)} {round(_SHEET_H / _SCALE, 4)}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_SHEET_W}" height="{_SHEET_H}" '
            f'viewBox="{view}" style="position:absolute; left:0; top:0;" shape-rendering="crispEdges">'
            f"{shapes}</svg>")


def _square_img(box: tuple[float, float, float], uri: str, alt: str) -> str:
    left, top, size = box
    return (f'<img src="{uri}" alt="{alt}" style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; '
            f'width:{_p(size)}px; height:{_p(size)}px; object-fit:contain; display:block;">')


def _qr_html(payload: Any) -> str:
    """The QR filling the source's square, its 4-module quiet zone trimmed as the
    source prints it edge to edge."""
    uri = qr_vector_data_uri(payload)
    if not uri:
        return ""
    left, top, size = _QR_BOX
    box = _p(size)
    modules = _qr_modules(str(payload)) if payload else 0
    img = round(box * (modules + 8) / modules, 3) if modules else box
    shift = round((box - img) / 2, 3)
    return (f'<div style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; width:{box}px; '
            f'height:{box}px; overflow:hidden; background:#fff;"><img src="{uri}" alt="QR" '
            f'style="position:absolute; left:{shift}px; top:{shift}px; width:{img}px; height:{img}px; '
            f'display:block;"></div>')


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _seller_lines(seller: dict[str, Any]) -> list[str]:
    """Name · first address part «- الرقم الضريبي» · «(VAT)» · the other parts."""
    parts = address_lines(seller.get("address"), _SELLER_LINES)
    first = f"{parts[0]} - الرقم الضريبي" if parts else "الرقم الضريبي"
    lines = [_one_line(seller.get("name")), first]
    if seller.get("vat"):
        lines.append(f"({_one_line(seller.get('vat'))})")
    lines += parts[1:]
    return [ln for ln in lines if ln][:_SELLER_LINES]


def _buyer_rows(data: dict[str, Any]) -> list[tuple[tuple[str, str, str], tuple[str, str, str], float]]:
    """The grid rows under Name / VAT: ((en, ar, value) left, (en, ar, value) right, height)."""
    customer = data.get("customer") or {}
    fields = address_fields(customer.get("address"))
    pairs = (
        (("Street", "اسم الشارع", fields["street"]), ("Building No", "رقم المبني", fields["building"])),
        (("City", "المدينة", fields["city"]), ("District", "الحي", fields["district"])),
        (("Postal Code", "الرمز البريدي", fields["postal"]), ("Country", "البلد", _COUNTRY)),
        (("Other-ID", "معرف آخر", _one_line(customer.get("cr"))),
         ("Additional No", "الرقم الاضافي", fields["additional"])),
    )
    rows = []
    for left, right in pairs:
        lines = max(len(_value_lines(left[2])), len(_value_lines(right[2])))
        height = _ROW_EMPTY if lines == 0 else _ROW_ONE + _ROW_STEP * (lines - 1)
        rows.append((left, right, height))
    return rows


def _value_lines(value: str) -> list[str]:
    value = _one_line(value)
    return _wrap(value, _VALUE_W, 10.8, bold=True)[:3] if value else []


def _header(data: dict[str, Any], index: int, count: int) -> tuple[str, str, float]:
    """(shapes, text, items-head top) of the block that repeats on every page."""
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    shapes: list[str] = []
    text: list[str] = []

    text.append(_qr_html(data.get("qr_payload")))
    logo = company_logo_data_uri(seller)
    if logo:
        text.append(_square_img(_LOGO_BOX, logo, "logo"))
    for i, line in enumerate(_seller_lines(seller)):
        text.append(_text(_R - 260, _R, _SELLER_BASE + _SELLER_STEP * i, f"<bdi>{_esc(line)}</bdi>",
                          size=_SELLER_SIZE, align="right", face="seller"))
    shapes.append(_bar(_L, _TOP_RULE, _R, _TOP_RULE + _RULE, _GRID))

    # Invoice details: number / source (left), title (centre), dates (right).
    number = _esc(data.get("invoice_number"))
    day = _esc(_date(data.get("issue_datetime")))
    text.append(_text(_L, 207.32, 114.0, f'<b>رقم الفاتورة</b> : <bdi dir="ltr">{number}</bdi>',
                      size=10.8, align="right"))
    text.append(_text(_L, 207.32, 139.81, f'<b>المستند المصدر</b> : <bdi dir="ltr">{number}</bdi>',
                      size=10.8, align="right"))
    text.append(_text(_MID - 78.3, _MID + 81.7, 114.78, "Tax Invoice", size=11.4, rtl=False))
    text.append(_text(_MID - 80, _MID + 80, 131.59, "فاتورة ضريبية", size=11.4))
    text.append(_text(380.0, 554.88, 112.8, f"<b>تاريخ الفاتورة</b> : {day}", align="right"))
    text.append(_text(380.0, 554.78, 136.81, f"<b>تاريخ التوريد</b> : {day}", align="right"))
    shapes.append(_bar(_L, _META_RULE, _R, _META_RULE + _RULE, _GRID))

    # Buyer box: Name and VAT across the box, then the two-half grid.
    rows = _buyer_rows(data)
    bottom = _GRID_TOP + sum(h for _l, _r, h in rows)
    shapes.append(_bar(_L, _BOX_TOP, _R, _BOX_TOP + _RULE))
    shapes.append(_bar(_L, bottom, _R, bottom + _RULE))
    shapes.append(_bar(_L, _BOX_TOP, _L + _RULE, bottom + _RULE))
    shapes.append(_bar(_R - _RULE, _BOX_TOP, _R, bottom + _RULE))
    shapes.append(_bar(_GRID_MID, _GRID_TOP, _GRID_MID + _RULE, bottom))
    legend_top = _BOX_TOP - 7.21
    shapes.append(_bar(41.11, legend_top, 41.11 + _LEGEND_W, legend_top + _LEGEND_H, "#ffffff"))
    shapes.append(_bar(508.63, legend_top, 508.63 + _LEGEND_W, legend_top + _LEGEND_H, "#ffffff"))
    text.append(_text(45.61, 120.0, 162.97, "Buyer", bold=True, align="left", rtl=False))
    text.append(_text(460.0, 541.06, 162.97, "العميل", bold=True, align="right"))

    name = _one_line(customer.get("name"))
    vat = _one_line(customer.get("vat"))
    for base, en, ar, value, raise_ in ((182.42, "Name", "الاسم", name, 1.2),
                                        (198.63, "Vat Number", "الرقم الضريبي", vat, 1.2)):
        text.append(_text(35.1, 200.0, base, en, size=10.8, align="left", rtl=False))
        text.append(_text(400.0, 551.67, base, ar, size=10.8, align="right"))
        if value:
            size = _fit(value, 330.0, 10.8, 7.0, bold=True)
            text.append(_text(_MID - 170, _MID + 170, base + raise_, f"<bdi>{_esc(value)}</bdi>",
                              size=size, bold=True))

    top = _GRID_TOP
    for left, right, height in rows:
        for (en, ar, value), (en_x, ar_x), centre in ((left, _LABEL_X[0], _VALUE_CX[0]),
                                                      (right, _LABEL_X[1], _VALUE_CX[1])):
            text.append(_text(en_x, en_x + 120.0, top + 10.8, en, size=10.8, align="left", rtl=False))
            text.append(_text(ar_x - 140.0, ar_x, top + 10.8, ar, size=10.8, align="right"))
            for i, part in enumerate(_value_lines(value)):
                text.append(_text(centre - 60.0, centre + 60.0, top + 14.4 + _ROW_STEP * i,
                                  f"<bdi>{_esc(part)}</bdi>", size=10.8, bold=True))
        top += height

    # Footer: rule, the company's contact line, «Page: x / y».
    shapes.append(_bar(_L, _FOOT_RULE, _R, _FOOT_RULE + _RULE))
    foot = _one_line(seller.get("address_en") or seller.get("address"))
    if foot:
        size = _fit(foot, _R - _L, 9.6, 6.5)
        text.append(_text(_L, _R, _FOOT_BASE, f"<bdi>{_esc(foot)}</bdi>", size=size))
    text.append(_text(_MID - 60, _MID + 60, _PAGE_BASE, f"Page: {index} / {count}", color=_MUTED, rtl=False))
    return "".join(shapes), "".join(text), bottom + _RULE + _BOX_GAP


def _col_edges() -> list[tuple[str, tuple[str, ...], float, float]]:
    out, left = [], _L
    for key, head, right in _COLS:
        out.append((key, head, left, right))
        left = right
    return out


def _name_lines(line: dict[str, Any]) -> list[str]:
    width = (_R - _COLS[-2][2]) - 2 * _CELL_PAD
    lines = _wrap(_one_line(line.get("name")), width, 9.6)
    desc = _one_line(line.get("print_description"))
    if desc:
        lines += _wrap(desc, width, 9.6)
    return lines


def _row_h(line: dict[str, Any]) -> float:
    return _ROW_H + _LINE_STEP * (len(_name_lines(line)) - 1) + _RULE


def _items_head(top: float) -> tuple[str, str]:
    shapes = [_bar(_L, top, _R, top + _RULE)]
    text = []
    for _key, head, left, right in _col_edges():
        for i, caption in enumerate(head):
            text.append(_text(left, right, top + _HEAD_BASE + _HEAD_STEP * i, caption, bold=True,
                              rtl=any("؀" <= ch <= "ۿ" for ch in caption)))
    thick = top + _HEAD_H - _HEAD_RULE
    shapes.append(_bar(_L, thick, _R, thick + _HEAD_RULE))
    return "".join(shapes), "".join(text)


def _row(line: dict[str, Any], top: float) -> tuple[str, str]:
    """(shapes, text) of one item row whose top (under the rule above) is ``top``."""
    height = _row_h(line)
    cells = {
        "incl": _sr(line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))),
        "taxable": _sr(line.get("before")),
        "vat": _sr(line.get("vat_amount")),
        "rate": _rate(line.get("vat_rate")),
        "disc": _sr(0),
        "price": _num(line.get("price")),
        "qty": _num(line.get("qty"), 3),
    }
    text = []
    for key, _head, left, right in _col_edges():
        if key == "name":
            for i, part in enumerate(_name_lines(line)):
                text.append(_text(left, right, top + _ROW_BASE + _LINE_STEP * i, f"<bdi>{_esc(part)}</bdi>"))
        else:
            text.append(_text(left, right, top + _ROW_BASE, cells[key], rtl=False))
    shapes = _bar(_L, top + height - _RULE, _R, top + height, _GRID)
    return shapes, "".join(text)


def _verticals(top: float, bottom: float) -> str:
    """The grey column rules from the head's top rule to the last row's."""
    xs = [_L] + [right for _k, _h, right in _COLS[:-1]] + [_R - _RULE]
    return "".join(_bar(x, top, x + _RULE, bottom, _GRID) for x in xs)


def _band_h(data: dict[str, Any]) -> float:
    height = _TOT_GAP + 4 * _TOT_ROW + _RULE
    if data.get("show_stamp") and company_stamp_data_uri(data.get("seller") or {}):
        height += _STAMP[1] + _STAMP[3]
    return height


def _band(data: dict[str, Any], top: float) -> tuple[str, str]:
    """The totals block (and the stamp), ``top`` being the last row's bottom."""
    totals = data.get("totals") or {}
    x0, x1 = _TOT_X
    rows = (
        ("الاجمالي غير شامل الضريبة", totals.get("subtotal", totals.get("taxable")), "Total Excluding VAT"),
        ("إجمالي الخصومات", totals.get("discount"), "Discount"),
        ("إجمالي ضريبة القيمة المضافة", totals.get("vat"), "Total VAT"),
        ("الإجمالي المستحق", totals.get("total"), "Total Amount Due"),
    )
    shapes, text = [], []
    y = top + _TOT_GAP
    shapes.append(_bar(x0, y, x1, y + _RULE, _GRID))
    for ar, value, en in rows:
        text.append(_text(_TOT_CX[0] - 110, _TOT_CX[0] + 110, y + _TOT_LABEL_BASE, ar))
        text.append(_text(_TOT_CX[1] - 40, _TOT_CX[1] + 40, y + _TOT_VALUE_BASE, _sr(value), rtl=False))
        text.append(_text(_TOT_CX[2] - 80, _TOT_CX[2] + 80, y + _TOT_LABEL_BASE, en, rtl=False))
        shapes.append(_bar(x0, y + _TOT_ROW, x1, y + _TOT_ROW + _RULE, _GRID))
        y += _TOT_ROW
    shapes.append(_bar(x0, top + _TOT_GAP, x0 + _RULE, y + _RULE, _GRID))
    shapes.append(_bar(x1 - _RULE - 0.0, top + _TOT_GAP, x1 - 0.0, y + _RULE, _GRID))

    stamp = company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""
    if stamp:
        left, gap, width, height = _STAMP
        text.append(f'<div data-company-stamp="1" style="position:absolute; left:{_x(left)}px; '
                    f'top:{_p(y + _RULE + gap)}px; width:{_p(width)}px; height:{_p(height)}px;"><img src="{stamp}" '
                    f'alt="stamp" style="width:100%; height:100%; object-fit:contain; display:block; '
                    f'filter:{_STAMP_FILTER};"></div>')
    return "".join(shapes), "".join(text)


def build_invoice_html_v44(data: dict[str, Any]) -> str:
    """Build «فاكهة الصيف» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    _s, _t, head_top = _header(data, 1, 1)
    rows_top = head_top + _HEAD_H
    pages = paginate(lines, _row_h, budget=_ROWS_BOTTOM - rows_top,
                     budget_last=_ROWS_BOTTOM - rows_top - _band_h(data))
    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        shapes, text, head_top = _header(data, index, count)
        head_shapes, head_text = _items_head(head_top)
        shapes += head_shapes
        text += head_text
        top = head_top + _HEAD_H
        for ln in page_lines:
            row_shapes, row_text = _row(ln, top)
            shapes += row_shapes
            text += row_text
            top += _row_h(ln)
        shapes += _verticals(head_top, top)
        if last:
            band_shapes, band_text = _band(data, top)
            shapes += band_shapes
            text += band_text
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{_svg(shapes)}
{text}
</div>""")

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  {_font_face_css()}
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_ALMARAI}; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
  b {{ font-weight:700; }}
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


__all__ = ["build_invoice_html_v44", "address_fields"]
