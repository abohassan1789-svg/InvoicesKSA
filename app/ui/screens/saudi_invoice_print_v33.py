"""«غيوم» — a replica of the tax invoice the user supplied on 2026-10-23
(``غيوم.pdf``: مؤسسة غيوم المنارة → شركة اطياف القمة التجارية, invoice 1277, one
US-Letter page printed from a Microsoft Access report).

A *layout* replica, like «أفنان جيزان» (v29) and «ثمار اليرموك» (v31): the seller
(the light-blue band's bilingual name / VAT / CR, the logo in its middle and the
address lines of the footer), the customer, the items, the totals, the QR and
the stamp come live from the shared ``data`` dict. The source's band and footer
are pasted pictures; here they are drawn as text in the same places.

What the program has no data for, and how it prints:

* «نوع الفاتوره / INVoiCe Type» prints «مدفوع» for a cash invoice, «آجل» else;
  «طريقة الدفع / paid By» prints the payment label itself;
* «الجوال / Mobile» is the customer's phone, blank when none is stored;
* the bank line on the yellow band of the footer is fixed text, the source's own
  bank and IBAN; «المدير العام» under the stamp is fixed text too;
* the footer's English address line is ``address_en``, left out when that is just
  the Arabic address again;
* a discount, which the source has no row for, adds «Discount  الخصم» to the
  totals box only when there is one.

Geometry is the source's, measured with PyMuPDF and kept in source points: the
source is a Letter page (612 × 792 pt), exactly the 816 × 1056 px sheet, so px =
pt × 4/3. The band, the info box, the column titles and the footer print on every
page; the totals, the QR and the stamp follow the rows on the last one. The QR,
the stamp and the logo boxes are the source's own rects (the QR is NOT the shared
``QR_PRINT_PX`` here — the user asked for the source's exact frame sizes).

Fonts as the source: Calibri / Calibri Bold, the Windows system faces (they carry
Arabic, so nothing is bundled); Carlito is the metric-compatible fallback.
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.models.sales_invoice import is_paid_payment
from app.ui.screens.invoice_pagination import paginate, row_height, sheet_style, text_em
from app.ui.screens.saudi_invoice_print import (
    _clean_ar_words,
    company_logo_data_uri,
    company_stamp_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)

# ---------------------------------------------------------------------------
# Geometry — source points (Letter, 612 × 792) → sheet px.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = 4 / 3


def _p(pt: float) -> float:
    return round(pt * _SCALE, 2)


_FONT = "'Calibri','Carlito',sans-serif"
_BAND = "#82c9e9"            # the header band, rgb(130,201,233)
_DASH = "#7f7f7f"            # the dashed rules and the column titles
_GRID = "#242732"            # rows and totals cells
_YELLOW = "#fffe00"          # the footer's bank band

# The light-blue band and the logo in its middle.
_BAND_BOX = (43.8, 34.1, 562.9, 120.3)
_LOGO_BOX = (231.3, 34.1, 375.4, 120.3)
_BAND_TOPS = (45.7, 67.2, 88.8)
_BAND_SIZE = 11.98

# The info box: frame, centre rule, dashed rules, labels.
_INFO = (43.4, 134.1, 563.5, 245.2)
_DASHES = ((41.6, 128.9), (41.2, 179.8), (44.3, 209.5))

# Items: header frame, column edges (physical left → right), rows.
_HEAD_TOP, _HEAD_BOT = 263.4, 300.2
_TABLE_L, _TABLE_R = 39.3, 559.3
_COLS = (
    ("no", "NO.", "الرقم", 25.4),
    ("sku", "SKU", "الرمز", 80.0),
    ("desc", "Description البيان", "", 124.5),
    ("qty", "Qty", "الكمية", 39.9),
    ("price", "U.Price", "سعر الوحدة", 54.8),
    ("tprice", "T.price", "سعر الاجمالي", 61.7),
    ("vat", "VAT 15%", "الضريبة", 53.9),
    ("total", "Total With Vat", "اجمالي مع الضريبة", 79.8),
)
_PRINT_DESC_W = 50.0         # «وصف الصنف», carved out of «Description» when ticked
_ROWS_TOP = 299.2
_ROW = 19.75
_NAME_PT = 8.0
_NUM_PT = 11.0

# Totals box under the rows, then the QR and the stamp.
_TOT_GAP = 2.2
_TOT_ROW = 25.75
_TOT_L, _TOT_M, _TOT_V, _TOT_R = 39.4, 281.2, 461.6, 559.7
# The QR, the stamp and «المدير العام» sit exactly where the source has them
# (user 2026-10-23: «مفيش أي اختلاف … الإطارات بحجم الإطارات بالظبط»), so the QR
# is the source's own 99.6 × 99.3 pt, not the shared ``QR_PRINT_PX``.
_QR_BOX = (57.9, 593.2, 157.5, 692.5)
_QR_GAP = 56.1               # the source's totals bottom (537.1) → QR top
_QR_BOTTOM_MAX = 698.0
_STAMP_BOX = (435.1, 604.9, 540.2, 678.5)
_SIGN_TOP = 666.0
_SIGN_CENTRE = 483.1

# Footer, on every page.
_FOOT_L, _FOOT_R = 65.2, 564.1
_FOOT_CENTRE = 314.65
_PAGE_BOT = 706.0            # rows never run past this on any page
_BANK_LINE = ("تفاصيل البنك : بنك الأهلي – رقم الحساب : 47100000626800 ايبان : "
              '<bdi dir="ltr">SA73 1000 0047 1000 0062 6800</bdi>')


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
    qty = _dec(value)
    if qty == qty.to_integral_value():
        return f"{int(qty):,}"
    return f"{qty.normalize():f}"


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


def _one_line(text: Any) -> str:
    """A stored multi-line address as the source's single « – » line."""
    parts = [" ".join(p.split()) for p in str(text or "").splitlines()]
    return " – ".join(p for p in parts if p)


