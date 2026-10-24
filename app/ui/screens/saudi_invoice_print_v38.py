"""«تموينات» — a replica of the tax invoice the user supplied on 2026-10-24
(``أسواق عبدالله العصيمي ف رقم 7610.pdf``: تموينات مناير المهد للتجارة → أسواق
عبدالله بن مسحل بن محمد العصيمي للتجارة, invoice 7610, one A4 page printed through
«Microsoft Print to PDF»).

A *layout* replica, like «ركن نصر» (v37): the seller (Arabic and English names,
addresses, VAT, CR), the buyer, the items, the totals, the amount in words, the
QR and the stamp come live from the shared ``data`` dict; every caption is the
source's own («اســــم العميل» with its kashida, «اســـــم الصنف»).

What the program has no data for, and how it prints:

* the source has no logo, so none is printed;
* «فاتورة مبيعات آجل» follows the invoice's payment type («… نقدي» for cash);
* the «المجموع» row sums the quantity, VAT and «الإجمالي» columns of every line;
  its «السعر» cell prints the source's own «0»;
* a discount, which the source has no line for, adds «الخصم» under the
  pre-VAT total only when there is one;
* the stamp sits where the source's does, under the frame at the bottom left,
  when «إظهار الختم» is ticked;
* «وصف الصنف» (``show_description``) is a column of its own left of «اسم الصنف»,
  carved out of the name column; with «إظهار الوحدة» off the name column takes
  the unit column's width.

The source prints a fixed table of 15 ruled rows above «المجموع»; a shorter
invoice keeps the empty ruled rows, a longer one paginates
(:mod:`invoice_pagination`) — the header repeats on every page, the rows fill
the frame on the pages before the last, and «المجموع», the totals, the QR and
the footer print on the last page only.

Geometry, measured from the A4 source with PyMuPDF, is kept in source points and
scaled ×1056/841.89 onto the 816×1056 Letter sheet (the whole A4 page, centred),
as «ثمار اليرموك» does. The QR is the source's own size and place (90.2 pt), not
the shared print size, like the Access replicas v32–v37.

Fonts as the source: Times New Roman Bold (a Windows system face, Arabic
included) for everything, Arial Narrow Bold (Windows) for the «TAX NO» line. The
title «فاتورة مبيعات آجل» is set in PT Bold Heading in the source, an Office
font that is neither on Windows nor free to ship; its stand-in is Lalezar (SIL
OFL, bundled as ``lalezar_arabic_400.woff2`` from Fontsource), the closest free
face to it.
"""

from __future__ import annotations

import base64
import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import page_foot, paginate, row_height, sheet_style
from app.ui.screens.saudi_invoice_print import (
    _ASSETS_DIR,
    _STAMP_FILTER,
    company_stamp_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)

# ---------------------------------------------------------------------------
# Geometry — source points (A4, 595.32 × 841.92), scaled onto the Letter sheet.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = _SHEET_H / 841.92
_OFF_X = round((_SHEET_W - 595.32 * _SCALE) / 2, 2)


def _p(pt: float) -> float:
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 2)


def _x(pt: float) -> float:
    return round(_OFF_X + pt * _SCALE, 2)


_TIMES = "'Times New Roman','Liberation Serif','Times',serif"
_NARROW = "'Arial Narrow','Liberation Sans Narrow','Arial',sans-serif"
_HEADING = "'Lalezar38','Times New Roman',serif"
_INK = "#000000"
_NAVY = "#000080"            # the customer box and the amount in words

# Font metrics (ascent, descent in ems) — a text line is placed by its baseline.
_TIMES_M = (0.891, 0.216)
_NARROW_M = (0.932, 0.210)
_HEADING_M = (0.979, 0.588)

# Lalezar is narrower than the source's PT Bold Heading at the same size: the
# title is set to the source's ink width and height («فاتورة مبيعات آجل»,
# 85.6 × 13.6 pt) rather than its nominal 12 pt.
_TITLE_SIZE = 13.45
_TITLE_BASE = 163.7
# Chromium seats a Times line ~0.05 em higher than its metrics say.
_BASELINE_FIX = 0.05

