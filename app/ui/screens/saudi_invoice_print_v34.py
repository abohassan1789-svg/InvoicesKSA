"""«شراكة المستقبل3» — a replica of the tax invoice the user supplied on 2026-10-23
(``شراكة المستقبل3.pdf``: مجموعة شراكة المستقبل للتجارة → مؤسسة الفتح داش لزينة
السيارات, invoice 100201, one US-Letter page printed from Microsoft Access).

A *layout* replica: the seller (name, address, VAT, logo), the buyer, the items,
the totals, the QR and the stamp come live from the shared ``data`` dict.

The source's whole header frame (rounded box, seller name/address/phone, logo,
QR) is a pasted picture; it is rebuilt here as HTML in the same place. What the
program has no data for, and how it prints:

* the source's third seller line «هـاتف : 0112647789» was a fixed phone; it now
  prints the seller's own CR as «س ت : <CR>» (user 2026-11-14), and is left out
  when the seller has no CR;
* ``data["show_qr"] = False`` leaves the QR out of the header (user 2026-11-14,
  for the old 2021 invoices); the default still prints it;
* «الفرع» prints the source's fixed «المركز الرئيسى»; «فاتورة ضريبية» sits in the
  info grid's middle column, as the source;
* «طريقة الدفع» prints «نقدا» for a cash invoice (the source's word), else the
  invoice's own payment label; «المبلغ المدفوع» = the total for cash, else 0.00;
* «جوال العميل» = the customer's phone; «ملاحظات» stays empty (no notes field);
* a discount, which the source has no row for, adds «الخصم» under «إجمالى
  الفاتورة» only when there is one;
* the stamp (the source has none) sits left of the totals boxes, under the words
  line's left end.

The source's number quirks are kept: «اجمالى السعر» and «اجمالى القيمة» print
Access's one-decimal style («150.0», «1,600.0», «172.5»; a second decimal only
when there is one), the other money columns two decimals, the quantity as a
plain number («22»).

Geometry is the source's, in PDF points (Letter 612 × 792 = the 816 × 1056 sheet,
×4/3), with nothing moved: the QR keeps the source's own 90pt box inside the
header frame (user 2026-10-23: identical to the source, so NOT the shared
``QR_PRINT_PX``). Rows wrap long names and grow (house rule); the header repeats on
every page and the totals band follows the last row on the last page
(:mod:`invoice_pagination`).

Font as the source: Arial (bold), a Windows system font with Arabic.
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.models.sales_invoice import is_paid_payment
from app.ui.screens.invoice_pagination import paginate, row_height, sheet_style, text_em
from app.ui.screens.saudi_invoice_print import (
    _STAMP_FILTER,
    company_logo_data_uri,
    company_stamp_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)
from app.ui.screens.saudi_invoice_print_v29 import amount_in_words_afnan

# ---------------------------------------------------------------------------
# Geometry — source points (Letter 612 × 792) → sheet px.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = _SHEET_W / 612.0

_FONT = "'Arial','Liberation Sans','Arimo',sans-serif"
_INK = "#000000"
_GRID = "#242732"            # items-table cell borders
_HEAD_FILL = "#d9d9d9"       # items-table head
_FRAME = "#3f3f3f"           # header frame


def _p(pt: float) -> float:
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 2)


# Header frame (the source's pasted picture, rebuilt).
_FRAME_L, _FRAME_R, _FRAME_T = 39.3, 573.0, 31.8
# The source's own QR box (its picture, xref 13): exact size and place, NOT the
# shared ``QR_PRINT_PX`` — the user wants this template identical to the source.
_QR_BOX = (55.8, 34.1, 90.7, 90.4)              # left, top, width, height
_FRAME_B = 129.75
_SELLER_R = 564.0                               # right edge of the seller lines
_LOGO = (272.2, 56.0, 57.6, 36.4)               # left, top, width, height

_SIZE = 10.97                                   # every info / totals text
_LINE = 1.117                                   # Arial's own ascent + descent, em

# Items table: column edges (physical left → right).
_COLS = (
    ("code", "رقم الصنف", 26.5, 84.7),
    ("name", "وصف الصنف", 84.7, 214.3),
    ("unit", "الوحدة", 214.3, 257.7),
    ("qty", "الكمية", 257.7, 308.8),
    ("price", "السعر", 308.8, 365.2),
    ("tprice", "اجمالى السعر", 365.2, 437.8),
    ("vat", "الضريبة", 437.8, 502.9),
    ("total", "اجمالى القيمة", 502.9, 574.9),
)
_TABLE_L, _TABLE_R = 26.5, 574.9
_ITEMS_TOP = 313.6
_HEAD_H = 21.7
_ROW = 25.68
_ROW_SIZE = 9.0
_HEAD_SIZE = 9.99
_PRINT_DESC_W = 52.0         # «الوصف», carved out of «وصف الصنف» when ticked

# Totals band under the rows.
_BAND_GAP = 10.9
_BOX_L, _BOX_R = 487.8, 574.6
_VAL_R = 480.2
_WORDS_L = 495.0
_PAGE_BOT = 772.0            # rows and band never run past this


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


def _num1(value: Any) -> str:
    """Access's «General Number» look of the source's total columns: one decimal
    at least («150.0», «1,600.0»), a second only when there is one («172.55»)."""
    text = _num(value)
    return text[:-1] if text.endswith("0") else text


def _qty(value: Any) -> str:
    return f"{_dec(value).normalize():f}"


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _date(value: Any) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%d-%m-%Y")
    return str(value or "")[:10]


def _is_cash(data: dict[str, Any]) -> bool:
    label = str(data.get("payment_label") or data.get("payment_type") or "").lower()
    return "نقد" in label or "cash" in label


def _is_paid(data: dict[str, Any]) -> bool:
    """Paid on the invoice: نقدي, تحويل, شيك or نقاط بيع — anything but آجل."""
    return is_paid_payment(data.get("payment_label") or data.get("payment_type"))


def _payment(data: dict[str, Any]) -> str:
    return "نقدا" if _is_cash(data) else str(data.get("payment_label") or "")


def amount_in_words_sharaka(total: Any) -> str:
    """The source's wording: «فقط ثلاثة عشر ألف وسبعمائة وواحد وثلاثون ريال»."""
    text = amount_in_words_afnan(total)
    if text.endswith(" فقط لا غير"):
        text = text[: -len(" فقط لا غير")]
    return "فقط " + text