def amount_in_words_ghuyum(total: Any) -> str:
    """The source's wording: «فقط واحد وثلاثون ألف وستمائة وخمسة وعشرون ريال»."""
    amount = _dec(total).quantize(Decimal("0.01"), ROUND_HALF_UP)
    riyals = int(amount)
    halalas = int((amount - riyals) * 100)

    def words(n: int) -> str:
        try:
            from num2words import num2words

            text = _clean_ar_words(num2words(n, lang="ar"))
        except Exception:  # noqa: BLE001 - fall back to digits if the lib misbehaves
            return str(n)
        for tanween, bare in (("ألفاً", "ألف"), ("مليوناً", "مليون"), ("ملياراً", "مليار")):
            text = text.replace(tanween, bare)
        return text

    text = f"فقط {words(riyals)} ريال"
    if halalas:
        text += f" و{words(halalas)} هللة"
    return text


def _fit(text: str, width_pt: float, size: float, floor: float) -> float:
    """The source's size, shrunk (not below ``floor``) until ``text`` fits.
    :func:`text_em` is tuned to Arial; Calibri runs ~20% narrower (the source's
    band lines measure 0.77 of the estimate), hence the 0.8."""
    em = text_em(text) * 0.8
    if em * size <= width_pt or em <= 0:
        return size
    return max(floor, round(width_pt / em, 2))


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _rect(left: float, top: float, right: float, bottom: float, style: str, body: str = "") -> str:
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'height:{_p(bottom - top)}px; box-sizing:border-box; {style}">{body}</div>')


def _text(top: float, size: float, body: str, *, left: float | None = None, right: float | None = None,
          centre: float | None = None, width: float = 200.0, rtl: bool = False, weight: int = 700,
          color: str = "#000000", wrap: bool = False, stretch: float = 1.0) -> str:
    """One line placed by its source text-box top (line-height 1 puts Calibri's
    baseline exactly where the source's is) and its left edge, right edge or
    centre."""
    if centre is not None:
        left, align = centre - width / 2, "center"
    elif right is not None:
        left, align = right - width, "right"
    else:
        align = "left"
    space = "normal; overflow-wrap:anywhere" if wrap else "pre; overflow:hidden"
    widen = f" transform:scaleX({stretch}); transform-origin:50% 0;" if stretch != 1.0 else ""
    return (f'<div style="position:absolute; left:{_p(left or 0)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'direction:{"rtl" if rtl else "ltr"}; text-align:{align}; font-size:{_p(size)}px; '
            f'line-height:1; font-weight:{weight}; color:{color}; white-space:{space};{widen}">{body}</div>')