_L, _R = 10.8, 581.04        # the inner frame's sides; every box spans them
_MID = (_L + _R) / 2

# Items table: column edges, physical right → left, and the head / row heights.
_COLS = (
    ("no", "م", 581.04),
    ("code", "رمز الصنف", 553.68),
    ("name", "اســـــم الصنف", 503.28),
    ("unit", "الوحدة", 299.52),
    ("price", "السعر", 263.52),
    ("qty", "الكمية", 215.28),
    ("after", "السعر بعد الضريبة", 179.28),
    ("vat", "قيمة الضريبة", 123.12),
    ("before", "الإجمالي", 66.96),
)
_HEAD_TOP = 286.56
_ROWS_TOP = 315.36
_ROW = 16.56
_ROW_FONT = 9.96
_ROW_BASE = 11.16            # row top → baseline
_HEAD_FONT = 12.0
_HEAD_BASE = (12.84, 26.64)  # head top → baseline of its first / second line
_SUM_TOP = 563.76            # «المجموع» row, on the last page
_SUM_FONT = 12.0
_SUM_BASE = 13.2
_PAGE_BOT = 720.0            # rows fill the frame down to here on earlier pages
_CELL_RULE = 0.375
_DESC_W = 70.0               # «وصف الصنف», carved out of «اســـــم الصنف» when ticked
# Pads from the cell's right edge to the text, per column (the source's own).
_PAD = {"no": 4.0, "code": 4.36, "name": 6.07, "pdesc": 6.07, "unit": 4.4}
_NUM_PAD = 4.4

# Last-page band: totals (right), QR (left), words, the footer name strip.
_BAND_TOP = 581.76
_FRAME_BOT = 728.64
_QR_L, _QR_T, _QR_SIZE = 14.4, 581.78, 90.23
QR_PX = _p(_QR_SIZE)
_TOT_BASES = (591.6, 615.36, 636.96, 658.56)
_TOT_FONT = 11.04
_WORDS_BASE = 683.16
_FOOT_TOP, _FOOT_BOT = 689.76, 709.2
_STAMP = (38.25, 735.38, 60.0, 61.35)   # left, top, width, height — under the frame

# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
_AR_RANGE = ("U+0600-06FF,U+0750-077F,U+0870-088E,U+0890-0891,U+0898-08E1,U+08E3-08FF,"
             "U+200C-200E,U+2010-2011,U+204F,U+2E41,U+FB50-FDFF,U+FE70-FE74,U+FE76-FEFC")
_FONT_CACHE: dict[str, str] = {}


def _font_face_css() -> str:
    """``@font-face`` for the bundled Lalezar Arabic subset (title stand-in)."""
    name = "lalezar_arabic_400.woff2"
    if name not in _FONT_CACHE:
        try:
            raw = (_ASSETS_DIR / name).read_bytes()
            _FONT_CACHE[name] = "data:font/woff2;base64," + base64.b64encode(raw).decode("ascii")
        except OSError:
            _FONT_CACHE[name] = ""
    uri = _FONT_CACHE[name]
    if not uri:
        return ""
    return (f"@font-face {{ font-family:'Lalezar38'; src:url({uri}) format('woff2'); "
            f"unicode-range:{_AR_RANGE}; }}")


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _num(value: Any) -> str:
    """The source's general number format: 2 dp at most, no trailing zeros, no
    thousands separator («21260.09», «10521.5», «12943»)."""
    text = f"{_dec(value).quantize(Decimal('0.01'), ROUND_HALF_UP):f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _date(value: Any) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%Y/%m/%d")
    text = str(value or "")[:10]
    try:
        return datetime.date.fromisoformat(text).strftime("%Y/%m/%d")
    except ValueError:
        return text


def _one_line(text: Any) -> str:
    """A stored multi-line address as the source's single line."""
    return " - ".join(part.strip() for part in str(text or "").splitlines() if part.strip())