def _fit(text: str, width_pt: float, size: float = _SIZE, floor: float = 7.0) -> float:
    """The font size that keeps one line of bold ``text`` inside ``width_pt``."""
    need = text_em(text) * size * 1.04
    if need <= width_pt:
        return size
    return max(floor, round(size * width_pt / need, 2))


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _text(right: float, top: float, width: float, body: str, *, size: float = _SIZE, weight: int = 700,
          align: str = "right", extra: str = "") -> str:
    """One absolutely placed line, its box top at the source's text-box top."""
    return (f'<div style="position:absolute; left:{_p(right - width)}px; top:{_p(top)}px; '
            f'width:{_p(width)}px; direction:rtl; text-align:{align}; font-size:{_p(size)}px; '
            f'line-height:{_LINE}; font-weight:{weight}; white-space:nowrap; overflow:hidden; {extra}">'
            f"{body}</div>")


def _value(right: float, top: float, width: float, text: str, *, align: str = "right") -> str:
    """A live value: shrunk to stay on its one line when it is long."""
    size = _fit(text, width)
    shift = (_SIZE - size) * 0.905                 # keep the baseline where the source's sits
    return _text(right, top + shift, width, f"<bdi>{_esc(text)}</bdi>", size=size, align=align)


def _rule(left: float, top: float, width: float, height: float, color: str = _INK) -> str:
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'height:{_p(height)}px; background:{color};"></div>')


def _frame_box(left: float, top: float, right: float, bottom: float) -> str:
    return (f'<div style="position:absolute; box-sizing:border-box; left:{_p(left)}px; top:{_p(top)}px; '
            f'width:{_p(right - left)}px; height:{_p(bottom - top)}px; border:{_p(1.0)}px solid {_INK};"></div>')


