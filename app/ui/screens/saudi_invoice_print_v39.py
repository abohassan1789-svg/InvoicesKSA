"""«الفتج2» — a replica of the tax invoice the user supplied on 2026-10-25
(``الفتج2.pdf``: مؤسسة فؤاد صالح بن يحيى مهدي التجارية → مؤسسة الفتح داش لزينة
السيارات, invoice 1187, one US-Letter page printed from a Microsoft Access report).

It is the Access report «النموذج الثالث» (v3) was first drawn from, as it prints
today: the dashed letterhead frame sits tight on the seller's four lines, the
buyer's «Mobile» row is back, the QR stands left of the totals and the page ends
with the report's own footer (print date · «صفحة رقم» · «طباعة بواسطة», a heavy
rule, «العنوان» / «أرقام التواصل»). The user wanted the whole page like this PDF
(2026-10-25) while «النموذج الثالث» stays as it is, hence a template of its own.

A *layout* replica, like «ركن نصر» (v37): the seller (Arabic/English name,
address, VAT, CR, logo), the buyer, the items, the totals, the QR and the stamp
come live from the shared ``data`` dict; every caption is the source's own,
spellings included («Adress», «INvoice No», «الكميه», «سجل تجارى», «الضريبى»,
«الإجمالى»), and a cash invoice prints «نقدى» as the source does.

What is deliberately NOT copied: the source's figures. It prints the line VAT
with one decimal («258.8» for 258.75) and line totals that do not add up
(«686.55» for 600 + 90); here every amount is the invoice's own, at 2 decimals.
The closing row's quantity keeps the source's one-decimal look («95.0»).

What the program has no data for, and how it prints:

* «رقم الجوال / Mobile» is the buyer's stored phone (blank when there is none);
* the footer's «العنوان :» / «أرقام التواصل :» print empty, as in the source;
* the stamp, which the source does not have, sits above the totals' figure
  column when «إظهار الختم» is ticked;
* «الوحدة» (``show_unit``) and «وصف الصنف» (``show_description``) are columns of
  their own right of «اسم الصنف», carved out of the name column.

Geometry is measured from the source with pdfplumber. The source is US Letter
(612 × 792 pt), the same sheet as ours, so a length in points is ×4/3 px with no
offset. The QR (82.4 pt) and its frame are the source's own size and place. The
rows paginate (:mod:`invoice_pagination`); the header and the footer repeat on
every page and the closing row, totals and QR follow the last row of the last.

Font as the source: Calibri Bold (a Windows system face, Arabic included).
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import paginate, row_height, sheet_style
from app.ui.screens.saudi_invoice_print import (
    _STAMP_FILTER,
    company_logo_data_uri,
    company_stamp_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)

# ---------------------------------------------------------------------------
# Geometry — source points (Letter, 612 × 792) = sheet px × 3/4.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = _SHEET_W / 612.0


def _p(pt: float) -> float:
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 2)


_FONT = "'Calibri','Carlito','Arial',sans-serif"
_INK = "#000000"
_GRID = "#242732"            # every table rule (Access's dark slate)
_SHADE = "#deebf7"           # table heads, closing row, totals figures
_RULE = 1.0                  # Access's hairline, pt
_ROW_RULE = 1.7              # the doubled rule under every item row
_BASELINE_FIX = 1.0          # Chromium seats Calibri's baseline 1 pt lower than Access

# Dashed letterhead frame and its centred logo slot.
_FRAME = (26.5, 28.9, 582.6, 135.1)
_LOGO = (250.5, 34.1, 337.1, 98.6)

# Items table: column edges, physical left → right (the source has no unit column).
_COLS = (
    ("sn", "م.س", "S.N", 33.7),
    ("code", "رقم الصنف", "Product<br>Code", 62.6),
    ("name", "اسم الصنف", "Product Name", 119.0),
    ("qty", "الكميه", "QTY", 243.2),
    ("price", "السعر", "Price", 293.5),
    ("before", "المبلغ الخاضع<br>للضريبة", "Taxable<br>Amount", 344.1),
    ("rate", "نسبة<br>الضريبة", "Tax Rate", 408.9),
    ("vat", "مبلغ<br>الضريبة", "Tax<br>Amount", 452.4),
    ("total", "إجمالى شامل الضريبة", "Total With Tax", 502.7),
)
_TABLE_R = 580.3
_ITEMS_TOP = 335.2
_HEAD_ROW = 28.6             # each of the two header rows
_HEAD_PAD = 8.6              # header row top → text top …
_HEAD_PAD_HIGH = 2.95        # … but the money heads sit high
_HEAD_HIGH = ("before", "rate", "vat", "total")
_HEAD_LH = 12.1
_ROW = 22.15                 # one item row (the closing row too)
_ROW_PAD = 6.3               # row top → text box top, baseline fix applied
_ROW_FONT = 9.99             # S.N, quantity and the money columns
_ROW_FONT_S = 9.0            # code, name and price print a size smaller
_ROW_LH = 1.2
_NAME_SHIFT = 7.6            # the source's name sits 3.8 pt left of its cell's middle
_UNIT_W = 40.0               # «الوحدة», when ticked
_DESC_W = 60.0               # «وصف الصنف», when ticked

# Last-page band: QR frame (left) and totals grid (right), 32.7 pt under the
# closing row — the source's own distance.
_BAND_GAP = 32.7
_QR_BOX = (33.7, 128.9)      # x edges; the frame runs from the band top 84.3 pt down
_QR_BOX_H = 84.3
_QR_L, _QR_DT, _QR_SIZE = 40.0, 1.1, 82.4
QR_PX = _p(_QR_SIZE)
_TOT_X = (141.8, 278.8, 487.6, 581.4)
_TOT_ROWS = (0.0, 16.8, 33.7, 48.8, 63.5, 78.6, 79.6)   # row edges below the band top
_TOT_TEXT = (3.9, 20.7, 37.5, 53.7, 69.1)               # each row's text top
_TOT_FONT = 9.0
_STAMP_H = 72.0
_BAND_H = _ROW + _BAND_GAP + _QR_BOX_H                  # closing row + gap + QR frame

# Page footer, on every page.
_FOOT_TOP = 728.7
_FOOT_RULE = (27.0, 747.3, 582.1, 2.23)
_FOOT_ADDR_TOP = 757.4
_PAGE_BOT = 718.0            # nothing of the rows or the band runs past this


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


def _qty(value: Any) -> str:
    """«40» for a whole quantity, else its own decimals («2.5»)."""
    qty = _dec(value)
    if qty == qty.to_integral_value():
        return f"{int(qty)}"
    return f"{qty.normalize():f}"


def _qty_total(value: Any) -> str:
    """The closing row's quantity, one decimal at least, as the source («95.0»)."""
    qty = _dec(value)
    return f"{qty:.1f}" if qty == qty.quantize(Decimal("0.1")) else f"{qty.normalize():f}"