def _price_after_vat(line: dict[str, Any]) -> Decimal:
    rate = _dec(line.get("vat_rate") if line.get("vat_rate") not in (None, "") else 15)
    return _dec(line.get("price")) * (1 + rate / 100)


def _words(total: Any) -> str:
    """«فقط مئتان و خمسون ألفاً … ريال سعودي و ثلاثة عشر هللة لا غير» — the source's
    wording: the conjunction stands apart, «ريال سعودي», halalas after it."""
    amount = _dec(total).quantize(Decimal("0.01"), ROUND_HALF_UP)
    riyals = int(amount)
    halalas = int((amount - riyals) * 100)
    try:
        from num2words import num2words

        def spell(n: int) -> str:
            return " ".join(num2words(n, lang="ar").split())
    except Exception:  # noqa: BLE001 - fall back to digits if the lib is missing
        def spell(n: int) -> str:
            return str(n)
    text = f"فقط {spell(riyals)} ريال سعودي"
    if halalas:
        text += f" و {spell(halalas)} هللة"
    return text + " لا غير"


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _line(left: float, right: float, base: float, size: float, body: str, *, align: str = "right",
          rtl: bool = True, font: str = _TIMES, metrics: tuple[float, float] = _TIMES_M,
          wrap: bool = False, extra: str = "") -> str:
    """One text line between ``left`` and ``right`` (pt) sitting on ``base``."""
    asc, desc = metrics
    top = base - asc * size + (_BASELINE_FIX * size if font == _TIMES else 0.0)
    space = "normal; overflow-wrap:anywhere" if wrap else "nowrap; overflow:hidden"
    return (f'<div style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'direction:{"rtl" if rtl else "ltr"}; text-align:{align}; font-family:{font}; '
            f'font-size:{_p(size)}px; line-height:{_p((asc + desc) * size)}px; white-space:{space}; '
            f'{extra}">{body}</div>')


def _rect(x0: float, y0: float, x1: float, y1: float, width: float, colour: str = _INK, *,
          radius: float = 0.0) -> str:
    """A stroked rectangle whose stroke is centred on the source's path."""
    corner = f" border-radius:{_p(radius + width / 2)}px;" if radius else ""
    return (f'<div style="position:absolute; box-sizing:border-box; left:{_x(x0 - width / 2)}px; '
            f'top:{_p(y0 - width / 2)}px; width:{_p(x1 - x0 + width)}px; height:{_p(y1 - y0 + width)}px; '
            f'border:{_p(width)}px solid {colour};{corner}"></div>')


def _ltr(value: Any) -> str:
    return f'<bdi dir="ltr">{_esc(value)}</bdi>'


