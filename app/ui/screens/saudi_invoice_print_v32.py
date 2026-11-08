"""«شيم5» — a replica of the tax invoice the user supplied on 2026-10-23
(``شيم5.pdf``: شركة شيم المجد للتجارة → شركة خبراء الجمال المتطورة, invoice 4427,
four US-Letter pages printed from a Microsoft Access report).

A *layout* replica, like «ثمار اليرموك» (v31): the seller block, the customer
box, the items, the totals and the QR come live from the shared ``data`` dict.
The source has no logo, so none is printed.

Access prints the whole report header (seller block, «فاتورة ضريبية / Tax
Invoice», the invoice-no / date / payment rows, the QR and the customer box) at
the top of EVERY page and the totals box («Amount (in Words)» · «Sub Total» ·
«Vat» · «Discount» · «Total Amount» · signatures) as a PAGE FOOTER at the foot of
every page, each carrying the final totals. This template does the same; the
rows of the items table fill the room between them, ten design rows a page.

What the program has no data for, and how it prints:

* «Advance 0.00» and the Paid / Balance pair: a cash invoice prints the total as
  paid and «Balance 0.00»; a credit invoice prints 0.00 paid and its total as the
  balance;
* «Paymentn Mode» prints «نقدا» for a cash invoice, as the source, otherwise the
  invoice's payment label;
* «رقم الجوال» prints the customer's phone, blank when none is stored;
* «Amount (in Words)» prints the real total in English words (the source's
  «Ninety-two thousand Saudi Riyals» does not match its own total).

Static captions are copied verbatim, the source's spellings included («Paymentn
Mode», «Addre», «Cpde», «Resiever Sign»). The column titled «Vat Rate / قيمة
الضريبة» holds the line's VAT amount, as the source's does.

Geometry, measured from the source with PyMuPDF, is kept in source points and
scaled ×4/3 onto the 816×1056 sheet (the source is Letter too, so it maps 1:1).
The QR is the source's own: same size (90.8pt = 121px) and place, not the shared
``QR_PRINT_PX`` (user 2026-10-23: «100% identical»). Font: Arial Bold
throughout, the source's Arial-BoldMT (a Windows system
face that carries Arabic, so nothing is bundled).
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.models.sales_invoice import is_paid_payment
from app.ui.screens.invoice_pagination import paginate, text_em, wrapped_lines, sheet_style
from app.ui.screens.saudi_invoice_print import (
    _STAMP_FILTER,
    company_stamp_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)

# ---------------------------------------------------------------------------
# Geometry — source points (Letter, 612 × 792) → sheet px.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = _SHEET_W / 612.0


def _p(pt: float) -> float:
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 2)


_FONT = "'Arial','Liberation Sans',sans-serif"
_INK = "#000000"
_RULE = "#242732"            # the totals footer's rules
_BAND = "#e7e6e6"            # the items-head cells

_ROWS_TOP = 380.3            # first row
_ROW = 28.7                  # design row pitch (two name lines fit)
_NAME_LINE = 11.8            # name line pitch
_FOOT_TOP = 667.7            # the page footer (totals box)
_ROWS_ROOM = _FOOT_TOP - _ROWS_TOP
_STAMP_H = 80.0
_STAMP_MIN = 48.0           # room needed above the footer for the stamp
# The QR sits exactly where the source's does, at the source's own size (user
# 2026-10-23: «100% identical … frames exactly the size of the frames»).
_QR_LEFT, _QR_TOP, _QR_SIZE = 460.9, 170.5, 90.8
QR_PX_V32 = _p(_QR_SIZE)

# Items head cells (key → left, right) per layout. The default is the source's
# own (unit shown, no description column); the others hand the dropped / added
# column's room to its neighbours.
_HEAD_DEFAULT = (("code", 27.0, 77.2), ("desc", 77.5, 228.6), ("unit", 228.9, 272.0), ("qty", 272.1, 315.3),
                 ("price", 315.4, 387.4), ("vat", 387.2, 471.4), ("total", 472.6, 557.5))
_HEAD_NO_UNIT = (("code", 27.0, 77.2), ("desc", 77.5, 272.0), ("qty", 272.1, 315.3),
                 ("price", 315.4, 387.4), ("vat", 387.2, 471.4), ("total", 472.6, 557.5))
_HEAD_PDESC = (("code", 27.0, 77.2), ("desc", 77.5, 190.0), ("pdesc", 190.3, 262.0), ("unit", 262.3, 300.0),
               ("qty", 300.3, 335.0), ("price", 335.3, 395.0), ("vat", 395.3, 471.4), ("total", 472.6, 557.5))
_HEAD_PDESC_NO_UNIT = (("code", 27.0, 77.2), ("desc", 77.5, 205.0), ("pdesc", 205.3, 290.0),
                       ("qty", 290.3, 330.0), ("price", 330.3, 395.0), ("vat", 395.3, 471.4),
                       ("total", 472.6, 557.5))

_HEAD_TEXT = {
    "code": ("رقم الصنف /", "Cpde"),
    "unit": ("unit", "الوحدة"),
    "qty": ("Qty", "الكمية"),
    "price": ("Unit price", "سعر الوحدة"),
    "vat": ("Vat Rate", "قيمة الضريبة"),
    "total": ("Total Amount", "المبلغ الإجمالى"),
    "pdesc": ("وصف الصنف", ""),
}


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
    return f"{_dec(value).normalize():f}"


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


def _is_cash(data: dict[str, Any]) -> bool:
    label = str(data.get("payment_label") or data.get("payment_type") or "").lower()
    return "نقد" in label or "cash" in label


def _is_paid(data: dict[str, Any]) -> bool:
    """Paid on the invoice: نقدي, تحويل, شيك or نقاط بيع — anything but آجل."""
    return is_paid_payment(data.get("payment_label") or data.get("payment_type"))


def amount_in_words_shiyam(total: Any) -> str:
    """The total in English words, the source's style: «Seven thousand one
    hundred and seventy-three Saudi Riyals and seventy Halalas»."""
    amount = _dec(total).quantize(Decimal("0.01"), ROUND_HALF_UP)
    riyals = int(amount)
    halalas = int((amount - riyals) * 100)
    try:
        from num2words import num2words

        def words(n: int) -> str:
            return num2words(n, lang="en").replace(",", "")
    except Exception:  # noqa: BLE001 - digits if the library is missing
        def words(n: int) -> str:
            return str(n)
    text = f"{words(riyals)} Saudi Riyals"
    if halalas:
        text += f" and {words(halalas)} Halalas"
    return text[:1].upper() + text[1:]


def _fit(text: str, width: float, size: float, floor: float = 7.0) -> float:
    """The font size (pt) at which one line of ``text`` fits ``width`` pt."""
    need = text_em(text) * size
    if need <= width:
        return size
    return max(floor, round(size * width / need, 2))


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _text(left: float, top: float, width: float, size: float, body: str, *, align: str = "left",
          rtl: bool = False, extra: str = "") -> str:
    """One absolutely placed line, ``top`` = the source's glyph-box top."""
    direction = "rtl" if rtl else "ltr"
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top - 0.15)}px; width:{_p(width)}px; '
            f'direction:{direction}; text-align:{align}; font-size:{_p(size)}px; line-height:1.15; '
            f'white-space:nowrap; overflow:hidden; {extra}">{body}</div>')