def _rate(value: Any) -> str:
    return f"{_dec(value if value not in (None, '') else 15):.2f}%"


def _discount(value: Any) -> str:
    """Access prints a nil discount as a bare «0»."""
    return "0" if _dec(value) == 0 else _num(value)


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _date(value: Any) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%d-%m-%Y")
    text = str(value or "")[:10]
    try:
        return datetime.date.fromisoformat(text).strftime("%d-%m-%Y")
    except ValueError:
        return text


def _printed(value: Any) -> str:
    """«30-09-2026 7:26:28 PM» — Access's General Date."""
    if isinstance(value, str) and value:
        return value
    moment = value if isinstance(value, datetime.datetime) else datetime.datetime.now()
    hour = moment.hour % 12 or 12
    return f"{moment:%d-%m-%Y} {hour}:{moment:%M:%S} {'PM' if moment.hour >= 12 else 'AM'}"


def _payment(label: Any) -> str:
    """A cash invoice reads «نقدى», the source's spelling."""
    text = str(label or "").strip()
    return "نقدى" if text in ("نقدي", "نقدى", "نقدا", "نقداً") else text


def _one_line(text: Any) -> str:
    """A stored multi-line address as the source's single line."""
    return " - ".join(part.strip() for part in str(text or "").splitlines() if part.strip())


def _ems(text: str) -> float:
    """Estimated width of ``text`` in ems (see :func:`_fit`)."""
    return sum(0.23 if ch == " " else 0.45 if "؀" <= ch <= "ۿ" else 0.52 for ch in text)


