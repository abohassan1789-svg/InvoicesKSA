"""«نموذج الذهب» — a replica of the gold tax invoice the user supplied on 2026-10-30
(شركة أصداف لانا للمعادن الثمينة → شركة المميزة للذهب والمجوهرات, invoice 317,
one US-Letter page printed from a Microsoft Access report).

A *layout* replica, like «الفتج2» (v39): the seller (Arabic/English name, address,
CR, mobile, VAT, logo), the buyer, the items, the totals, the QR and the stamp come
live from the shared ``data`` dict; every caption is the source's own, spellings
included («سجل تجارى», «الرقم الضريبى», «الإجمالى», «Summary TransctionS»).

A gold invoice is an ordinary invoice read differently (user, 2026-10-30): the
line's quantity is its weight («الوزن / WEIGHT»), its unit price the making charge
(«الأجور / MK-Charge») and its pre-VAT amount = weight × charge («صافى القيمة /
Total AMT»). The only new field is the line's karat («العيار / PURITY»,
``line["karat"]``: 21K / 18K / 22K / 24K), and the closing «الملخص» table sums the
weight per karat.

Numbers as the source prints them: the row's money with one decimal
(«493,294.9»), the totals with two («493,294.86»), the karat summary as a plain
number («1015.01»). Exception, on purpose: a weight with more than one decimal
keeps them («1,015.01», not the source's «1,015.0») — a gold weight must never
print rounded; the charge keeps up to two («480.27» for a price solved to 6 dp).

What the program has no data for, and how it prints:

* «جوال / Mobile» is the seller's stored phone (blank when there is none);
* the source's «التاريخ» reads «12-01-263» (an Access format glitch); here the
  invoice date as dd-mm-yyyy, «الوقت» its time;
* a header-level discount adds «الخصم» and «الإجمالى بعد الخصم» rows to the
  totals (the source has none);
* the stamp, which the source does not have, sits between the totals and the QR
  when «إظهار الختم» is ticked;
* «الوحدة» (``show_unit``) and «وصف الصنف» (``show_description``) are columns of
  their own left of «الصنف», carved out of it.

Geometry is measured from the source with PyMuPDF. The source is US Letter
(612 × 792 pt), the same sheet as ours, so a length in points is ×4/3 px with no
offset. The QR (90.6 pt) is the source's own size and place («الإطارات قد
الإطارات»). The rows paginate (:mod:`invoice_pagination`); the header repeats on
every page and the totals, QR and karat summary follow the last row of the last.

Font as the source: Arial Bold (a Windows system face, Arabic included). The
riyal sign beside each total is the source's own image (``gold_riyal_symbol.png``).
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import paginate, row_height, sheet_style
from app.ui.screens.saudi_invoice_print import (
    _STAMP_FILTER,
    _asset_data_uri,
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


_FONT = "'Arial',sans-serif"
_INK = "#000000"
_HEAD_INK = "#2f3699"        # the items table's column titles
_GRID = "#242732"            # the karat summary's rules (Access dark slate)
_SHADE = "#ebf6f9"           # label cells, title boxes, totals captions
_HEAD_SHADE = "#e2f2f6"      # the items table's head
_RULE = 1.0                  # Access's hairline, pt
_ASC_FIX = 0.0585            # Arial: glyph-box top sits this × size under a line box of line-height 1

# Letterhead: logo slot, the two columns' value boxes.
_LOGO = (243.3, 41.3, 356.9, 148.5)
_EN_L, _EN_R = 27.6, 240.0           # English column (the name may run to the logo)
_EN_VAL_L = 85.2
_AR_R = 581.4
_AR_VAL_R = 511.3
_AR_NAME_W = 222.0                    # 359.4 → 581.4, the source's address box

# Title and payment boxes.
_TITLE_BOX = (199.6, 170.0, 395.1, 190.8)
_PAY_BOX = (199.6, 195.8, 395.1, 216.5)

# Customer grid (right) and date grid (left): x edges, row y edges.
_CUST_X = (264.4, 509.8, 582.8)
_CUST_ROWS = ((234.6, 264.4), (263.4, 284.1), (283.7, 304.3))
_META_X = (48.1, 120.2, 199.8, 244.0)
_META_ROWS = ((256.2, 277.0), (276.2, 297.0), (292.0, 312.8))   # the source's rows overlap

# Items table: column edges, physical left → right.
_COLS = (
    ("total", "السعر الإجمالى", "Total Price", 29.7),
    ("vat", "الضرائب", "Taxes", 116.75),
    ("before", "صافى القيمة", "Total AMT", 174.45),
    ("price", "الأجور", "MK-Charge", 239.35),
    ("qty", "الوزن", "WEIGHT", 304.2),
    ("karat", "العيار", "PURITY", 354.65),
    ("name", "الصنف", "Item", 405.05),
    ("sn", "#", "", 549.1),
)
_TABLE_R = 578.4
_ITEMS_TOP = 328.0
_HEAD_H = 43.3               # 328.0 → 371.3
_HEAD_AR_TOP = 335.1
_HEAD_EN_TOP = 346.9
_HEAD_SN_TOP = 343.8
_HEAD_FONT = 10.01
_ROW = 26.0                  # one item row, 370.4 → 396.4
_ROW_TOP = 7.3               # row top → glyph-box top
_ROW_FONT = 11.0
_ROW_LH = 1.15
_UNIT_W = 34.0               # «الوحدة», when ticked
_DESC_W = 52.0               # «وصف الصنف», when ticked
_BORROW = 16.0               # … «السعر الإجمالى» (87 pt, roomy) lends this much to «الصنف»

# Last-page band, measured from the items table's foot (396.4).
_TOT_GAP = 2.3               # → totals grid top 398.7
_TOT_X = (29.7, 63.2, 156.6, 279.7)
_TOT_ROW = 25.05
_TOT_AMT_FONT, _TOT_AMT_TOP = 14.0, 2.8
_TOT_CAP_FONT, _TOT_CAP_TOP = 11.0, 3.0
_RIYAL_W, _RIYAL_H, _RIYAL_DX, _RIYAL_DT = 16.1, 17.9, 7.8, 2.6
_QR_L, _QR_DT, _QR_SIZE = 481.1, 9.9, 90.6
QR_PX = _p(_QR_SIZE)
_SUM_CAP_DT = 90.4           # «Summary TransctionS / الملخص», 486.8
_SUM_TOP_DT = 109.9          # karat grid top, 506.3
_SUM_X = (33.7, 91.85, 150.8, 214.5, 287.0)
_SUM_HEAD_H, _SUM_ROW_H = 14.9, 21.7
_KARATS = ("18K", "21K", "22K", "24K")
_STAMP = (300.0, 6.0, 160.0, 78.0)    # left, top below the grid's top, width, height
_PAGE_BOT = 765.0            # nothing of the rows or the band runs past this


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _num(value: Any) -> str:
    """The totals' «493,294.86»."""
    return f"{_dec(value).quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"