def _rect(left: float, top: float, right: float, bottom: float, *, border: str = "", fill: str = "") -> str:
    style = f"background:{fill};" if fill else ""
    if border:
        style += f"border:{border}; box-sizing:border-box;"
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'height:{_p(bottom - top)}px; {style}"></div>')


def _header_html(data: dict[str, Any], head: tuple[tuple[str, float, float], ...]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    out = []

    # Seller block, right-aligned on x = 559.3.
    seller_lines = [
        _esc(seller.get("name")),
        _esc(seller.get("address")).replace("\n", "، "),
        f'الرقم الضريبى : <bdi>{_esc(seller.get("vat"))}</bdi>',
        f'س ت&nbsp;&nbsp;: <bdi>{_esc(seller.get("cr"))}</bdi>',
    ]
    plain = [str(seller.get("name") or ""), str(seller.get("address") or ""),
             f"الرقم الضريبى : {seller.get('vat') or ''}", f"س ت : {seller.get('cr') or ''}"]
    for i, (line, raw) in enumerate(zip(seller_lines, plain)):
        size = _fit(raw, 370.0, 11.98)
        out.append(_text(189.3, 29.6 + 21.55 * i, 370.0, size, line, align="right", rtl=True))

    # Title, centred on x ≈ 273.
    out.append(_text(173.0, 121.7, 200.0, 15.97, "فاتورة ضريبية", align="center", rtl=True))
    out.append(_text(174.3, 140.5, 200.0, 15.97, "Tax Invoice", align="center"))

    # Invoice no / date / payment: caption at x = 41.9, value centred on 243.3.
    payment = "نقدا" if _is_cash(data) else _esc(data.get("payment_label"))
    meta = (
        ("Invoice No&nbsp; / <bdi>رقم الفاتورة</bdi>", f"<bdi>{_esc(data.get('invoice_number'))}</bdi>"),
        ("Date / <bdi>تاريخ</bdi>", _esc(_date(data.get("issue_datetime")))),
        ("Paymentn Mode&nbsp; / <bdi>طريقة الدفع</bdi>", f"<bdi>{payment}</bdi>"),
    )
    for i, (cap, val) in enumerate(meta):
        top = 171.9 + 19.75 * i
        out.append(_text(41.9, top, 160.0, 9.99, cap))
        out.append(_text(183.3, top, 120.0, 9.99, val, align="center"))

    # QR: the source's own size and place.
    qr_uri = qr_vector_data_uri(data.get("qr_payload"))
    if qr_uri:
        out.append(f'<img src="{qr_uri}" alt="QR" style="position:absolute; left:{_p(_QR_LEFT)}px; '
                   f'top:{_p(_QR_TOP)}px; width:{QR_PX_V32}px; height:{QR_PX_V32}px; '
                   'display:block; background:#ffffff;">')

    # Customer box: three rows of ruled cells.
    border = f"{_p(1.0)}px solid {_INK}"
    for top, bottom in ((270.6, 285.3), (284.9, 299.6), (299.2, 314.0)):
        out.append(_rect(40.9, top, 171.6, bottom, border=border))
    out.append(_rect(170.6, 270.6, 560.9, 285.3, border=border))
    out.append(_rect(170.6, 284.9, 560.9, 299.6, border=border))
    out.append(_rect(170.6, 299.2, 294.2, 314.0, border=border))
    out.append(_rect(293.2, 299.2, 438.4, 314.0, border=border))
    out.append(_rect(437.4, 299.2, 560.9, 314.0, border=border))
    out.append(_text(42.4, 272.1, 128.0, 9.99, "Mr / Mrs/ <bdi>السيد / السيدة</bdi>"))
    out.append(_text(42.4, 286.4, 128.0, 9.99, "Addre /<bdi>العنوان</bdi>"))
    out.append(_text(42.4, 300.8, 128.0, 9.99, "Mobile / <bdi>رقم الجوال</bdi>"))
    out.append(_text(294.7, 300.8, 142.0, 9.99, "Vat / <bdi>الرقم الضريبى</bdi>"))
    name = str(customer.get("name") or "")
    address = str(customer.get("address") or "").replace("\n", "، ")
    out.append(_text(172.6, 272.1, 386.3, _fit(name, 384.0, 9.99), _esc(name), align="center", rtl=True))
    out.append(_text(172.6, 286.4, 386.3, _fit(address, 384.0, 9.99), _esc(address), align="center", rtl=True))
    out.append(_text(172.6, 300.8, 120.0, 9.99, f"<bdi>{_esc(customer.get('phone'))}</bdi>", align="center"))
    out.append(_text(439.4, 300.8, 119.5, 9.99, f"<bdi>{_esc(customer.get('vat'))}</bdi>", align="center"))

    # Items head: grey cells between two heavy rules.
    for key, left, right in head:
        out.append(_rect(left, 342.8, right, 378.6, fill=_BAND))
        if key == "desc":
            out.append(_text(left, 358.6, right - left, 8.98, "Description / <bdi>البيان</bdi>", align="center"))
            continue
        top_text, bottom_text = _HEAD_TEXT[key]
        if key == "code":
            out.append(_text(left, 347.8, right - left, 8.98, f"<bdi>{top_text}</bdi>", align="center"))
            out.append(_text(left, 358.6, right - left, 8.98, bottom_text, align="center"))
        elif key == "pdesc":
            out.append(_text(left, 355.0, right - left, 8.98, f"<bdi>{top_text}</bdi>", align="center"))
        else:
            out.append(_text(left, 349.9, right - left, 8.98, top_text, align="center"))
            out.append(_text(left, 360.7, right - left, 8.98, f"<bdi>{bottom_text}</bdi>", align="center"))
    out.append(_rect(27.0, 342.8, 557.6, 344.3, fill=_INK))
    out.append(_rect(27.0, 378.7, 557.6, 380.2, fill=_INK))
    return "".join(out)


def _body_boxes(head: tuple[tuple[str, float, float], ...]) -> dict[str, tuple[float, float]]:
    """Where each row value sits (left, right in pt). The source's own layout is
    measured; the code runs from 30.7 under the head's description cell, the name
    starts 54.1pt into that cell, and every figure sits 3.2pt right of its head (the unit 1.2pt left)."""
    cells = {key: (left, right) for key, left, right in head}
    desc_l, desc_r = cells["desc"]
    boxes = {"code": (30.7, desc_l + 53.6), "desc": (desc_l + 54.1, desc_r + 3.0)}
    if "pdesc" in cells:
        boxes["code"] = (30.7, desc_l + 32.5)
        boxes["desc"] = (desc_l + 33.0, desc_r)
        boxes["pdesc"] = (cells["pdesc"][0] + 2.0, cells["pdesc"][1] - 2.0)
    for key in ("unit", "qty", "price", "vat", "total"):
        if key in cells:
            left, right = cells[key]
            shift = -1.2 if key == "unit" else 3.2
            boxes[key] = (left + shift, right + shift)
    return boxes


def _row_h(line: dict[str, Any], boxes: dict[str, tuple[float, float]]) -> float:
    """Row height in pt: two name lines fit the design row, a longer name grows it."""
    left, right = boxes["desc"]
    lines = wrapped_lines(str(line.get("name") or ""), _p(right - left), _p(9.99))
    if "pdesc" in boxes:
        pl, pr = boxes["pdesc"]
        lines = max(lines, wrapped_lines(str(line.get("print_description") or ""), _p(pr - pl), _p(8.98)))
    return max(_ROW, 1.4 + lines * _NAME_LINE + 3.0)


def _row_html(line: dict[str, Any], top: float, height: float, boxes: dict[str, tuple[float, float]]) -> str:
    out = []
    left, right = boxes["code"]
    out.append(_text(left, top + 7.1, right - left, 9.99, f"<bdi>{_esc(line.get('code'))}</bdi>"))
    left, right = boxes["desc"]
    out.append(f'<div class="name" style="left:{_p(left)}px; top:{_p(top + 1.4 - 0.3)}px; '
               f'width:{_p(right - left)}px; height:{_p(height - 1.4)}px;">{_esc(line.get("name"))}</div>')
    if "pdesc" in boxes:
        left, right = boxes["pdesc"]
        out.append(f'<div class="name pdesc" style="left:{_p(left)}px; top:{_p(top + 1.4 - 0.3)}px; '
                   f'width:{_p(right - left)}px; height:{_p(height - 1.4)}px;">'
                   f'{_esc(line.get("print_description"))}</div>')
    total = line.get("total", _dec(line.get("before")) + _dec(line.get("vat_amount")))
    values = {
        "unit": f"<bdi>{_esc(line.get('unit'))}</bdi>",
        "qty": _qty(line.get("qty")),
        "price": _num(line.get("price")),
        "vat": _num(line.get("vat_amount")),
        "total": _num(total),
    }
    for key, body in values.items():
        if key in boxes:
            left, right = boxes[key]
            out.append(_text(left, top + 7.1, right - left, 9.99, body, align="center"))
    return "".join(out)


def _footer_html(data: dict[str, Any]) -> str:
    """The Access page footer: words · Sub Total / Vat / Discount / Total Amount ·
    the paid line · the two signature boxes. Same final totals on every page."""
    totals = data.get("totals") or {}
    total = _dec(totals.get("total"))
    out = []
    border = f"{_p(1.0)}px solid {_RULE}"
    for left, top, right, bottom in (
        (29.1, 667.7, 142.9, 703.6), (141.8, 667.7, 301.5, 703.6), (300.5, 667.7, 416.7, 703.5),
        (415.7, 667.7, 560.6, 703.5), (29.1, 703.4, 301.6, 726.3), (300.5, 703.4, 416.7, 726.1),
        (415.7, 703.4, 560.6, 726.1), (300.5, 725.0, 416.7, 747.7), (415.7, 725.0, 560.6, 747.7),
        (300.5, 746.6, 416.7, 769.3), (415.7, 746.6, 560.6, 769.3), (29.1, 725.0, 171.7, 769.3),
        (170.6, 725.0, 301.5, 769.3),
    ):
        out.append(_rect(left, top, right, bottom, border=border))

    out.append(_text(30.1, 679.9, 111.8, 9.0, "Amount (in Words)", align="center"))
    words = amount_in_words_shiyam(total)
    one_line = text_em(words) * 9.0 <= 154.0
    size = 9.0 if one_line else max(6.5, min(9.0, 2 * 154.0 / (text_em(words) * 1.05)))
    out.append(f'<div class="words" style="left:{_p(142.8)}px; top:{_p(668.6)}px; width:{_p(157.7)}px; '
               f'height:{_p(34.0)}px; font-size:{_p(size)}px;"><div>{_esc(words)}</div></div>'
               if not one_line else _text(142.8, 679.9, 157.7, 9.0, _esc(words), align="center"))

    rows = (
        (679.9, "Sub Total", "حاصل جمع", 315.2, 402.0, totals.get("subtotal", totals.get("taxable", 0))),
        (710.0, "Vat", "ضريبة", 311.7, 408.0, totals.get("vat", 0)),
        (731.5, "Discount", "خصم", 311.7, 408.0, totals.get("discount", 0)),
        (753.1, "Total Amount", "مجموع", 315.3, 404.5, total),
    )
    for top, en, ar, left, right, amount in rows:
        out.append(f'<div class="pair" style="left:{_p(left)}px; top:{_p(top - 0.15)}px; '
                   f'width:{_p(right - left - 2.5)}px;"><span>{en}</span><bdi>{ar}</bdi></div>')
        out.append(_text(416.7, top, 142.9, 9.0, _num(amount), align="center"))

    paid = total if _is_paid(data) else Decimal("0")
    out.append(_text(58.6, 710.0, 90.0, 9.0, "Advance 0.00 Paid"))
    out.append(_rect(135.2, 707.7, 206.8, 722.0, fill="#ffffff"))
    out.append(_text(135.2, 709.1, 71.6, _fit(_num(paid), 70.0, 9.0), _num(paid), align="center"))
    balance = f"Balance {_num(total - paid)}"
    out.append(_text(206.8, 710.0, 68.3, _fit(balance, 68.3, 9.0), balance, align="right"))
    out.append(f'<div class="pair" style="left:{_p(34.4)}px; top:{_p(726.35)}px; width:{_p(132.3)}px;">'
               '<span>Resiever Sign</span><bdi>توقيع المستلم</bdi></div>')
    out.append(f'<div class="pair" style="left:{_p(173.2)}px; top:{_p(726.35)}px; width:{_p(126.1)}px;">'
               '<span>Salesman Sign</span><bdi>توقيع البائع</bdi></div>')
    return "".join(out)


def _stamp_html(uri: str, free: float) -> str:
    """The company stamp on the last page: in the room the rows leave above the
    footer when there is enough, else shrunk into the «Salesman Sign» box — so a
    stamp never pushes a full page's rows onto another sheet."""
    if free >= _STAMP_MIN:
        height = min(_STAMP_H, free - 4.0)
        left, top, width = 176.0, _FOOT_TOP - 2.0 - height, 120.0
    else:
        left, top, width, height = 171.6, 737.0, 128.9, 31.3
    return (f'<div data-company-stamp="1" style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; '
            f'width:{_p(width)}px; height:{_p(height)}px;"><img src="{uri}" alt="stamp" style="width:100%; '
            f'height:100%; object-fit:contain; display:block; filter:{_STAMP_FILTER};"></div>')


def build_invoice_html_v32(data: dict[str, Any]) -> str:
    """Build «شيم5» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    show_unit = data.get("show_unit", True) is not False
    show_desc = bool(data.get("show_description"))
    if show_desc:
        head = _HEAD_PDESC if show_unit else _HEAD_PDESC_NO_UNIT
    else:
        head = _HEAD_DEFAULT if show_unit else _HEAD_NO_UNIT
    boxes = _body_boxes(head)
    header = _header_html(data, head)
    footer = _footer_html(data)

    seller = data.get("seller") or {}
    stamp_uri = company_stamp_data_uri(seller) if data.get("show_stamp") else ""
    pages = paginate(lines, lambda ln: _row_h(ln, boxes), budget=_ROWS_ROOM, budget_last=_ROWS_ROOM)
    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        top = _ROWS_TOP
        rows = []
        for line in page_lines:
            height = _row_h(line, boxes)
            rows.append(_row_html(line, top, height, boxes))
            top += height
        stamp = _stamp_html(stamp_uri, _FOOT_TOP - top) if stamp_uri and index == count else ""
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=index == count)}">
{header}
{"".join(rows)}
{stamp}
{footer}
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
  bdi {{ unicode-bidi:isolate; }}
  .name {{ position:absolute; direction:rtl; text-align:left; font-size:{_p(9.99)}px;
           line-height:{_p(_NAME_LINE)}px; overflow:hidden; overflow-wrap:anywhere; }}
  .name.pdesc {{ text-align:center; font-size:{_p(8.98)}px; }}
  .words {{ position:absolute; display:flex; align-items:center; justify-content:center; text-align:center;
            line-height:1.15; overflow:hidden; }}
  .pair {{ position:absolute; display:flex; justify-content:space-between; font-size:{_p(9.0)}px;
           line-height:1.15; white-space:nowrap; }}
  .pair bdi {{ direction:rtl; }}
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


__all__ = ["build_invoice_html_v32", "amount_in_words_shiyam", "QR_PX_V32"]