def _band_html(seller: dict[str, Any]) -> str:
    out = [_rect(*_BAND_BOX, f"background:{_BAND};")]
    logo = company_logo_data_uri(seller)
    if logo:
        out.append(_rect(*_LOGO_BOX, "", f'<img src="{logo}" alt="logo" style="width:100%; height:100%; '
                                         'object-fit:contain; display:block;">'))
    vat, cr = str(seller.get("vat") or ""), str(seller.get("cr") or "")
    left = (str(seller.get("name_en") or ""), f"VAT N.O :  {vat}" if vat else "", f"Cr: {cr}" if cr else "")
    right = (str(seller.get("name") or ""), f"الرقم الضريبى : {vat}" if vat else "",
             f"س ت  : {cr}" if cr else "")
    for top, en, ar in zip(_BAND_TOPS, left, right):
        if en:
            out.append(_text(top, _fit(en, 176, _BAND_SIZE, 8.0), _esc(en), left=51.6, width=178,
                             color="#ffffff"))
        if ar:
            out.append(_text(top, _fit(ar, 172, _BAND_SIZE, 8.0), _esc(ar), right=554.6, width=176, rtl=True,
                             color="#ffffff"))
    return "".join(out)


def _dashes(left: float, top: float) -> str:
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(518.0)}px; '
            f'font-size:{_p(10.97)}px; line-height:1; color:{_DASH}; white-space:pre; overflow:hidden;">'
            + "-" * 170 + "</div>")


def _info_html(data: dict[str, Any]) -> str:
    customer = data.get("customer") or {}
    out = [_rect(*_INFO, f"border:{_p(1.0)}px solid #000000;"),
           _rect(327.9, 134.6, 328.7, 244.8, "background:#000000;")]
    out += [_dashes(x, y) for x, y in _DASHES]

    size = 9.99
    # Customer half: English caption left, Arabic caption right, value centred.
    for top, en, ar, ar_right, value, ltr in (
        (146.0, "Customer :", "العميل :", 304.5, _one_line(customer.get("name")), False),
        (168.9, "Vat No : ", "الرقم الضريبي :", 315.7, str(customer.get("vat") or ""), True),
        (197.6, "Mobile:", "الجوال  :", 306.2, str(customer.get("phone") or ""), True),
        (226.4, "Adress : ", "العنوان :", 305.4, _one_line(customer.get("address")), False),
    ):
        out.append(_text(top, size, en, left=55.5, width=60))
        out.append(_text(top, size, ar, right=ar_right, width=70, rtl=True))
        if value:
            fitted = _fit(value, 150, size, 8.0)
            out.append(_text(top, fitted, f"<bdi>{_esc(value)}</bdi>", centre=188.0, width=154, rtl=not ltr,
                             wrap=True))

    for top, en, ar, ar_right, value in (
        (147.4, "INVoiCe  NO:", "رقم الفاتورة :", 552.3, str(data.get("invoice_number") or "")),
        (170.3, " Date : ", " التاريخ :", 544.7, _date(data.get("issue_datetime"))),
        (199.0, "INVoiCe  Type :", "نوع الفاتوره :", 552.3, "مدفوع" if _is_paid(data) else "آجل"),
        (227.7, "paid By : ", "طريقة الدفع :", 553.9, str(data.get("payment_label") or "")),
    ):
        out.append(_text(top, size, en, left=335.7, width=80))
        out.append(_text(top, size, ar, right=ar_right, width=70, rtl=True))
        out.append(_text(top, _fit(value, 76, size, 7.5), f"<bdi>{_esc(value)}</bdi>", centre=458.5, width=78,
                         rtl=True))
    return "".join(out)


def _footer_html(seller: dict[str, Any]) -> str:
    out = [_rect(_FOOT_L, 715.8, 563.6, 716.3, "background:#414141;")]
    address = _one_line(seller.get("address"))
    if address:
        out.append(_text(719.35, _fit(address, 495 / 1.22, 9.0, 6.5), f"<bdi>{_esc(address)}</bdi>",
                         centre=_FOOT_CENTRE, width=498 / 1.22, rtl=True, stretch=1.22))
    out.append(_rect(65.7, 731.8, 563.1, 732.3, "background:#5a5a5a;"))
    address_en = _one_line(seller.get("address_en"))
    if address_en and address_en != address:
        out.append(_text(734.35, _fit(address_en, 495 / 1.05, 9.0, 6.5), _esc(address_en), centre=_FOOT_CENTRE,
                         width=498 / 1.05, stretch=1.05))
    out.append(_rect(_FOOT_L, 746.8, _FOOT_R, 763.1, f"background:{_YELLOW};"))
    out.append(_text(749.7, 10.0, _BANK_LINE, centre=_FOOT_CENTRE, width=498 / 1.14, rtl=True, stretch=1.14))
    return "".join(out)