def _num1(value: Any) -> str:
    """A row's money, one decimal like the source («493,294.9»)."""
    return f"{_dec(value).quantize(Decimal('0.1'), ROUND_HALF_UP):,.1f}"


def _measure(value: Any) -> str:
    """Weight / charge: one decimal at least («1,015.0»), every real decimal kept («1,015.01»)."""
    qty = _dec(value)
    places = max(1, -qty.normalize().as_tuple().exponent) if qty else 1
    return f"{qty:,.{min(places, 6)}f}"


def _charge(value: Any) -> str:
    """Making charge: one decimal at least («486.0»), at most two («480.27»)."""
    charge = _dec(value).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return f"{charge:,.1f}" if charge == charge.quantize(Decimal("0.1")) else f"{charge:,.2f}"


def _plain(value: Any) -> str:
    """The karat summary's general number: no grouping, no trailing zeros («1015.01»)."""
    qty = _dec(value)
    return f"{int(qty)}" if qty == qty.to_integral_value() else f"{qty.normalize():f}"


def _rate(value: Any) -> str:
    return f"{_dec(value if value not in (None, '') else 15).normalize():f}%"


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _moment(value: Any) -> datetime.datetime | None:
    if isinstance(value, datetime.datetime):
        return value
    if isinstance(value, datetime.date):
        return datetime.datetime.combine(value, datetime.time())
    try:
        return datetime.datetime.fromisoformat(str(value or ""))
    except ValueError:
        return None