def _fit(text: str, width: float, size: float) -> float:
    """Font size (pt) at which one line of Calibri Bold ``text`` fits ``width`` pt.

    Per glyph: 0.52 em for Latin/digits (Calibri Bold digits are 0.507), 0.45 em
    for joined Arabic (the source's 37-letter seller name runs 0.40), 0.23 em for a
    space — generous, so a line that fits keeps the source size and only a really
    long one shrinks.
    """
    ems = _ems(text)
    if not ems or ems * size <= width:
        return size
    return round(max(size * 0.6, width / ems), 2)


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _box(left: float, top: float, width: float, height: float, body: str = "", style: str = "") -> str:
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'height:{_p(height)}px; {style}">{body}</div>')


def _text(left: float, top: float, width: float, size: float, body: str, *, align: str = "left",
          rtl: bool = False, extra: str = "") -> str:
    """One absolutely placed line whose glyph box top is the source's text top."""
    direction = "rtl" if rtl else "ltr"
    top -= _BASELINE_FIX
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'direction:{direction}; text-align:{align}; font-size:{_p(size)}px; line-height:{_p(size)}px; '
            f'white-space:nowrap; overflow:hidden; {extra}">{body}</div>')


def _rtext(right: float, top: float, width: float, size: float, body: str, **kw) -> str:
    """Right-aligned Arabic whose right edge is the source's ``right``."""
    return _text(right - width, top, width, size, body, align="right", rtl=True, **kw)


def _ctext(centre: float, top: float, width: float, size: float, body: str, **kw) -> str:
    """A value centred on the source's ``centre`` x."""
    return _text(centre - width / 2, top, width, size, body, align="center", **kw)


def _dots(left: float, right: float, top: float) -> str:
    """Access's dotted leader — a run of «.» (1 pt dots) 2.66 pt apart."""
    w, h = _p(right - left), _p(1.0)
    return _box(left, top, right - left, 1.0,
                f'<svg width="{w}" height="{h}" style="display:block;"><line x1="0" y1="{h / 2}" x2="{w}" '
                f'y2="{h / 2}" stroke="{_INK}" stroke-width="{h}" stroke-dasharray="{_p(1.0)} {_p(1.66)}"/></svg>')


def _wrap(left: float, top: float, width: float, size: float, lines: int, body: str, *, rtl: bool,
          align: str) -> str:
    """Up to ``lines`` wrapped lines from the source's text top (long names/addresses)."""
    lh = round(size * 1.05, 2)
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top - _BASELINE_FIX)}px; '
            f'width:{_p(width)}px; max-height:{_p(lh * lines)}px; overflow:hidden; '
            f'direction:{"rtl" if rtl else "ltr"}; text-align:{align}; font-size:{_p(size)}px; '
            f'line-height:{_p(lh)}px; overflow-wrap:anywhere;">{body}</div>')