def _columns(show_desc: bool) -> list[tuple[str, str, str, float]]:
    out: list[tuple[str, str, str, float]] = []
    for key, en, ar, width in _COLS:
        if key == "desc" and show_desc:
            out += [(key, en, ar, width - _PRINT_DESC_W), ("pdesc", "Note", "وصف الصنف", _PRINT_DESC_W)]
        else:
            out.append((key, en, ar, width))
    return out


def _head_html(cols: list[tuple[str, str, str, float]]) -> str:
    out = [_rect(_TABLE_L, _HEAD_TOP, _TABLE_R, _HEAD_BOT, f"border:{_p(1.0)}px solid #000000;")]
    left = _TABLE_L
    for key, en, ar, width in cols:
        centre = left + width / 2 - (4.6 if key == "total" else 0.0)
        out.append(_text(272.4, 9.99, en, centre=centre, width=width + 4, color=_DASH))
        if ar:
            out.append(_text(284.4, 9.99, ar, centre=centre, width=width + 4, rtl=True, color=_DASH))
        left += width
    return "".join(out)


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row height in pt: a long name wraps and grows the row (house rule)."""
    chrome = _p(_ROW - _NAME_PT * 1.15)
    px = row_height(str(line.get("name") or ""), base=_p(_ROW), width_px=_p(widths["desc"] - 6),
                    font_px=_p(_NAME_PT), line_height=1.15, chrome=chrome)
    if "pdesc" in widths:
        px = max(px, row_height(str(line.get("print_description") or ""), base=_p(_ROW),
                                width_px=_p(widths["pdesc"] - 6), font_px=_p(_NAME_PT), line_height=1.15,
                                chrome=chrome))
    return px / _SCALE


def _totals_rows(data: dict[str, Any]) -> list[tuple[str, str, float, str]]:
    """(English caption, Arabic caption, its right edge, amount) per totals row."""
    totals = data.get("totals") or {}
    rows = [("Total Bfore Vat", "الاجمالي قبل الضريبة", 444.1,
             _num(totals.get("subtotal", totals.get("taxable", 0))))]
    if _dec(totals.get("discount")):
        rows.append(("Discount", "الخصم", 431.6, _num(totals.get("discount"))))
    rows += [("VAT 15%", "الضريبة", 431.6, _num(totals.get("vat", 0))),
             ("Grand Total", "المبلغ الاجمالي", 442.0, _num(totals.get("total", 0)))]
    return rows


def _rows_floor(data: dict[str, Any]) -> float:
    """The lowest the rows may end on the last page: the totals box follows them
    and the QR, at least ``_QR_GAP`` under it, must not pass ``_QR_BOTTOM_MAX``."""
    return _QR_BOTTOM_MAX - (_QR_BOX[3] - _QR_BOX[1]) - _QR_GAP - len(_totals_rows(data)) * _TOT_ROW - _TOT_GAP


def _stamp_html(uri: str, shift: float) -> str:
    """The stamp, contained («Zoom») in the source's stamp rect. Printed as stored,
    without the shared ``_STAMP_FILTER``: a filtered image is rasterised with soft
    transparent edges, which print as a faint grey outline round the stamp — the
    source has none. The source's stamp picture carries «المدير العام» in its own
    bottom strip, so a stored stamp (ring only) stops above that caption."""
    left, top, right, _bottom = _STAMP_BOX
    bottom = _SIGN_TOP - 1.5
    return (f'<img data-company-stamp="1" src="{uri}" alt="stamp" style="position:absolute; '
            f'left:{_p(left)}px; top:{_p(top + shift)}px; width:{_p(right - left)}px; '
            f'height:{_p(bottom - top)}px; object-fit:contain; display:block;">')


def _totals_html(data: dict[str, Any], top: float) -> str:
    rows = _totals_rows(data)
    count = len(rows)
    out = []
    frame = f"border:{_p(1.0)}px solid {_GRID};"
    for i, (en, ar, ar_right, amount) in enumerate(rows):
        y = top + i * _TOT_ROW
        out.append(_rect(_TOT_L, y, _TOT_M + 1, y + _TOT_ROW + 0.4, frame))
        out.append(_rect(_TOT_M, y, _TOT_V + 1, y + _TOT_ROW + 0.4, frame))
        out.append(_rect(_TOT_V, y, _TOT_R, y + _TOT_ROW + 0.4, frame))
        out.append(_text(y + 4.6, 11.0, en, left=282.7, width=100))
        out.append(_text(y + 4.6, 11.0, ar, right=ar_right, width=110, rtl=True))
        out.append(_text(y + 5.3, 14.0, amount, centre=510.65, width=96))
        if i == 0:
            out.append(_text(y + 4.5, 11.0, "Notes       ملاحظات", centre=161.0, width=230))
        if i == count - 1:
            words = amount_in_words_ghuyum((data.get("totals") or {}).get("total", 0))
            out.append(_text(y + 3.0, _fit(words, 236, 9.99, 7.0), _esc(words), centre=161.0, width=238,
                             rtl=True))
    bottom = top + count * _TOT_ROW
    # A discount row pushes the QR (and the stamp with it) down; else the source's place.
    shift = max(0.0, bottom + _QR_GAP - _QR_BOX[1])
    qr_l, qr_t, qr_r, qr_b = _QR_BOX
    qr_uri = qr_vector_data_uri(data.get("qr_payload"))
    if qr_uri:
        out.append(f'<img src="{qr_uri}" alt="QR" style="position:absolute; left:{_p(qr_l)}px; '
                   f'top:{_p(qr_t + shift)}px; width:{_p(qr_r - qr_l)}px; height:{_p(qr_b - qr_t)}px; '
                   'display:block; background:#ffffff;">')
    seller = data.get("seller") or {}
    stamp_uri = company_stamp_data_uri(seller) if data.get("show_stamp") else ""
    if stamp_uri:
        out.append(_stamp_html(stamp_uri, shift))
    out.append(_text(_SIGN_TOP + shift, 10.0, "المدير العام", centre=_SIGN_CENTRE, width=100, rtl=True,
                     weight=400, stretch=1.17))
    return "".join(out)


def build_invoice_html_v33(data: dict[str, Any]) -> str:
    """Build «غيوم» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    seller = data.get("seller") or {}
    cols = _columns(bool(data.get("show_description")))
    widths = {k: w for k, _e, _a, w in cols}
    header = _band_html(seller) + _info_html(data) + _head_html(cols)
    footer = _footer_html(seller)

    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)

    def row(no: int, line: dict[str, Any]) -> str:
        cells = {
            "no": str(no),
            "sku": f"<bdi>{_esc(line.get('code'))}</bdi>",
            "desc": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "qty": _qty(line.get("qty")),
            "price": _num(line.get("price")),
            "tprice": _num(line.get("before")),
            "vat": _num(line.get("vat_amount")),
            "total": _num(line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))),
        }
        return f'<tr style="height:{_p(_row_h(line, widths))}px;">' + "".join(
            f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in cols) + "</tr>"

    budget = _PAGE_BOT - _ROWS_TOP
    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=budget,
                     budget_last=_rows_floor(data) - _ROWS_TOP)
    count = len(pages)
    sheets = []
    no = 0
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        body = []
        for ln in page_lines:
            no += 1
            body.append(row(no, ln))
        rows_end = _ROWS_TOP + sum(_row_h(ln, widths) for ln in page_lines)
        table = (f'<table class="items" style="left:{_p(_TABLE_L)}px; top:{_p(_ROWS_TOP)}px;">'
                 f'<colgroup>{colgroup}</colgroup><tbody>{"".join(body)}</tbody></table>' if body else "")
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
{table}
{_totals_html(data, rows_end + _TOT_GAP) if last else ""}
{footer}
</div>""")

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_FONT}; color:#000000;
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
  .items {{ position:absolute; border-collapse:collapse; table-layout:fixed; direction:ltr;
            width:{_p(_TABLE_R - _TABLE_L)}px; }}
  .items td {{ box-sizing:border-box; border:{_p(1.0)}px solid {_GRID}; vertical-align:top; text-align:center;
              padding:{_p(4.3)}px {_p(2)}px 0; font-size:{_p(_NUM_PT)}px; line-height:1; font-weight:700;
              white-space:nowrap; overflow:hidden; }}
  .items td.c-no, .items td.c-sku {{ font-size:{_p(_NAME_PT)}px; padding-top:{_p(3.7)}px; }}
  .items td.c-desc, .items td.c-pdesc {{ font-size:{_p(_NAME_PT)}px; padding-top:{_p(3.7)}px; direction:rtl;
              line-height:1.15; white-space:normal; overflow-wrap:anywhere; }}
  .items td.c-qty {{ border-left-width:{_p(1.8)}px; }}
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


__all__ = ["build_invoice_html_v33", "amount_in_words_ghuyum"]