def _date(value: Any) -> str:
    moment = _moment(value)
    return moment.strftime("%d-%m-%Y") if moment else str(value or "")[:10]


def _time(value: Any) -> str:
    moment = _moment(value)
    return moment.strftime("%H:%M:%S") if moment and isinstance(value, datetime.datetime) else ""


def _payment(label: Any) -> str:
    """The title-box wording: a cash invoice reads «نقدية», a credit one «آجلة»."""
    text = str(label or "").strip()
    if text in ("نقدي", "نقدى", "نقدا", "نقداً", "نقدية"):
        return "نقدية"
    if text in ("آجل", "اجل", "آجلة"):
        return "آجلة"
    return text


def _karat(value: Any) -> str:
    return str(value or "").strip().upper()


def _one_line(text: Any) -> str:
    """A stored multi-line address as the source's single line."""
    return " - ".join(part.strip() for part in str(text or "").splitlines() if part.strip())


def _ems(text: str) -> float:
    """Estimated width of ``text`` in ems of Arial Bold (see :func:`_fit`)."""
    return sum(0.28 if ch == " " else 0.5 if "؀" <= ch <= "ۿ" else 0.6 for ch in text)


def _fit(text: str, width: float, size: float) -> float:
    """Font size (pt) at which one line of ``text`` fits ``width`` pt (never under 60%)."""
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


def _frame(left: float, top: float, right: float, bottom: float, fill: str = "#ffffff") -> str:
    """An Access rectangle: 1 pt black border drawn inside its outer edges."""
    return _box(left, top, right - left, bottom - top, "",
                f"box-sizing:border-box; border:{_p(_RULE)}px solid {_INK}; background:{fill};")


def _text(left: float, top: float, width: float, size: float, body: str, *, align: str = "left",
          rtl: bool = False, extra: str = "") -> str:
    """One absolutely placed line whose glyph box top is the source's text top."""
    top += _ASC_FIX * size
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'direction:{"rtl" if rtl else "ltr"}; text-align:{align}; font-size:{_p(size)}px; '
            f'line-height:{_p(size)}px; white-space:nowrap; overflow:hidden; {extra}">{body}</div>')


def _rtext(right: float, top: float, width: float, size: float, body: str, **kw) -> str:
    """Right-aligned Arabic whose right edge is the source's ``right``."""
    return _text(right - width, top, width, size, body, align="right", rtl=True, **kw)


def _ctext(left: float, right: float, top: float, size: float, body: str, **kw) -> str:
    """A value centred between ``left`` and ``right``."""
    return _text(left, top, right - left, size, body, align="center", **kw)


def _wrap(left: float, top: float, width: float, size: float, lines: int, body: str, *, rtl: bool,
          align: str) -> str:
    """Up to ``lines`` wrapped lines from the source's text top (long names/addresses)."""
    lh = round(size * 1.08, 2)
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; '
            f'width:{_p(width)}px; max-height:{_p(lh * lines)}px; overflow:hidden; '
            f'direction:{"rtl" if rtl else "ltr"}; text-align:{align}; font-size:{_p(size)}px; '
            f'line-height:{_p(lh)}px; overflow-wrap:anywhere;">{body}</div>')