def _centred_block(centre: float, top: float, left: float, right: float, size: float, text: str) -> str:
    """A value centred on the source's ``centre`` on its one line when it fits; a longer
    one (a full national address) wraps onto up to three lines between its captions
    (``left``–``right``), centred on that line, shrinking only if three lines at the
    source size are not enough — never cut off."""
    width = right - left
    ems = _ems(text)
    if not ems or ems * size <= min(centre - left, right - centre) * 2:
        return _ctext(centre, top, width, size, f"<bdi>{_esc(text)}</bdi>", rtl=True)
    # 0.85 of each line counted as usable: word wrapping leaves ragged ends.
    size = min(size, round(3 * 0.85 * width / ems, 2))
    lines = min(3, -(-int(ems * size * 100) // int(0.85 * width * 100)))
    lh = round(size * 1.05, 2)
    block_top = top + size / 2 - lines * lh / 2
    return _wrap(left, block_top, width, size, 3, _esc(text), rtl=True, align="center")


def _header_html(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    out = []

    # Dashed letterhead frame (Access: 1 pt line, 1.5 pt dashes, 1.5 pt gaps) and the logo slot.
    fl, ft, fr, fb = _FRAME
    w, h = _p(fr - fl), _p(fb - ft)
    half = _p(_RULE) / 2
    out.append(_box(fl, ft, fr - fl, fb - ft,
                    f'<svg width="{w}" height="{h}" style="display:block;">'
                    f'<rect x="{half}" y="{half}" width="{round(w - 2 * half, 2)}" height="{round(h - 2 * half, 2)}" '
                    f'fill="none" stroke="{_INK}" stroke-width="{_p(_RULE)}" '
                    f'stroke-dasharray="{_p(1.5)} {_p(1.5)}"/></svg>'))
    logo = company_logo_data_uri(seller)
    if logo:
        ll, lt, lr, lb = _LOGO
        out.append(_box(ll, lt, lr - ll, lb - lt,
                        f'<img src="{logo}" alt="logo" style="width:100%; height:100%; object-fit:contain; '
                        'display:block;">'))

    # English column (left) and Arabic column (right), the source's own x for each line.
    name_en = str(seller.get("name_en") or seller.get("name") or "")
    name_ar = str(seller.get("name") or "")
    cr, vat = _esc(seller.get("cr")), _esc(seller.get("vat"))
    out.append(_text(34.7, 39.4, 213.0, _fit(name_en, 213.0, 13.97), _esc(name_en)))
    out.append(_text(30.4, 58.8, 30.0, 13.97, "CR :"))
    out.append(_text(66.4, 58.9, 180.0, 13.97, cr))
    out.append(_text(32.8, 81.5, 60.0, 13.97, "VAT NO :"))
    out.append(_text(97.6, 81.6, 150.0, 13.97, vat))
    out.append(_text(32.8, 109.2, 45.0, 11.98, "Adress :"))
    out.append(_wrap(79.6, 108.9, 168.0, 9.99, 2, _esc(_one_line(seller.get("address_en") or seller.get("address"))),
                     rtl=False, align="left"))

    out.append(_rtext(573.3, 39.4, 234.0, _fit(name_ar, 234.0, 13.97), _esc(name_ar)))
    out.append(_rtext(569.5, 58.8, 70.0, 13.97, "سجل تجارى :"))
    out.append(_rtext(497.1, 58.9, 150.0, 13.97, f'<bdi dir="ltr">{cr}</bdi>'))
    out.append(_rtext(572.2, 81.5, 72.0, 13.97, "الرقم الضريبى :"))
    out.append(_rtext(499.6, 81.6, 150.0, 13.97, f'<bdi dir="ltr">{vat}</bdi>'))
    out.append(_rtext(572.0, 109.2, 40.0, 11.98, "العنوان :"))
    out.append(_wrap(339.0, 108.9, 532.8 - 339.0, 9.99, 2, _esc(_one_line(seller.get("address"))),
                     rtl=True, align="right"))

    # Title, underlined.
    out.append(_ctext(308.25, 153.1, 160.0, 15.97, "فاتورة ضريبية", rtl=True))
    out.append(_box(271.5, 166.4, 73.4, 1.03, "", f"background:{_INK};"))

    # Payment method.
    out.append(_text(178.8, 187.7, 80.0, 9.99, "Payment Method"))
    out.append(_ctext(312.95, 187.9, 100.0, 9.99, _esc(_payment(data.get("payment_label"))), rtl=True))
    out.append(_rtext(436.4, 187.7, 60.0, 9.99, "طريقة الدفع :"))
    out.append(_dots(186.8, 431.1, 209.2))

    # Meta rows: EN caption · value · AR caption, a dotted leader under each.
    phone = _esc(customer.get("phone"))
    left_rows = (
        (223.6, "Date :", "التاريخ :", 157.45, _esc(_date(data.get("issue_datetime")))),
        (258.4, "Mobile :", "رقم الجوال :", 155.0, f'<bdi dir="ltr">{phone}</bdi>' if phone else ""),
        (293.1, "Client Vat  :", "رقم ضريبى للعميل :", 153.2, _esc(customer.get("vat"))),
    )
    for top, en, ar, centre, value in left_rows:
        out.append(_text(34.6, top, 60.0, 9.99, en.replace("  ", "&nbsp; ")))
        out.append(_ctext(centre, top + 0.1, 130.0, 9.99, value))
        out.append(_rtext(292.2, top, 80.0, 9.99, ar))
    customer_name = str(customer.get("name") or "")
    address = _one_line(customer.get("address"))
    out.append(_text(323.0, 223.6, 60.0, 9.99, "INvoice No :"))
    out.append(_ctext(452.4, 223.7, 150.0, 9.99, f'<bdi dir="ltr">{_esc(data.get("invoice_number"))}</bdi>'))
    out.append(_rtext(580.5, 223.6, 60.0, 9.99, "رقم الفاتورة :"))
    out.append(_text(323.0, 258.4, 60.0, 9.99, "Client Name :"))
    out.append(_wrap(388.0, 250.7, 142.0, 9.99, 2, _esc(customer_name), rtl=True, align="center"))
    out.append(_rtext(580.5, 258.4, 50.0, 9.99, "اسم العميل :"))
    out.append(_text(323.0, 293.1, 70.0, 9.99, "Client Address :"))
    out.append(_centred_block(462.65, 293.2, 392.0, 525.0, 9.99, address))
    out.append(_rtext(580.4, 293.1, 55.0, 9.99, "عنوان العميل :"))
    for top in (245.3, 279.9, 314.1):
        out.append(_dots(35.1, 294.8, top))
        out.append(_dots(323.1, 582.8, top))
    return "".join(out)


def _footer_html(data: dict[str, Any], index: int, count: int, printed: str) -> str:
    """The report's page footer, on every page."""
    out = [
        _text(40.3, _FOOT_TOP + 0.1, 100.0, 9.99, _esc(printed)),
        _rtext(196.5, _FOOT_TOP, 50.0, 9.99, "تاريخ الطباعة"),
        _ctext(322.6, _FOOT_TOP + 0.3, 120.0, 11.0,
               f"صفحة رقم ( <bdi>{index}</bdi> / <bdi>{count}</bdi> )", rtl=True),
        _rtext(490.7, _FOOT_TOP, 100.0, 9.99, _esc(data.get("printed_by"))),
        _rtext(576.6, _FOOT_TOP, 60.0, 9.99, "طباعة بواسطة :"),
    ]
    rl, rt, rr, rh = _FOOT_RULE
    out.append(_box(rl, rt, rr - rl, rh, "", f"background:{_INK};"))
    out.append(_text(34.6, _FOOT_ADDR_TOP, 40.0, 9.99, "العنوان :", rtl=True))
    out.append(_rtext(576.5, _FOOT_ADDR_TOP, 60.0, 9.99, "أرقام التواصل :"))
    return "".join(out)


def _columns(show_unit: bool, show_desc: bool) -> list[tuple[str, str, str, float]]:
    """(key, Arabic head, English head, width pt), physical left → right."""
    edges = [c[3] for c in _COLS] + [_TABLE_R]
    out = []
    for i, (key, ar, en, _x) in enumerate(_COLS):
        width = edges[i + 1] - edges[i]
        if key == "name":
            width -= (_UNIT_W if show_unit else 0) + (_DESC_W if show_desc else 0)
            out.append((key, ar, en, width))
            if show_desc:
                out.append(("pdesc", "وصف الصنف", "Description", _DESC_W))
            if show_unit:
                out.append(("unit", "الوحدة", "Unit", _UNIT_W))
            continue
        out.append((key, ar, en, width))
    return out


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row height in pt: a long name (or description) wraps and grows the row."""
    def grow(text: str, width: float) -> float:
        px = row_height(text, base=_p(_ROW), width_px=_p(width - 4 - _NAME_SHIFT), font_px=_p(_ROW_FONT_S),
                        line_height=_ROW_LH, chrome=_p(_ROW - _ROW_FONT_S * _ROW_LH))
        return px / _SCALE
    h = grow(str(line.get("name") or ""), widths["name"])
    if "pdesc" in widths:
        h = max(h, grow(str(line.get("print_description") or ""), widths["pdesc"] + _NAME_SHIFT))
    return h


def _stamp_uri(data: dict[str, Any]) -> str:
    return company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""


def _stamp_room(data: dict[str, Any]) -> float:
    """Extra height the stamp needs above the totals beyond the source's 32.7 pt gap."""
    return max(0.0, 3.0 + _STAMP_H - _BAND_GAP) if _stamp_uri(data) else 0.0


def _band_html(data: dict[str, Any], top: float) -> str:
    """QR frame (left) · totals grid (right) · stamp above the figures; ``top`` in pt."""
    out = []
    ql, qr_ = _QR_BOX
    out.append(_box(ql, top, qr_ - ql, _QR_BOX_H, "",
                    f"box-sizing:border-box; border:{_p(_RULE)}px solid {_GRID};"))
    qr_uri = qr_vector_data_uri(data.get("qr_payload"))
    if qr_uri:
        out.append(_box(_QR_L, top + _QR_DT, _QR_SIZE, _QR_SIZE,
                        f'<img src="{qr_uri}" alt="QR" style="width:{QR_PX}px; height:{QR_PX}px; '
                        'display:block; background:#ffffff;">'))

    totals = data.get("totals") or {}
    rows = (
        ("Total", "الإجمالى", _num(totals.get("subtotal", 0))),
        ("Total Discount", "إجمالى الخصومات", _discount(totals.get("discount", 0))),
        ("Total Taxable Amount", "الإجمالى الخاضع للضريبة", _num(totals.get("taxable", totals.get("subtotal", 0)))),
        ("Total Tax", "إجمالى الضريبة", _num(totals.get("vat", 0))),
        ("Total With Tax", "الإجمالى شامل الضريبة", _num(totals.get("total", 0))),
    )
    x0, x1, x2, x3 = _TOT_X
    trs = "".join(
        f'<tr style="height:{_p(_TOT_ROWS[i + 1] - _TOT_ROWS[i])}px;">'
        f'<td class="en" style="padding-top:{_p(_TOT_TEXT[i] - _TOT_ROWS[i] - _BASELINE_FIX)}px;">{en}</td>'
        f'<td class="amt" style="padding-top:{_p(_TOT_TEXT[i] - _TOT_ROWS[i] - _BASELINE_FIX)}px;">{amt}</td>'
        f'<td class="ar" style="padding-top:{_p(_TOT_TEXT[i] - _TOT_ROWS[i] - _BASELINE_FIX)}px;">{ar}</td></tr>'
        for i, (en, ar, amt) in enumerate(rows)
    )
    out.append(f'<table class="tot" style="left:{_p(x0)}px; top:{_p(top)}px; width:{_p(x3 - x0)}px;">'
               f'<colgroup><col style="width:{_p(x1 - x0)}px"><col style="width:{_p(x2 - x1)}px"><col></colgroup>'
               f'{trs}</table>')

    stamp = _stamp_uri(data)
    if stamp:
        out.append(_box(x1, top - 3.0 - _STAMP_H, x3 - x1, _STAMP_H,
                        f'<img src="{stamp}" alt="stamp" style="width:100%; height:100%; object-fit:contain; '
                        f'object-position:right center; display:block; filter:{_STAMP_FILTER};">')
                   .replace("<div ", '<div data-company-stamp="1" ', 1))
    return "".join(out)


def build_invoice_html_v39(data: dict[str, Any]) -> str:
    """Build «الفتج2» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    cols = _columns(bool(data.get("show_unit")), bool(data.get("show_description")))
    widths = {k: w for k, _a, _e, w in cols}
    header = _header_html(data)
    printed = _printed(data.get("printed_at"))

    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)
    # Access top-aligns the money heads 2.95 pt down and the others 8.6 pt down.
    hb = {k: ' class="hb"' if k in _HEAD_HIGH else "" for k, *_r in cols}
    # A two-line head runs past its row's foot, as «Product Code» does in the source; the
    # fixed-height box keeps that from growing the row.
    head = ('<tr class="ha">' + "".join(f'<th dir="rtl"{hb[k]}><div class="hc">{ar}</div></th>'
                                        for k, ar, _e, _w in cols) + "</tr>"
            '<tr class="he">' + "".join(f'<th{hb[k]}><div class="hc">{en}</div></th>'
                                        for k, _a, en, _w in cols) + "</tr>")

    def row(line: dict[str, Any], index: int) -> str:
        cells = {
            "sn": str(index),
            "code": f'<bdi dir="ltr">{_esc(line.get("code"))}</bdi>',
            "name": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "unit": _esc(line.get("unit")),
            "qty": _qty(line.get("qty")),
            "price": _num(line.get("price")),
            "before": _num(line.get("before")),
            "rate": _rate(line.get("vat_rate")),
            "vat": _num(line.get("vat_amount")),
            "total": _num(line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))),
        }
        return f'<tr class="item" style="height:{_p(_row_h(line, widths))}px;">' + "".join(
            f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in cols) + "</tr>"

    totals = data.get("totals") or {}
    sums = {
        "qty": _qty_total(sum((_dec(ln.get("qty")) for ln in lines), Decimal(0))),
        "before": _num(totals.get("subtotal", 0)),
        "vat": _num(totals.get("vat", 0)),
        "total": _num(totals.get("total", 0)),
    }
    closing = (f'<tr class="sum" style="height:{_p(_ROW)}px;">'
               + "".join(f'<td class="c-{k}">{sums.get(k, "")}</td>' for k, *_r in cols) + "</tr>")

    rows_top = _ITEMS_TOP + 2 * _HEAD_ROW
    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=_PAGE_BOT - rows_top,
                     budget_last=_PAGE_BOT - rows_top - _BAND_H - _stamp_room(data))
    count = len(pages)
    sheets = []
    first = 1
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        body = "".join(row(ln, first + i) for i, ln in enumerate(page_lines))
        band = ""
        if last:
            band_top = rows_top + sum(_row_h(ln, widths) for ln in page_lines) + _ROW + _BAND_GAP
            band = _band_html(data, band_top)
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
  <table class="items" style="left:{_p(_COLS[0][3])}px; top:{_p(_ITEMS_TOP)}px;">
    <colgroup>{colgroup}</colgroup>
    <thead>{head}</thead>
    <tbody>{body}{closing if last else ""}</tbody>
  </table>
{band}
{_footer_html(data, index, count, printed)}
</div>""")
        first += len(page_lines)

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_FONT}; font-weight:700; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  .sheet div {{ font-weight:700; }}
  bdi {{ unicode-bidi:isolate; }}
  table {{ border-collapse:collapse; position:absolute; table-layout:fixed; direction:ltr; }}
  .items {{ width:{_p(_TABLE_R - _COLS[0][3])}px; }}
  .items th {{ box-sizing:border-box; height:{_p(_HEAD_ROW)}px; padding:{_p(_HEAD_PAD - _BASELINE_FIX)}px 1px 0;
              background:{_SHADE}; border:{_p(_RULE)}px solid {_GRID}; font-size:{_p(9.99)}px;
              line-height:{_p(_HEAD_LH)}px; font-weight:700; text-align:center; vertical-align:top;
              white-space:nowrap; }}
  .items th.hb {{ padding-top:{_p(_HEAD_PAD_HIGH - _BASELINE_FIX)}px; }}
  .items th .hc {{ height:{_p(_HEAD_ROW - _HEAD_PAD - _RULE)}px; overflow:visible; }}
  .items th.hb .hc {{ height:{_p(_HEAD_ROW - _HEAD_PAD_HIGH - _RULE)}px; }}
  .items td {{ box-sizing:border-box; vertical-align:top; padding:{_p(_ROW_PAD)}px {_p(2)}px 0;
              border:{_p(_RULE)}px solid {_GRID}; font-size:{_p(_ROW_FONT)}px;
              line-height:{_p(_ROW_FONT * _ROW_LH)}px; text-align:center; white-space:nowrap; overflow:hidden; }}
  .items tr.item td {{ border-bottom-width:{_p(_ROW_RULE)}px; }}
  .items td.c-code, .items td.c-name, .items td.c-price, .items td.c-pdesc, .items td.c-unit {{
              font-size:{_p(_ROW_FONT_S)}px; line-height:{_p(_ROW_FONT_S * _ROW_LH)}px; }}
  .items td.c-name, .items td.c-pdesc {{ direction:rtl; white-space:normal; overflow-wrap:anywhere; }}
  .items td.c-name {{ padding-left:0; padding-right:{_p(_NAME_SHIFT)}px; }}
  .items td.c-code {{ white-space:normal; overflow-wrap:anywhere; }}
  .items tr.sum td {{ background:{_SHADE}; padding-top:{_p(7.0 - _BASELINE_FIX)}px; font-size:{_p(8.98)}px;
                     line-height:{_p(8.98 * _ROW_LH)}px; }}
  .items tr.sum td.c-qty {{ font-size:{_p(8.0)}px; }}
  .tot td {{ box-sizing:border-box; vertical-align:top; border:{_p(_RULE)}px solid {_GRID};
            font-size:{_p(_TOT_FONT)}px; line-height:{_p(_TOT_FONT)}px; white-space:nowrap; overflow:hidden;
            padding-bottom:0; }}
  .tot td.en {{ text-align:left; padding-left:{_p(1.4)}px; }}
  .tot td.amt {{ text-align:center; background:{_SHADE}; }}
  .tot td.ar {{ text-align:right; direction:rtl; padding-right:{_p(0.6)}px; }}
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


__all__ = ["build_invoice_html_v39", "QR_PX"]