def _header_html(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    out = [
        # The double rounded frame, the header box, the title band, the customer box.
        _rect(9.36, 15.13, 582.48, 728.64, 0.72, radius=7.2),
        _rect(_L, 16.57, _R, 727.2, 0.72, radius=7.2),
        _rect(_L, 16.56, _R, _HEAD_TOP, 0.72),
        _rect(_L, 141.84, _R, 172.08, 0.96),
        _rect(_L, 182.88, _R, 280.07, 1.68, _NAVY),
    ]

    # Seller, English (left) and Arabic (right).
    out.append(_line(23.9, 300.0, 29.4, 14.04, _esc(seller.get("name_en")), align="left", rtl=False))
    out.append(_line(245.0, 554.41, 30.04, 15.96, _esc(seller.get("name"))))
    vat, cr = seller.get("vat"), seller.get("cr")
    left = (
        (122.0, 55.8, f"TAX NO :&nbsp; {_esc(vat)}" if vat else "", _NARROW, _NARROW_M),
        (122.76, 77.28, f"CR NO : {_esc(cr)}" if cr else "", _TIMES, _TIMES_M),
        (126.03, 101.04, _esc(_one_line(seller.get("address_en"))), _TIMES, _TIMES_M),
    )
    for centre, base, body, font, metrics in left:
        if body:
            out.append(_line(centre - 110, centre + 110, base, 12.0, body, align="center", rtl=False,
                             font=font, metrics=metrics))
    out.append(_line(380.0, 563.71, 55.32, 12.0, "الرقم الضريبي : "))
    if vat:
        out.append(_line(402.65, 502.65, 55.32, 12.0, _ltr(vat), align="center"))
    out.append(_line(380.0, 557.47, 76.92, 12.0, "السجل التجاري:"))
    if cr:
        out.append(_line(393.16, 493.16, 76.92, 12.0, _ltr(cr), align="center"))
    out.append(_line(380.0, 557.47, 101.04, 12.0, "العنوان :"))
    address = _one_line(seller.get("address"))
    if address:
        out.append(_line(365.6, 519.6, 101.04, 12.0, f"<bdi>{_esc(address)}</bdi>", align="center",
                         wrap=True))

    # Title, then the band: date (left), sales-invoice title (centre), number (right).
    out.append(_line(_MID - 100, _MID + 100, 124.08, 14.04, "فاتورة ضريبية", align="center"))
    out.append(_line(21.0, 200.0, 160.32, 11.04, f"التاريخ : {_ltr(_date(data.get('issue_datetime')))}",
                     align="left"))
    title = " ".join(part for part in ("فاتورة مبيعات", _esc(data.get("payment_label"))) if part)
    out.append(_line(_MID - 120, _MID + 120, _TITLE_BASE, _TITLE_SIZE, title, align="center", font=_HEADING,
                     metrics=_HEADING_M, extra="font-weight:400;"))
    out.append(_line(380.0, 568.4, 162.12, 12.96, f"رقم الفاتورة: {_ltr(data.get('invoice_number'))}"))

    # Customer box.
    out.append(_line(15.0, 570.32, 202.08, 14.28,
                     f"اســــم العميل : <bdi>{_esc(customer.get('name'))}</bdi>", wrap=True))
    out.append(_line(15.0, 575.89, 217.32, 12.0,
                     f"عنوان العميل : <bdi>{_esc(_one_line(customer.get('address')))}</bdi>", wrap=True))
    vat_c = customer.get("vat")
    out.append(_line(15.0, 575.72, 240.96, 14.28,
                     f"الرقم الضريبي للعميل : {_ltr(vat_c)}" if vat_c else "الرقم الضريبي للعميل : "))
    return "".join(out)


def _columns(show_unit: bool, show_desc: bool) -> list[tuple[str, str, float, float]]:
    """(key, title, right edge, width) in pt, physical right → left."""
    edges = [c[2] for c in _COLS] + [_L]
    widths = {c[0]: edges[i] - edges[i + 1] for i, c in enumerate(_COLS)}
    if not show_unit:
        widths["name"] += widths.pop("unit")
    if show_desc:
        widths["name"] -= _DESC_W
    out, right = [], _R
    for key, title, _edge in _COLS:
        if key not in widths:
            continue
        out.append((key, title, right, widths[key]))
        right -= widths[key]
        if key == "name" and show_desc:
            out.append(("pdesc", "وصف الصنف", right, _DESC_W))
            right -= _DESC_W
    return out


def _head_html(cols: list[tuple[str, str, float, float]]) -> str:
    """The head row: ruled cells, single titles centred, the two two-line titles
    («قيمة / الضريبة», «السعر بعد / الضريبة») flush left as the source sets them."""
    out = []
    for key, title, right, width in cols:
        left = right - width
        out.append(_rect(left, _HEAD_TOP, right, _ROWS_TOP, _CELL_RULE))
        if key == "vat":
            out.append(_line(left + 11.88, right, _HEAD_TOP + _HEAD_BASE[0], _HEAD_FONT, "قيمة", align="left"))
            out.append(_line(left + 11.88, right, _HEAD_TOP + _HEAD_BASE[1], _HEAD_FONT, "الضريبة",
                             align="left"))
        elif key == "after":
            out.append(_line(left + 9.24, right, _HEAD_TOP + _HEAD_BASE[0], _HEAD_FONT, "السعر بعد",
                             align="left"))
            out.append(_line(left + 9.12, right, _HEAD_TOP + _HEAD_BASE[1], _HEAD_FONT, "الضريبة",
                             align="left"))
        else:
            out.append(_line(left, right, _HEAD_TOP + _HEAD_BASE[0], _HEAD_FONT, title, align="center"))
    return "".join(out)


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row height in pt: a long name (or description) wraps and grows the row."""
    def grow(text: str, width: float) -> float:
        px = row_height(text, base=_p(_ROW), width_px=_p(width - 8), font_px=_p(_ROW_FONT),
                        line_height=1.107, chrome=_p(_ROW - _ROW_FONT * 1.107))
        return px / _SCALE
    h = grow(str(line.get("name") or ""), widths["name"])
    if "pdesc" in widths:
        h = max(h, grow(str(line.get("print_description") or ""), widths["pdesc"]))
    return max(h, grow(str(line.get("code") or ""), widths["code"]))


def _stamp_uri(data: dict[str, Any]) -> str:
    return company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""


def _band_html(data: dict[str, Any], lines: list[dict[str, Any]]) -> str:
    """Last page: totals (right) · QR (left) · words · seller-name strip · stamp."""
    seller = data.get("seller") or {}
    totals = data.get("totals") or {}
    out = [_rect(_L, _BAND_TOP, _R, _FRAME_BOT, 0.72), _rect(_L, _FOOT_TOP, _R, _FOOT_BOT, 0.96)]

    qr_uri = qr_vector_data_uri(data.get("qr_payload"))
    if qr_uri:
        out.append(f'<div style="position:absolute; left:{_x(_QR_L)}px; top:{_p(_QR_T)}px; width:{QR_PX}px; '
                   f'height:{QR_PX}px;"><img src="{qr_uri}" alt="QR" style="width:{QR_PX}px; '
                   f'height:{QR_PX}px; display:block; background:#ffffff;"></div>')

    discount = _dec(totals.get("discount"))
    subtotal = totals.get("subtotal", 0)
    rows = [f"الإجمالي غير شامل ضريبة القيمة المضافة :&nbsp; {_ltr(_num(subtotal))}"]
    if discount:
        rows.append(f"الخصم : {_ltr(_num(discount))}")
    rows += [f"إجمالي الضريبة : {_ltr(_num(totals.get('vat', 0)))}",
             f"المجموع شامل ضريبة القيمة المضافة : {_ltr(_num(totals.get('total', 0)))}"]
    rights = (568.42, 570.68, 568.66, 568.66) if not discount else (568.42, 570.68, 570.68, 568.66)
    for base, right, body in zip(_TOT_BASES, rights, rows):
        out.append(_line(160.0, right, base, _TOT_FONT, body))

    total = totals.get("total", 0)
    out.append(_line(_L + 4, _R - 4, _WORDS_BASE, 12.0,
                     f"الإجمالي : {_ltr(_num(total))} {_esc(_words(total))}", align="center",
                     extra=f"color:{_NAVY};"))
    out.append(_line(_L + 4, _R - 4, 705.84, 10.8, _esc(seller.get("name")), align="center"))

    stamp = _stamp_uri(data)
    if stamp:
        left, top, width, height = _STAMP
        out.append(f'<div data-company-stamp="1" style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; '
                   f'width:{_p(width)}px; height:{_p(height)}px;"><img src="{stamp}" alt="stamp" '
                   f'style="width:100%; height:100%; object-fit:contain; display:block; '
                   f'filter:{_STAMP_FILTER};"></div>')
    return "".join(out)


def build_invoice_html_v38(data: dict[str, Any]) -> str:
    """Build «تموينات» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    cols = _columns(data.get("show_unit", True) is not False, bool(data.get("show_description")))
    widths = {k: w for k, _t, _r, w in cols}
    header = _header_html(data) + _head_html(cols)
    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)
    numbers = {id(line): i for i, line in enumerate(lines, start=1)}

    def cells(values: dict[str, str], cls: str = "") -> str:
        return "".join(f'<td class="c-{k}{cls}">{values.get(k, "")}</td>' for k, *_r in cols)

    def row(line: dict[str, Any]) -> str:
        values = {
            "no": str(numbers[id(line)]),
            "code": _ltr(line.get("code")),
            "name": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "unit": _esc(line.get("unit")),
            "price": _num(line.get("price")),
            "qty": _num(line.get("qty")),
            "after": _num(_price_after_vat(line)),
            "vat": _num(line.get("vat_amount")),
            "before": _num(line.get("before")),
        }
        return f'<tr style="height:{_p(_row_h(line, widths))}px;">{cells(values)}</tr>'

    def filler(used: float, bottom: float) -> str:
        """Empty ruled rows from the last item down to ``bottom``, as the source."""
        room = bottom - _ROWS_TOP - used
        out = []
        while room > 0.5:
            h = _ROW if room >= _ROW + 0.5 else room
            out.append(f'<tr class="blank" style="height:{_p(h)}px;">{cells({})}</tr>')
            room -= h
        return "".join(out)

    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=_PAGE_BOT - _ROWS_TOP,
                     budget_last=_SUM_TOP - _ROWS_TOP)
    count = len(pages)
    sums = {
        "name": "المجموع",
        "price": "0",
        "qty": _num(sum((_dec(ln.get("qty")) for ln in lines), Decimal(0))),
        "vat": _num(sum((_dec(ln.get("vat_amount")) for ln in lines), Decimal(0))),
        "before": _num(sum((_dec(ln.get("before")) for ln in lines), Decimal(0))),
    }
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        used = sum(_row_h(ln, widths) for ln in page_lines)
        body = "".join(row(ln) for ln in page_lines) + filler(used, _SUM_TOP if last else _PAGE_BOT)
        if last:
            body += f'<tr class="sum" style="height:{_p(_ROW)}px;">{cells(sums, " s")}</tr>'
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
  <table class="items" style="left:{_x(_L)}px; top:{_p(_ROWS_TOP)}px;">
    <colgroup>{colgroup}</colgroup>
    <tbody>{body}</tbody>
  </table>
{_band_html(data, lines) if last else ""}
{page_foot(index, count, sheet_h=_SHEET_H, colour=_INK)}
</div>""")

    pads = "".join(
        f"  .items td.c-{k} {{ padding-right:{_p(pad)}px; }}\n" for k, pad in _PAD.items()
    )
    row_lh = _ROW_FONT * sum(_TIMES_M)
    sum_lh = _SUM_FONT * sum(_TIMES_M)
    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  {_font_face_css()}
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_TIMES}; font-weight:700; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  .sheet div {{ font-weight:700; }}
  bdi {{ unicode-bidi:isolate; }}
  .items {{ position:absolute; border-collapse:collapse; table-layout:fixed; direction:rtl;
            width:{_p(_R - _L)}px; }}
  .items td {{ box-sizing:border-box; vertical-align:top; border:{_p(_CELL_RULE)}px solid {_INK};
              padding:{_p(_ROW_BASE - _TIMES_M[0] * _ROW_FONT)}px {_p(_NUM_PAD)}px 0 2px;
              font-size:{_p(_ROW_FONT)}px; line-height:{_p(row_lh)}px; text-align:right;
              white-space:nowrap; overflow:hidden; }}
{pads}  .items td.c-name, .items td.c-pdesc {{ white-space:normal; overflow-wrap:anywhere; }}
  .items td.c-code {{ white-space:normal; overflow-wrap:anywhere; }}
  .items tr.sum td {{ font-size:{_p(_SUM_FONT)}px; line-height:{_p(sum_lh)}px; overflow:visible;
                     padding-top:{_p(_SUM_BASE - _TIMES_M[0] * _SUM_FONT)}px; padding-right:{_p(5.7)}px; }}
  .items tr.sum td.c-name {{ padding-right:{_p(5.2)}px; }}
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


__all__ = ["build_invoice_html_v38", "QR_PX"]