def _header_html(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    out = [
        f'<div style="position:absolute; box-sizing:border-box; left:{_p(_FRAME_L)}px; top:{_p(_FRAME_T)}px; '
        f'width:{_p(_FRAME_R - _FRAME_L)}px; height:{_p(_FRAME_B - _FRAME_T)}px; '
        f'border:{_p(0.55)}px solid {_FRAME}; border-radius:{_p(4.4)}px;"></div>'
    ]
    qr_uri = qr_vector_data_uri(data.get("qr_payload")) if data.get("show_qr", True) is not False else None
    if qr_uri:
        left, top, width, height = _QR_BOX
        out.append(f'<img src="{qr_uri}" alt="QR" style="position:absolute; left:{_p(left)}px; '
                   f'top:{_p(top)}px; width:{_p(width)}px; height:{_p(height)}px; display:block;">')
    logo = company_logo_data_uri(seller)
    if logo:
        left, top, width, height = _LOGO
        out.append(f'<img src="{logo}" alt="logo" style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; '
                   f'width:{_p(width)}px; height:{_p(height)}px; object-fit:contain; display:block;">')
    name = str(seller.get("name") or "")
    out.append(_text(_SELLER_R, 39.0, 250, f"<bdi>{_esc(name)}</bdi>", size=_fit(name, 250, 12.0)))
    address = " - ".join(p.strip() for p in str(seller.get("address") or "").splitlines() if p.strip())
    out.append(_text(_SELLER_R, 59.1, 250, f"<bdi>{_esc(address)}</bdi>", size=_fit(address, 250, 9.6, 6.5),
                     weight=400))
    cr = str(seller.get("cr") or "").strip()
    if cr:
        out.append(_text(_SELLER_R, 80.3, 250, f'س ت : <bdi dir="ltr">{_esc(cr)}</bdi>', size=9.9, weight=400))

    # Info grid under the frame: right column, the middle title, left column.
    rows_r = (
        ("الفرع", "المركز الرئيسى"),
        ("التاريخ الميلادى", _date(data.get("issue_datetime"))),
        ("اسم العميل", str(customer.get("name") or "")),
        ("عنوان العميل", " - ".join(p.strip() for p in str(customer.get("address") or "").splitlines()
                                    if p.strip())),
    )
    for i, (label, value) in enumerate(rows_r):
        top = 151.6 + 29.43 * i
        out.append(_text(570.2, top, 80, label))
        out.append(_value(480.3, top, 228, value))
        out.append(_rule(488.3, 170.2 + 29.43 * i, 86.6, 2.25))
    out.append(_text(328.9, 151.6, 80, "فاتورة ضريبية"))
    rows_l = (
        ("الرقم الضريبى", str(seller.get("vat") or "")),
        ("رقم الفاتورة", str(data.get("invoice_number") or "")),
        ("طريقة الدفع", _payment(data)),
        ("الرقم الضريبى للعميل", str(customer.get("vat") or "")),
        ("جوال العميل", str(customer.get("phone") or "")),
    )
    for i, (label, value) in enumerate(rows_l):
        top = 151.6 + 29.43 * i
        # The source's label box is narrower than «الرقم الضريبى للعميل» and clips it.
        out.append(_text(238.6, top, 76.0, label))
        out.append(_value(134.2, top, 92.0, value, align="center"))
        out.append(_rule(156.7, 170.2 + 29.43 * i, 86.6, 2.25))
    return "".join(out)


def _columns(show_unit: bool, show_desc: bool) -> list[tuple[str, str, float]]:
    out: list[tuple[str, str, float]] = []
    extra = 0.0
    for key, title, left, right in _COLS:
        width = right - left
        if key == "unit" and not show_unit:
            extra = width
            continue
        out.append((key, title, width))
    for i, (key, title, width) in enumerate(out):
        if key == "name":
            width += extra
            if show_desc:
                out[i:i + 1] = [(key, title, width - _PRINT_DESC_W), ("pdesc", "الوصف", _PRINT_DESC_W)]
            else:
                out[i] = (key, title, width)
            break
    return out


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row pitch in pt: a long name wraps and grows the row (house rule)."""
    chrome = _ROW - _ROW_SIZE * _LINE
    px = row_height(str(line.get("name") or ""), base=_p(_ROW), width_px=_p(widths["name"] - 6),
                    font_px=_p(_ROW_SIZE), line_height=_LINE, chrome=_p(chrome))
    if "pdesc" in widths:
        px = max(px, row_height(str(line.get("print_description") or ""), base=_p(_ROW),
                                width_px=_p(widths["pdesc"] - 6), font_px=_p(_ROW_SIZE), line_height=_LINE,
                                chrome=_p(chrome)))
    return px / _SCALE


def _totals_rows(data: dict[str, Any]) -> list[tuple[str, str, float, float]]:
    """(caption, amount, box top offset, box height) — offsets from the band top."""
    totals = data.get("totals") or {}
    total = _dec(totals.get("total"))
    paid = total if _is_paid(data) else Decimal("0")
    rows = [("إجمالى الفاتورة", _num(totals.get("subtotal", totals.get("taxable", 0))), 22.8)]
    if _dec(totals.get("discount")):
        rows.append(("الخصم", _num(totals.get("discount")), 18.0))
    rows += [
        ("القيمة المضافة", _num(totals.get("vat", 0)), 18.0),
        ("صافى الفاتورة", _num(total), 17.9),
        ("المبلغ المدفوع", _num(paid), 17.9),
    ]
    out = []
    top = 0.0
    for i, (cap, amount, height) in enumerate(rows):
        if i == len(rows) - 1:
            top += 1.5                                  # the source's gap above «المبلغ المدفوع»
        out.append((cap, amount, top, height))
        top += height - 1.4 if i < len(rows) - 2 else height
    return out


def _band_height(data: dict[str, Any]) -> float:
    rows = _totals_rows(data)
    cap, amount, top, height = rows[-1]
    return _BAND_GAP + top + height + 10.8 + 17.9 + 4.9 + 17.9


def _band_html(data: dict[str, Any], table_end: float) -> str:
    top = table_end + _BAND_GAP
    out = []
    rows = _totals_rows(data)
    for cap, amount, off, height in rows:
        y = top + off
        out.append(_frame_box(_BOX_L, y, _BOX_R, y + height))
        out.append(_text(569.7, y + 2.7, 80, cap))
        out.append(_text(_VAL_R, y + 3.2, 120, amount, extra="direction:ltr;"))
    last = rows[-1]
    words_top = top + last[2] + last[3] + 10.8
    out.append(_frame_box(_WORDS_L, words_top, _BOX_R, words_top + 17.9))
    out.append(_text(569.5, words_top + 2.7, 70, "المبلغ كتابة"))
    words = amount_in_words_sharaka((data.get("totals") or {}).get("total"))
    out.append(_text(480.7, words_top + 4.9, 450, _esc(words), size=_fit(words, 450)))
    out.append(_rule(27.0, words_top + 21.5, 454.2, 2.2))
    notes_top = words_top + 22.8
    out.append(_frame_box(_WORDS_L, notes_top, _BOX_R, notes_top + 17.9))
    out.append(_text(569.7, notes_top + 2.8, 70, "ملاحظات"))
    stamp_uri = company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""
    if stamp_uri:
        out.append(f'<div data-company-stamp="1" style="position:absolute; left:{_p(240.0)}px; top:{_p(top)}px; '
                   f'width:{_p(120.0)}px; height:{_p(76.0)}px;"><img src="{stamp_uri}" alt="stamp" '
                   f'style="width:100%; height:100%; object-fit:contain; display:block; filter:{_STAMP_FILTER};">'
                   "</div>")
    return "".join(out)


def build_invoice_html_v34(data: dict[str, Any]) -> str:
    """Build «شراكة المستقبل3» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    show_unit = data.get("show_unit", True) is not False
    cols = _columns(show_unit, bool(data.get("show_description")))
    widths = {k: w for k, _t, w in cols}
    header = _header_html(data)

    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)
    head = "<tr>" + "".join(f'<th class="h-{k}">{t}</th>' for k, t, _w in cols) + "</tr>"

    def row(line: dict[str, Any]) -> str:
        cells = {
            "code": f'<bdi dir="ltr">{_esc(line.get("code"))}</bdi>',
            "name": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "unit": _esc(line.get("unit")),
            "qty": _qty(line.get("qty")),
            "price": _num(line.get("price")),
            "tprice": _num1(line.get("before")),
            "vat": _num(line.get("vat_amount")),
            "total": _num1(line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))),
        }
        return f'<tr style="height:{_p(_row_h(line, widths))}px;">' + "".join(
            f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in cols) + "</tr>"

    items_top = _ITEMS_TOP
    rows_top = items_top + _HEAD_H
    band = _band_height(data)
    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=_PAGE_BOT - rows_top,
                     budget_last=_PAGE_BOT - rows_top - band)
    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        body = "".join(row(ln) for ln in page_lines)
        table_end = rows_top + sum(_row_h(ln, widths) for ln in page_lines)
        folio = (_text(330.0, 776.0, 48, f'<bdi dir="ltr">{index} / {count}</bdi>', size=8.0, weight=400,
                       align="center") if count > 1 else "")
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
  <table class="items" style="left:{_p(_TABLE_L)}px; top:{_p(items_top)}px;">
    <colgroup>{colgroup}</colgroup>
    <thead>{head}</thead>
    <tbody>{body}</tbody>
  </table>
{_band_html(data, table_end) if last else ""}
{folio}
</div>""")

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_FONT}; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
  .items {{ position:absolute; table-layout:fixed; border-collapse:collapse; direction:ltr;
            width:{_p(_TABLE_R - _TABLE_L)}px; }}
  .items th, .items td {{ box-sizing:border-box; border:{_p(1.0)}px solid {_GRID}; text-align:center;
                         font-weight:700; color:{_INK}; overflow:hidden; }}
  .items th {{ height:{_p(_HEAD_H)}px; background:{_HEAD_FILL}; font-size:{_p(_HEAD_SIZE)}px;
              line-height:{_LINE}; padding:{_p(6.8)}px {_p(2)}px 0; vertical-align:top; white-space:nowrap; direction:rtl; }}
  .items td {{ font-size:{_p(_ROW_SIZE)}px; line-height:{_LINE}; padding:{_p(2.0)}px {_p(3)}px;
              vertical-align:middle; white-space:nowrap; }}
  .items tbody tr + tr td {{ border-top-width:{_p(1.85)}px; }}
  .items .c-price, .items .h-price {{ border-right-width:{_p(2.0)}px; }}
  .items td.c-name, .items td.c-pdesc {{ white-space:normal; overflow-wrap:anywhere; direction:rtl; }}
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


__all__ = ["build_invoice_html_v34", "amount_in_words_sharaka"]
