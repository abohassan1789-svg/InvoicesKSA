"""«ركن نصر» — a replica of the tax invoice the user supplied on 2026-10-23
(``ركن نصر.pdf``: مؤسسة الركن الذهبي النادر → مؤسسة بيليون اكس, invoice 543, one
US-Letter page printed from a Microsoft Access report).

A *layout* replica, like «ثمار اليرموك» (v31): the seller (name, address, VAT, CR,
logo), the buyer, the items, the totals, the QR and the stamp come live from the
shared ``data`` dict; every caption is the source's own, spellings included
(«Adress», «Discounts», «الإجمالى», «الصافى», «الضريبى»).

What the program has no data for, and how it prints:

* «City / المدينة» stays blank and «Comments / ملاحظات» is an empty band, as in
  the source;
* the buyer's CR and phone (which the source does not print) are left out;
* the stamp, which the source does not have, sits above the totals' figure
  column, right-aligned, when «إظهار الختم» is ticked;
* «وصف الصنف» (``show_description``) is a column of its own right of «اسم
  الصنف», carved out of the name and «Total With VAT» columns.

Geometry is measured from the source with PyMuPDF. The source is US Letter
(612 × 792 pt), the same sheet as ours, so a length in points is ×4/3 px with no
offset. The QR (90.8 pt) and its 138 × 123 pt frame are the source's own size and
place — deliberately not the shared print size (user: identical frames). The QR box and the totals sit at the foot of the last page,
as in the source; the rows paginate above them (:mod:`invoice_pagination`) and
the header repeats on every page.

Font as the source: Calibri Bold (a Windows system face, Arabic included).
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import FOOT_H, page_foot, paginate, row_height, sheet_style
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
_BAND = "#d0cece"            # title band, «Comments» band, «LINE ITEMS» band
_HEAD = "#e7e6e6"            # items-table head
_TOT_RULE = "#242732"        # totals-table rules
_RULE = 1.0                  # Access's hairline, pt
_BASELINE_FIX = 1.0          # Chromium seats Calibri's baseline 1 pt lower than Access

# Items table: column edges, physical left → right.
_COLS = (
    ("code", "رقم الصنف", "Item Code", 29.7),
    ("name", "اسم الصنف", "Item Description", 87.5),
    ("unit", "الوحدة", "unit", 202.5),
    ("qty", "العدد", "Qty", 231.45),
    ("price", "قيمة الحبة", "Amount", 274.7),
    ("before", "الإجمالى قبل الضريبة", "Total Before VAT", 332.4),
    ("vat", "الضريبة", "Vat", 404.55),
    ("total", "الإجمالى شامل الضريبة", "Total With VAT", 469.3),
)
_TABLE_R = 560.1
_ITEMS_TOP = 328.0
_HEAD_H = 42.9
_ROW = 18.67
_ROW_PAD = 4.0               # row top → text box top
_ROW_FONT = 9.0
_ROW_LH = 1.22
_DESC_W = 60.0               # «وصف الصنف», when ticked
_DESC_FROM_TOTAL = 20.0      # … of which this much comes out of «Total With VAT»

# Last-page band: QR box (left) and totals table (right), bottom-anchored.
# The QR and its frame are the source's own size and place (user 2026-10-23:
# «مفيش أي اختلاف … الإطارات بنفس حجم الإطارات»), not the shared print size.
_QR_BOX_L, _QR_BOX_T, _QR_BOX_R, _QR_BOX_B = 26.5, 639.1, 164.4, 762.2
_QR_L, _QR_T, _QR_SIZE = 42.8, 654.0, 90.8
QR_PX = _p(_QR_SIZE)
_TOT_L, _TOT_C1, _TOT_C2, _TOT_R = 177.9, 293.2, 451.9, 561.4
_TOT_TOP = 639.1
_TOT_ROWS = (639.1, 664.0, 689.2, 711.0, 735.9, 761.0)
_STAMP_H = 72.0
_ROW_GAP = 3.0               # last row → band
_PAGE_BOT = 772.0            # rows never run past this on a page without the band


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
    """«117» for a whole quantity, else its own decimals («2.5»)."""
    qty = _dec(value)
    if qty == qty.to_integral_value():
        return f"{int(qty)}"
    return f"{qty.normalize():f}"


def _rate(data: dict[str, Any]) -> str:
    for line in data.get("lines") or []:
        if line.get("vat_rate") not in (None, ""):
            return f"{_dec(line.get('vat_rate')).normalize():f}"
    return "15"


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


def _one_line(text: Any) -> str:
    """A stored multi-line address as the source's single line."""
    return " - ".join(part.strip() for part in str(text or "").splitlines() if part.strip())


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _box(left: float, top: float, width: float, height: float, body: str = "", style: str = "") -> str:
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'height:{_p(height)}px; {style}">{body}</div>')