def _flow(left: float, top: float, width: float, size: float, text: str, *, rtl: bool, align: str,
          lines: int = 2) -> str:
    """One line at the source size when it fits; else wrapped onto ``lines`` lines."""
    if _ems(text) * size <= width:
        return _text(left, top, width, size, _esc(text), align=align, rtl=rtl)
    return _wrap(left, top, width, size, lines, _esc(text), rtl=rtl, align=align)


def _header_html(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    out = []

    logo = company_logo_data_uri(seller)
    if logo:
        ll, lt, lr, lb = _LOGO
        out.append(_box(ll, lt, lr - ll, lb - lt,
                        f'<img src="{logo}" alt="logo" style="width:100%; height:100%; object-fit:contain; '
                        'display:block;">'))

    # English column (left): name · address · C.R · Mobile · VAT NO.
    name_en = str(seller.get("name_en") or seller.get("name") or "")
    address_en = _one_line(seller.get("address_en") or seller.get("address"))
    cr, vat, phone = (_esc(seller.get(k)) for k in ("cr", "vat", "phone"))
    out.append(_text(27.7, 32.8, _EN_R - 27.7, _fit(name_en, _EN_R - 27.7, 11.98), _esc(name_en)))
    out.append(_flow(_EN_L, 55.7, _EN_R - _EN_L, 10.97, address_en, rtl=False, align="left"))
    out.append(_text(27.5, 79.4, 50.0, 11.98, "C.R"))
    out.append(_text(_EN_VAL_L, 80.8, 126.0, 10.97, cr))
    out.append(_text(27.5, 96.1, 50.0, 11.98, "Mobile"))
    out.append(_text(_EN_VAL_L, 97.6, 126.0, 10.97, phone))
    out.append(_text(29.0, 113.1, 50.0, 11.98, "VAT NO"))
    out.append(_text(_EN_VAL_L, 113.1, 126.0, 10.97, vat))

    # Arabic column (right): name · address · سجل تجارى · جوال · الرقم الضريبى.
    name_ar = str(seller.get("name") or "")
    out.append(_rtext(_AR_R, 32.8, _AR_NAME_W, _fit(name_ar, _AR_NAME_W, 11.98), _esc(name_ar)))
    out.append(_flow(_AR_R - _AR_NAME_W, 55.7, _AR_NAME_W - 0.6, 10.97, _one_line(seller.get("address")),
                     rtl=True, align="right"))
    out.append(_rtext(580.9, 79.4, 60.0, 11.98, "سجل تجارى"))
    out.append(_rtext(_AR_VAL_R, 80.8, 95.0, 10.97, f'<bdi dir="ltr">{cr}</bdi>'))
    out.append(_rtext(580.9, 96.1, 40.0, 11.98, "جوال"))
    out.append(_rtext(_AR_VAL_R, 97.6, 95.0, 10.97, f'<bdi dir="ltr">{phone}</bdi>' if phone else ""))
    out.append(_rtext(581.1, 113.1, 64.0, 11.98, "الرقم الضريبى"))
    out.append(_rtext(_AR_VAL_R, 114.6, 95.0, 10.97, f'<bdi dir="ltr">{vat}</bdi>'))

    # Title and payment boxes.
    for (l, t, r, b), body, top in ((_TITLE_BOX, "فاتورة ضريبية", 171.4),
                                    (_PAY_BOX, _esc(_payment(data.get("payment_label"))), 197.2)):
        out.append(_frame(l, t, r, b, _SHADE))
        out.append(_ctext(l, r, top, 13.97, body, rtl=True))

    # Customer grid: shaded caption cell (right) · value cell.
    vx0, vx1, vx2 = _CUST_X
    for top, bottom in _CUST_ROWS:
        out.append(_frame(vx0, top, vx1 + _RULE, bottom))
        out.append(_frame(vx1, top, vx2, bottom, _SHADE))
    out.append(_rtext(581.6, 239.0, 70.0, 9.0, "اسم العميل"))
    out.append(_text(512.0, 249.8, 69.4, 9.0, "Customer Name", align="right"))
    out.append(_rtext(581.6, 267.7, 70.0, 9.0, "العنوان"))
    out.append(_rtext(581.6, 288.0, 70.0, 9.0, "الرقم الضريبى"))
    name = str(customer.get("name") or "")
    vw = vx1 - vx0 - 6.0
    out.append(_flow(vx0 + 3.0, 240.5, vw, 9.99, name, rtl=True, align="center"))
    address = _one_line(customer.get("address"))
    out.append(_ctext(vx0 + 3.0, vx1 - 3.0, 268.6, _fit(address, vw, 9.99), f"<bdi>{_esc(address)}</bdi>",
                      rtl=True))
    out.append(_ctext(vx0 + 3.0, vx1 - 3.0, 288.0, 9.99, _esc(customer.get("vat"))))

    # Date grid: EN caption (shaded) · value · AR caption (shaded), the source's overlapping rows.
    mx0, mx1, mx2, mx3 = _META_X
    issued = data.get("issue_datetime")
    rows = (
        ("Date", "التاريخ", _esc(_date(issued)), 260.6),
        ("Time", "الوقت", _esc(_time(issued)), 280.6),
        ("Invoice N#", "رقم الفاتورة", f'<bdi dir="ltr">{_esc(data.get("invoice_number"))}</bdi>', 296.5),
    )
    for (top, bottom), (en, ar, value, text_top) in zip(_META_ROWS, rows):
        out.append(_frame(mx0, top, mx1 + _RULE, bottom, _SHADE))
        out.append(_frame(mx1, top, mx2 + _RULE, bottom))
        out.append(_frame(mx2, top, mx3, bottom, _SHADE))
        out.append(_text(49.7, text_top, 70.0, 9.0, en))
        out.append(_ctext(mx1, mx2 + _RULE, text_top, 9.99, value))
        out.append(_text(201.3, text_top, 42.0, 9.0, ar, rtl=True, align="left"))
    return "".join(out)


def _columns(show_unit: bool, show_desc: bool) -> list[tuple[str, str, str, float]]:
    """(key, Arabic head, English head, width pt), physical left → right."""
    edges = [c[3] for c in _COLS] + [_TABLE_R]
    borrow = _BORROW if show_unit or show_desc else 0.0
    out = []
    for i, (key, ar, en, _x) in enumerate(_COLS):
        width = edges[i + 1] - edges[i]
        if key == "total":
            width -= borrow
        if key == "name":
            if show_unit:
                out.append(("unit", "الوحدة", "Unit", _UNIT_W))
            if show_desc:
                out.append(("pdesc", "وصف الصنف", "Description", _DESC_W))
            width += borrow - (_UNIT_W if show_unit else 0) - (_DESC_W if show_desc else 0)
        out.append((key, ar, en, width))
    return out


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row height in pt: a long name (or description) wraps and grows the row."""
    def grow(text: str, width: float) -> float:
        px = row_height(text, base=_p(_ROW), width_px=_p(width - 6), font_px=_p(_ROW_FONT),
                        line_height=_ROW_LH, chrome=_p(_ROW - _ROW_FONT * _ROW_LH))
        return px / _SCALE
    h = grow(str(line.get("name") or ""), widths["name"])
    if "pdesc" in widths:
        h = max(h, grow(str(line.get("print_description") or ""), widths["pdesc"]))
    return h


def _totals_rows(data: dict[str, Any], lines: list[dict[str, Any]]) -> list[tuple[str, str]]:
    totals = data.get("totals") or {}
    rate = next((ln.get("vat_rate") for ln in lines if ln.get("vat_rate") not in (None, "")), 15)
    rows = [("الإجمالى غير شامل الضريبة", _num(totals.get("subtotal", 0)))]
    if _dec(totals.get("discount")) > 0:
        rows += [("الخصم", _num(totals.get("discount"))),
                 ("الإجمالى بعد الخصم", _num(totals.get("taxable", 0)))]
    rows += [(f"إجمالى الضريبة {_rate(rate)[:-1]} %", _num(totals.get("vat", 0))),
             ("إجمالى المبلغ المستحق", _num(totals.get("total", 0)))]
    return rows


def _band_h(data: dict[str, Any], lines: list[dict[str, Any]]) -> float:
    """Height of the last-page band below the items table (totals, QR, karat summary)."""
    extra = (len(_totals_rows(data, lines)) - 3) * _TOT_ROW
    return _SUM_TOP_DT + _SUM_HEAD_H + _SUM_ROW_H + extra


def _band_html(data: dict[str, Any], lines: list[dict[str, Any]], foot: float) -> str:
    """Totals grid (left) · QR (right) · «الملخص» karat table; ``foot`` = items table foot, pt."""
    out = []
    top = foot + _TOT_GAP
    x0, x1, x2, x3 = _TOT_X
    riyal = _asset_data_uri("gold_riyal_symbol.png")
    rows = _totals_rows(data, lines)
    for i, (caption, amount) in enumerate(rows):
        rt = top + i * _TOT_ROW
        rb = rt + _TOT_ROW + _RULE
        out.append(_frame(x0, rt, x1 + _RULE, rb))
        out.append(_frame(x1, rt, x2 + _RULE, rb))
        out.append(_frame(x2, rt, x3, rb, _SHADE))
        out.append(_box(x0 + _RIYAL_DX, rt + _RIYAL_DT, _RIYAL_W, _RIYAL_H,
                        f'<img src="{riyal}" alt="SAR" style="width:100%; height:100%; display:block;">'))
        out.append(_ctext(x1, x2 + _RULE, rt + _TOT_AMT_TOP, _TOT_AMT_FONT, amount))
        out.append(_ctext(x2, x3, rt + _TOT_CAP_TOP, _TOT_CAP_FONT, caption, rtl=True))
    extra = (len(rows) - 3) * _TOT_ROW

    qr_uri = qr_vector_data_uri(data.get("qr_payload"))
    if qr_uri:
        out.append(_box(_QR_L, foot + _QR_DT, _QR_SIZE, _QR_SIZE,
                        f'<img src="{qr_uri}" alt="QR" style="width:{QR_PX}px; height:{QR_PX}px; '
                        'display:block; background:#ffffff;">'))

    stamp = company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""
    if stamp:
        sl, st, sw, sh = _STAMP
        out.append(_box(sl, top + st, sw, sh,
                        f'<img src="{stamp}" alt="stamp" style="width:100%; height:100%; object-fit:contain; '
                        f'display:block; filter:{_STAMP_FILTER};">')
                   .replace("<div ", '<div data-company-stamp="1" ', 1))

    # «الملخص»: the weight of every karat.
    out.append(_text(34.7, foot + _SUM_CAP_DT + extra, 200.0, 11.0, "Summary TransctionS / الملخص"))
    weights = {k: Decimal(0) for k in _KARATS}
    for ln in lines:
        karat = _karat(ln.get("karat"))
        if karat in weights:
            weights[karat] += _dec(ln.get("qty"))
    st = foot + _SUM_TOP_DT + extra
    cells = []
    for i, karat in enumerate(_KARATS):
        l, r = _SUM_X[i], _SUM_X[i + 1]
        cells.append(_box(l, st, r - l, _SUM_HEAD_H + _RULE, "",
                          f"box-sizing:border-box; border:{_p(_RULE)}px solid {_GRID}; background:{_SHADE};"))
        cells.append(_box(l, st + _SUM_HEAD_H, r - l, _SUM_ROW_H + _RULE, "",
                          f"box-sizing:border-box; border:{_p(_RULE)}px solid {_GRID}; background:#ffffff;"))
        cells.append(_ctext(l, r, st + 1.6, 11.0, karat))
        if weights[karat]:
            cells.append(_ctext(l, r, st + 18.7, 12.01, _plain(weights[karat])))
    out += cells
    return "".join(out)


def build_invoice_html_v40(data: dict[str, Any]) -> str:
    """Build «نموذج الذهب» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    cols = _columns(bool(data.get("show_unit")), bool(data.get("show_description")))
    widths = {k: w for k, _a, _e, w in cols}
    header = _header_html(data)

    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)
    head = "<tr>" + "".join(
        f'<th class="c-{k}"><div class="ar">{ar}</div><div class="en">{en}</div></th>' if k != "sn"
        else f'<th class="c-sn"><div class="sn">{ar}</div></th>'
        for k, ar, en, _w in cols) + "</tr>"

    def row(line: dict[str, Any], index: int) -> str:
        cells = {
            "sn": str(index),
            "name": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "unit": _esc(line.get("unit")),
            "karat": _esc(_karat(line.get("karat")).lower()),
            "qty": _measure(line.get("qty")),
            "price": _charge(line.get("price")),
            "before": _num1(line.get("before")),
            "vat": _rate(line.get("vat_rate")),
            "total": _num1(line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))),
        }
        return f'<tr class="item" style="height:{_p(_row_h(line, widths))}px;">' + "".join(
            f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in cols) + "</tr>"

    rows_top = _ITEMS_TOP + _HEAD_H - _RULE
    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=_PAGE_BOT - rows_top,
                     budget_last=_PAGE_BOT - rows_top - _band_h(data, lines))
    count = len(pages)
    sheets = []
    first = 1
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        body = "".join(row(ln, first + i) for i, ln in enumerate(page_lines))
        band = ""
        if last:
            foot = rows_top + sum(_row_h(ln, widths) for ln in page_lines)
            band = _band_html(data, lines, foot)
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
  <table class="items" style="left:{_p(_COLS[0][3])}px; top:{_p(_ITEMS_TOP)}px;">
    <colgroup>{colgroup}</colgroup>
    <thead>{head}</thead>
    <tbody>{body}</tbody>
  </table>
{band}
</div>""")
        first += len(page_lines)

    asc = round(_ASC_FIX * _ROW_FONT, 2)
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
  .items th {{ box-sizing:border-box; height:{_p(_HEAD_H)}px; padding:0; background:{_HEAD_SHADE};
              border:{_p(_RULE)}px solid {_INK}; color:{_HEAD_INK}; font-size:{_p(_HEAD_FONT)}px;
              line-height:{_p(_HEAD_FONT)}px; font-weight:700; text-align:center; vertical-align:top;
              white-space:nowrap; overflow:hidden; }}
  .items th .ar {{ direction:rtl; margin-top:{_p(_HEAD_AR_TOP - _ITEMS_TOP - _RULE + _ASC_FIX * _HEAD_FONT)}px; }}
  .items th .en {{ margin-top:{_p(_HEAD_EN_TOP - _HEAD_AR_TOP - _HEAD_FONT)}px; }}
  .items th .sn {{ margin-top:{_p(_HEAD_SN_TOP - _ITEMS_TOP - _RULE + _ASC_FIX * _HEAD_FONT)}px; }}
  .items td {{ box-sizing:border-box; vertical-align:top;
              padding:{_p(_ROW_TOP - _RULE - (_ROW_LH - 1) * _ROW_FONT / 2 + asc)}px {_p(2)}px 0;
              border:{_p(_RULE)}px solid {_INK}; font-size:{_p(_ROW_FONT)}px;
              line-height:{_p(_ROW_FONT * _ROW_LH)}px; text-align:center; white-space:nowrap; overflow:hidden; }}
  .items td.c-name, .items td.c-pdesc {{ direction:rtl; white-space:normal; overflow-wrap:anywhere; }}
  .items td.c-unit, .items td.c-pdesc {{ font-size:{_p(9.0)}px; }}
  .items th.c-unit, .items th.c-pdesc {{ font-size:{_p(8.5)}px; }}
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


__all__ = ["build_invoice_html_v40", "QR_PX"]