def _text(left: float, top: float, width: float, size: float, body: str, *, align: str = "center",
          rtl: bool = True, extra: str = "") -> str:
    """One absolutely placed line whose glyph box top is the source's text top."""
    direction = "rtl" if rtl else "ltr"
    top -= _BASELINE_FIX
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'direction:{direction}; text-align:{align}; font-size:{_p(size)}px; line-height:{_p(size)}px; '
            f'white-space:nowrap; overflow:hidden; {extra}">{body}</div>')


def _header_html(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    out = []

    logo = company_logo_data_uri(seller)
    if logo:
        out.append(_box(27.0, 26.9, 122.6, 64.6,
                        f'<img src="{logo}" alt="logo" style="width:100%; height:100%; object-fit:contain; '
                        'display:block;">'))

    # Seller block, right-aligned at x = 559.5: name · address · VAT · CR, 21.5 pt apart.
    lines = [_esc(seller.get("name"))]
    address = _one_line(seller.get("address"))
    if address:
        lines.append(f"<bdi>{_esc(address)}</bdi>")
    if seller.get("vat"):
        lines.append(f'الرقم الضريبى : <bdi dir="ltr">{_esc(seller.get("vat"))}</bdi>')
    if seller.get("cr"):
        lines.append(f'س ت &nbsp;: &nbsp;<bdi dir="ltr">{_esc(seller.get("cr"))}</bdi>')
    body = "".join(f'<div class="sl">{ln}</div>' for ln in lines)
    out.append(f'<div class="seller" style="right:{_p(612 - 559.5)}px; top:{_p(29.2)}px; '
               f'width:{_p(380)}px;">{body}</div>')

    # Title band.
    out.append(_box(127.9, 105.9, 173.1, 21.5, "", f"background:{_BAND};"))
    out.append(_text(127.9, 109.6, 175.0, 14.0, "Tax Invoice / فاتورة ضريبية", rtl=False))
    out.append(_box(27.0, 134.6, 538.3, 1.97, "", f"background:{_INK};"))

    # Left info: label right-aligned at 257.5, value centred on x = 99.
    info = (
        (151.8, "رقم الفاتورة", f'<bdi dir="ltr">{_esc(data.get("invoice_number"))}</bdi>'),
        (180.6, "تاريخ الفاتورة", _esc(_date(data.get("issue_datetime")))),
        (209.3, "نوع الدفع", _esc(data.get("payment_label"))),
    )
    for top, cap, val in info:
        out.append(_text(150.0, top, 107.5, 10.0, cap, align="right"))
        out.append(_text(29.0, top, 140.0, 10.0, val))
    out.append(_box(27.0, 229.8, 259.5, 14.3, "", f"background:{_BAND};"))
    out.append(_text(29.0, 232.6, 105.6, 10.0, "Comments", rtl=False))
    out.append(_text(150.0, 232.6, 107.6, 10.0, "ملاحظات", align="right"))

    # Customer table: EN caption · value · AR caption, five rows.
    rows = (
        (141.3, 161.0, "Customer No.", "رقم العميل", _esc(customer.get("code"))),
        (161.0, 198.6, "Customer Name", "اسم العميل", _esc(customer.get("name"))),
        (198.6, 220.3, "Customer VAT No.", "الرقم الضريبى للعميل", _esc(customer.get("vat"))),
        (220.3, 240.2, "City", "المدينة", ""),
        (240.2, 277.4, "Adress", "العنوان", _esc(customer.get("address")).replace("\n", "<br>")),
    )
    trs = "".join(
        f'<tr style="height:{_p(b - t)}px;"><td class="en">{en}</td><td class="val">{val}</td>'
        f'<td class="ar">{ar}</td></tr>'
        for t, b, en, ar, val in rows
    )
    out.append(f'<table class="cust" style="left:{_p(286.0)}px; top:{_p(141.3)}px; width:{_p(561.2 - 286.0)}px;">'
               f'<colgroup><col style="width:{_p(86.5)}px"><col style="width:{_p(108.5)}px">'
               f'<col style="width:{_p(80.2)}px"></colgroup>{trs}</table>')

    # «LINE ITEMS» band.
    out.append(_box(27.0, 307.0, 533.5, 19.7, "", f"background:{_BAND};"))
    out.append(_text(60.0, 309.8, 92.0, 10.0, "LINE ITEMS", rtl=False))
    out.append(_text(380.0, 309.8, 127.6, 10.0, "توصيف السلعة او الخدمة", align="right"))
    return "".join(out)


def _columns(show_unit: bool, show_desc: bool) -> list[tuple[str, str, str, float]]:
    """(key, Arabic title, English title, width pt), physical left → right."""
    edges = [c[3] for c in _COLS] + [_TABLE_R]
    widths = {c[0]: edges[i + 1] - edges[i] for i, c in enumerate(_COLS)}
    if not show_unit:
        widths["name"] += widths.pop("unit")
    if show_desc:
        widths["total"] -= _DESC_FROM_TOTAL
        widths["name"] -= _DESC_W - _DESC_FROM_TOTAL
    out = []
    for key, ar, en, _x in _COLS:
        if key not in widths:
            continue
        out.append((key, ar, en, widths[key]))
        if key == "name" and show_desc:
            out.append(("pdesc", "وصف الصنف", "Description", _DESC_W))
    return out


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row height in pt: a long name (or description) wraps and grows the row."""
    def grow(text: str, width: float) -> float:
        px = row_height(text, base=_p(_ROW), width_px=_p(width - 4), font_px=_p(_ROW_FONT),
                        line_height=_ROW_LH, chrome=_p(_ROW - _ROW_FONT * _ROW_LH))
        return px / _SCALE
    h = grow(str(line.get("name") or ""), widths["name"])
    if "pdesc" in widths:
        h = max(h, grow(str(line.get("print_description") or ""), widths["pdesc"]))
    return max(h, grow(str(line.get("code") or ""), widths["code"]))


def _band_top(data: dict[str, Any]) -> float:
    top = min(_QR_BOX_T, _TOT_TOP)
    if _stamp_uri(data):
        top = min(top, _TOT_TOP - 3.0 - _STAMP_H)
    return top


def _stamp_uri(data: dict[str, Any]) -> str:
    return company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""


def _band_html(data: dict[str, Any]) -> str:
    """QR box (left) · totals table (right) · stamp above the figures."""
    out = []
    out.append(_box(_QR_BOX_L, _QR_BOX_T, _QR_BOX_R - _QR_BOX_L, _QR_BOX_B - _QR_BOX_T, "",
                    f"box-sizing:border-box; border:{_p(_RULE)}px solid {_INK};"))
    qr_uri = qr_vector_data_uri(data.get("qr_payload"))
    if qr_uri:
        out.append(_box(_QR_L, _QR_T, _QR_SIZE, _QR_SIZE,
                        f'<img src="{qr_uri}" alt="QR" style="width:{QR_PX}px; height:{QR_PX}px; '
                        'display:block; background:#ffffff;">'))

    totals = data.get("totals") or {}
    rate = _rate(data)
    rows = (
        ("Total Before Vat", "الإجمالى غير شامل ضريبة القيمة المضافة", totals.get("subtotal", 0)),
        ("Discounts", "الخصم", totals.get("discount", 0)),
        ("NET Before Vat", "الصافى قبل ضريبة القيمة المضافة", totals.get("taxable", totals.get("subtotal", 0))),
        (f"VAT {rate}%", f"ضريبة القيمة المضافة {rate} %", totals.get("vat", 0)),
        ("NET With Vat", "الصافى &nbsp;شامل ضريبة القيمة المضافة", totals.get("total", 0)),
    )
    trs = "".join(
        f'<tr style="height:{_p(_TOT_ROWS[i + 1] - _TOT_ROWS[i])}px;"><td class="en">{en}</td>'
        f'<td class="ar">{ar}</td><td class="amt">{_num(amt)}</td></tr>'
        for i, (en, ar, amt) in enumerate(rows)
    )
    out.append(f'<table class="tot" style="left:{_p(_TOT_L)}px; top:{_p(_TOT_TOP)}px; '
               f'width:{_p(_TOT_R - _TOT_L)}px;"><colgroup><col style="width:{_p(_TOT_C1 - _TOT_L)}px">'
               f'<col style="width:{_p(_TOT_C2 - _TOT_C1)}px"><col></colgroup>{trs}</table>')

    stamp = _stamp_uri(data)
    if stamp:
        out.append(_box(_TOT_C2, _TOT_TOP - 3.0 - _STAMP_H, _TOT_R - _TOT_C2, _STAMP_H,
                        f'<img src="{stamp}" alt="stamp" style="width:100%; height:100%; object-fit:contain; '
                        f'object-position:right center; display:block; filter:{_STAMP_FILTER};">')
                   .replace("<div ", '<div data-company-stamp="1" ', 1))
    return "".join(out)


def build_invoice_html_v37(data: dict[str, Any]) -> str:
    """Build «ركن نصر» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    cols = _columns(data.get("show_unit", True) is not False, bool(data.get("show_description")))
    widths = {k: w for k, _a, _e, w in cols}
    header = _header_html(data)

    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)
    head = "<tr>" + "".join(
        f'<th class="h-{k}"><div class="en">{en}</div><div class="ar">{ar}</div></th>' for k, ar, en, _w in cols
    ) + "</tr>"

    def row(line: dict[str, Any]) -> str:
        cells = {
            "code": f'<bdi dir="ltr">{_esc(line.get("code"))}</bdi>',
            "name": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "unit": _esc(line.get("unit")),
            "qty": _qty(line.get("qty")),
            "price": _num(line.get("price")),
            "before": _num(line.get("before")),
            "vat": _num(line.get("vat_amount")),
            "total": _num(line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))),
        }
        return f'<tr style="height:{_p(_row_h(line, widths))}px;">' + "".join(
            f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in cols) + "</tr>"

    rows_top = _ITEMS_TOP + _HEAD_H
    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=_PAGE_BOT - rows_top,
                     budget_last=_band_top(data) - _ROW_GAP - rows_top, foot=FOOT_H / _SCALE)
    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        body = "".join(row(ln) for ln in page_lines)
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
  <table class="items" style="left:{_p(_COLS[0][3])}px; top:{_p(_ITEMS_TOP)}px;">
    <colgroup>{colgroup}</colgroup>
    <thead>{head}</thead>
    <tbody>{body}</tbody>
  </table>
{_band_html(data) if last else ""}
{page_foot(index, count, sheet_h=_SHEET_H, colour=_INK)}
</div>""")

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
  .seller {{ position:absolute; direction:rtl; text-align:right; font-size:{_p(12)}px; }}
  .seller .sl {{ line-height:{_p(14.6)}px; margin-bottom:{_p(6.9)}px; overflow-wrap:anywhere; }}
  .cust td {{ box-sizing:border-box; vertical-align:top; border:{_p(_RULE)}px solid {_INK};
             padding:{_p(3.7)}px {_p(1.4)}px 0; overflow:hidden; }}
  .cust td.en {{ font-size:{_p(9)}px; line-height:{_p(10.6)}px; text-align:left; white-space:nowrap; }}
  .cust td.ar {{ font-size:{_p(9)}px; line-height:{_p(10.6)}px; text-align:right; direction:rtl;
                white-space:nowrap; }}
  .cust td.val {{ font-size:{_p(10)}px; line-height:{_p(12.1)}px; text-align:center; direction:rtl;
                 overflow-wrap:anywhere; }}
  .items {{ width:{_p(_TABLE_R - _COLS[0][3])}px; }}
  .items th {{ box-sizing:border-box; height:{_p(_HEAD_H)}px; vertical-align:top; padding:{_p(7.8)}px 1px 0;
              background:{_HEAD}; border:{_p(_RULE)}px solid {_INK}; font-size:{_p(9)}px; font-weight:700;
              text-align:center; white-space:nowrap; overflow:hidden; }}
  .items th.h-before {{ padding-top:{_p(5.8)}px; }}
  .items th .en {{ line-height:{_p(10.9)}px; }}
  .items th .ar {{ line-height:{_p(10.9)}px; direction:rtl; }}
  .items td {{ box-sizing:border-box; vertical-align:top; padding:{_p(_ROW_PAD)}px {_p(2)}px 0;
              border:{_p(_RULE)}px solid {_INK}; font-size:{_p(_ROW_FONT)}px;
              line-height:{_p(_ROW_FONT * _ROW_LH)}px; text-align:center; white-space:nowrap; overflow:hidden; }}
  .items td.c-name, .items td.c-pdesc {{ direction:rtl; white-space:normal; overflow-wrap:anywhere; }}
  .items td.c-code {{ white-space:normal; overflow-wrap:anywhere; }}
  .tot td {{ box-sizing:border-box; vertical-align:top; border:{_p(_RULE)}px solid {_TOT_RULE};
            text-align:center; white-space:nowrap; overflow:hidden; }}
  .tot td.en, .tot td.ar {{ font-size:{_p(11)}px; line-height:{_p(13.4)}px; padding-top:{_p(2.4)}px; }}
  .tot td.ar {{ direction:rtl; }}
  .tot td.amt {{ font-size:{_p(14)}px; line-height:{_p(17.1)}px; padding-top:{_p(2.4)}px; }}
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


__all__ = ["build_invoice_html_v37", "QR_PX"]
