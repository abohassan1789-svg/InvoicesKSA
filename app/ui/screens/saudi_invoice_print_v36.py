"""«جود اقمشة» — a replica of the tax invoice the user supplied on 2026-10-23
(``جود اقمشة.pdf``: مؤسسة جود محمد صالح للتجارة → مؤسسة خالد محمد عبدالرحمن
العبيدي للتجارة, invoice 845, one Letter page printed from a Microsoft Access
report).

A *layout* replica, like «ثمار اليرموك» (v31): the seller (name, English name,
address, VAT, logo), the buyer, the items, the totals, the QR and the stamp come
live from the shared ``data`` dict. The source's letterhead is a pasted raster;
it is rebuilt here as text in the same places, faces and sizes.

What the program has no data for, and how it prints:

* the activity lines «Selling fabrics and ready-made clothe» / «لبيع الأقمشة
  والملابس الجاهزة» are fixed text from the source (no field);
* «مؤسسة: » / «EST: » prefix the names unless they already start with them;
* «نوع البيع | Salles Type» prints «نقدا» for a cash invoice (the source's
  spelling), else the payment label as it is;
* the seller's CR is not printed (the source does not either).

Quirks copied on purpose: the source's spellings («Salles Type», «Adress:.»,
«Date:.», «الكميه», «الإجمالى», «الصافى»); item prices and amounts print as
Access's «General Number» (whole → «40», «6200»; fractional → its decimals),
the totals 2dp; «المبلغ الاجمالي» in the items is the line amount before VAT;
the VAT caption reads «ضريبة القيمة المضافة %15» (the % on the left).

Geometry is measured from the source with PyMuPDF. The source is US Letter, so
a source point is exactly 4/3 sheet px. The QR keeps the source's own size and
place (90.8pt at 77.1, 206.4 — user 2026-10-23 «100% identical»), not the shared
``QR_PRINT_PX``.

Fonts as the source: Calibri Bold for the report, Arial Bold for the letterhead
(both Windows system faces with Arabic, so nothing is bundled).
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import paginate, row_height, sheet_style, text_em
from app.ui.screens.saudi_invoice_print import (
    _STAMP_FILTER,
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
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 2)


_GOLD = "#ffd966"            # every cell border of the report
_INK = "#000000"
_HAIR = 1.0                  # border width, pt

CALIBRI = "'Calibri','Carlito',sans-serif"
ARIAL = "'Arial','Liberation Sans',sans-serif"
# Baseline offset of a line box ``line-height: 1`` (Chromium centres the font's
# ascent+descent in it): Calibri 0.952/0.269, Arial 0.905/0.212.
_BASE = {CALIBRI: 0.8415, ARIAL: 0.8465}

_ACTIVITY_EN = "Selling fabrics and ready-made clothe"
_ACTIVITY_AR = "لبيع الأقمشة والملابس الجاهزة"

# The frame under the letterhead and its boxes (left, top, right, bottom).
_FRAME = (62.3, 148.5, 589.5, 364.9)
_CVAT_BOX = (69.5, 155.7, 283.2, 199.7)
_TITLE_BOX = (285.8, 155.7, 394.8, 199.7)
_SVAT_BOX = (401.1, 155.7, 585.9, 199.7)
# The QR at the source's own size and place (user 2026-10-23: «100% identical»),
# not the shared QR_PRINT_PX.
_QR_LEFT, _QR_TOP, _QR_SIZE = 77.1, 206.4, 90.8
_INFO_LEFT = 184.8
_INV_BOX = (_INFO_LEFT, 204.7, 412.9, 235.7)
_DATE_BOX = (415.5, 204.7, 585.9, 235.7)
_NAME_BOX = (_INFO_LEFT, 240.6, 585.9, 271.6)
_ADDR_BOX = (_INFO_LEFT, 277.8, 585.9, 308.6)
_TYPE_BOX = (_INFO_LEFT, 313.6, 585.9, 344.6)
_LABEL_DX = 192.9 - 184.8    # «Inv :» etc. sit 8.1pt inside their box

# Items table.
_ITEMS_L, _ITEMS_R = 65.5, 589.9
_ITEMS_TOP = 371.0
_HEAD_H = 28.0              # head box 371–400; the first row's box starts at 399
_ROW = 25.8                  # row pitch; each row's box is 0.2pt taller (the source's overlap)
_BOX_OVER = 0.2
_COLS = (                    # key, Arabic, English, width (box left → next box left)
    ("code", "رقم الصنف", "Item No", 79.15),
    ("name", "البيان", "Description", 237.9),
    ("qty", "الكميه", "Quantity", 64.95),
    ("price", "السعر", "Price", 64.9),
    ("total", "المبلغ الاجمالي", "Total Amount", 77.5),
)
_CELL_OVER = 0.95            # each cell box runs this far over its right neighbour
_UNIT_W = 62.0               # «الوحدة / Unit», carved out of «البيان» when ticked
_PDESC_W = 90.0              # «وصف الصنف», carved out of «البيان» when ticked

# Totals band: four rows of (blank | caption | amount) boxes under the rows.
_BAND_GAP = 2.8            # last row box bottom → first totals box
_TOT_PITCH = 24.0
_TOT_H = 23.3
_WORDS_BOX = (65.4, 332.8)
_CAP_BOX = (335.9, 495.5)
_AMT_BOX = (494.7, 589.2)
_STAMP_W, _STAMP_H = 120.0, 80.0
_STAMP_GAP = 8.0
_PAGE_BOT = 770.0            # rows (and the band) never run past this


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _money(value: Any) -> str:
    return f"{_dec(value).quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"


def _general(value: Any) -> str:
    """Access's «General Number»: «40», «6200», «34.79» — no grouping."""
    d = _dec(value).quantize(Decimal("0.0001"), ROUND_HALF_UP).normalize()
    return f"{d:f}"


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _date(value: Any) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%d-%m-%Y")
    return str(value or "")[:10]


def _is_cash(data: dict[str, Any]) -> bool:
    label = str(data.get("payment_label") or data.get("payment_type") or "").lower()
    return "نقد" in label or "cash" in label


def _sale_type(data: dict[str, Any]) -> str:
    if _is_cash(data):
        return "نقدا"
    return str(data.get("payment_label") or data.get("payment_type") or "")


def _vat_rate(data: dict[str, Any]) -> str:
    for line in data.get("lines") or []:
        if line.get("vat_rate") not in (None, ""):
            return f"{_dec(line.get('vat_rate')).normalize():f}"
    return "15"


def amount_in_words_jood(total: Any) -> str:
    """The source's wording: «فقط خمسة عشر ألف ومائة وأربعة وثلاثون ريال»."""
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


def _prefixed(prefix: str, name: Any) -> str:
    name = str(name or "").strip()
    if not name:
        return ""
    bare = prefix.rstrip(": ").strip()
    if not name.lower().startswith(bare.lower()) or name[len(bare):len(bare) + 1] not in ("", " ", ":"):
        return f"{prefix}{name}"
    # A stored «مؤسسة name» prints «مؤسسة: name», like the source.
    rest = name[len(bare):].lstrip(" :")
    return f"{prefix}{rest}" if rest else name


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _text(left: float, right: float, baseline: float, size: float, body: str, *, align: str = "center",
          font: str = CALIBRI, rtl: bool = False, fit: str | None = None) -> str:
    """One line between ``left`` and ``right`` with its baseline where the source's is.
    ``fit`` (the plain text) shrinks the size so a long live value stays on its line."""
    width = right - left
    if fit:
        need = text_em(fit) * size * 0.88   # text_em rounds every glyph up
        if need > width:
            size = max(size * width / need, size * 0.6)
    top = baseline - _BASE[font] * size
    direction = "rtl" if rtl else "ltr"
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'font-family:{font}; font-size:{_p(size)}px; line-height:{_p(size)}px; direction:{direction}; '
            f'text-align:{align}; white-space:nowrap; overflow:hidden;">{body}</div>')


def _cell(left: float, top: float, right: float, bottom: float, size: float, body: str, *,
          rtl: bool = True) -> str:
    """A value centred in a box; a long one wraps to a second line."""
    direction = "rtl" if rtl else "ltr"
    return (f'<div class="cell" style="left:{_p(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'height:{_p(bottom - top)}px; font-size:{_p(size)}px; direction:{direction};">'
            f'<div>{body}</div></div>')


def _fill(left: float, top: float, right: float, bottom: float, color: str) -> str:
    return (f'<rect x="{left:.2f}" y="{top:.2f}" width="{right - left:.2f}" height="{bottom - top:.2f}" '
            f'fill="{color}"/>')


def _rect(box: tuple[float, float, float, float], color: str) -> str:
    """A box drawn as the source draws it: four 1pt filled strips inside its outer
    edges. They go into the sheet's one point-unit ``<svg>`` (:func:`_rules_svg`),
    because CSS borders and fills are snapped to whole device pixels (0.75pt)."""
    left, top, right, bottom = box
    h = _HAIR
    return (_fill(left, top, right, top + h, color) + _fill(left, bottom - h, right, bottom, color)
            + _fill(left, top, left + h, bottom, color) + _fill(right - h, top, right, bottom, color))


def _rules_svg(rules: str) -> str:
    return (f'<svg class="rules" viewBox="0 0 612 792" width="{_SHEET_W}" height="{_SHEET_H}" '
            f'xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">{rules}</svg>')


def _letterhead(seller: dict[str, Any]) -> str:
    out = []
    en = [
        (_prefixed("EST: ", seller.get("name_en")), 53.8),
        (_ACTIVITY_EN, 79.4),
        (str(seller.get("address_en") or "").replace("\n", " "), 100.3),
        (f"Vat No.: {seller.get('vat') or ''}", 125.0),
    ]
    for line, base in en:
        out.append(_text(73.2, 307.0, base, 11.65, _esc(line), align="left", font=ARIAL, fit=line))
    ar = [
        (_prefixed("مؤسسة: ", seller.get("name")), 53.6),
        (_ACTIVITY_AR, 78.6),
        (str(seller.get("address") or "").replace("\n", " "), 99.6),
        (f"الرقم الضريبي:  {seller.get('vat') or ''}", 125.0),
    ]
    for line, base in ar:
        body = _esc(line)
        if line.startswith("الرقم الضريبي:"):
            body = f'الرقم الضريبي:&nbsp; <bdi dir="ltr">{_esc(seller.get("vat"))}</bdi>'
        out.append(_text(396.0, 580.6, base, 11.6, body, align="right", font=ARIAL, rtl=True, fit=line))
    logo = company_logo_data_uri(seller)
    if logo:
        out.append(f'<img src="{logo}" alt="logo" style="position:absolute; left:{_p(309.5)}px; '
                   f'top:{_p(51.5)}px; width:{_p(82.0)}px; height:{_p(76.0)}px; object-fit:contain; '
                   'display:block;">')
    return "".join(out)


def _info_html(data: dict[str, Any]) -> tuple[str, str]:
    """(text html, rules svg) of the frame under the letterhead."""
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    rules = _rect(_FRAME, _INK) + _rect(_TITLE_BOX, _INK) + "".join(
        _rect(box, _GOLD) for box in (_CVAT_BOX, _SVAT_BOX, _INV_BOX, _DATE_BOX, _NAME_BOX, _ADDR_BOX, _TYPE_BOX))
    out = []
    out.append(_text(_TITLE_BOX[0], _TITLE_BOX[2], 180.7, 13.97, "فاتورة ضريبية", rtl=True))

    # Two-line captions: «Customer / Vat No:» · «الرقم / الضريبي للعميل» and the seller's.
    for left, right, l1, l2, rtl in (
        (72.0, 133.0, "Customer", "Vat No:", False),
        (216.0, 282.0, "الرقم", "الضريبي للعميل", True),
        (404.0, 464.0, "VAT Reg", "Cert.:", False),
        (548.0, 585.0, "الرقم", "الضريبي", True),
    ):
        out.append(_text(left, right, 173.7, 9.99, l1, rtl=rtl))
        out.append(_text(left, right, 185.8, 9.99, l2, rtl=rtl))
    out.append(_text(134.0, 216.4, 179.5, 9.99, f'<bdi dir="ltr">{_esc(customer.get("vat"))}</bdi>',
                     fit=str(customer.get("vat") or "")))
    out.append(_text(462.0, 543.2, 179.5, 9.99, f'<bdi dir="ltr">{_esc(seller.get("vat"))}</bdi>',
                     fit=str(seller.get("vat") or "")))

    def label(box: tuple[float, float, float, float], baseline: float, en: str, ar: str, en_dx: float,
              ar_right: float) -> None:
        out.append(_text(box[0] + en_dx, box[0] + en_dx + 120, baseline, 9.99, en, align="left"))
        out.append(_text(ar_right - 110, ar_right, baseline, 9.99, ar, align="right", rtl=True))

    label(_INV_BOX, 222.8, "Inv :", "رقم الفاتورة", _LABEL_DX, 402.2)
    out.append(_text(250.0, 358.6, 222.8, 9.99, f'<bdi dir="ltr">{_esc(data.get("invoice_number"))}</bdi>'))
    label(_DATE_BOX, 222.9, "Date:.", "التاريخ", 432.2 - 415.5, 578.1)
    out.append(_text(462.0, 550.2, 222.9, 9.99, _esc(_date(data.get("issue_datetime")))))
    label(_NAME_BOX, 258.7, "Customer Name:.", "اسم العميل", _LABEL_DX, 582.2)
    out.append(_cell(308.0, _NAME_BOX[1] + 1, 540.0, _NAME_BOX[3] - 1, 9.99, f"<bdi>{_esc(customer.get('name'))}</bdi>"))
    label(_ADDR_BOX, 295.8, "Adress:.", "العنوان", 204.7 - 184.8, 578.2)
    addr = str(customer.get("address") or "").replace("\n", " ")
    out.append(_cell(272.0, _ADDR_BOX[1] + 1, 533.0, _ADDR_BOX[3] - 1, 9.99, f"<bdi>{_esc(addr)}</bdi>"))
    label(_TYPE_BOX, 331.7, "Salles Type", "نوع البيع", _LABEL_DX, 567.8)
    out.append(_text(290.0, 513.2, 331.8, 9.99, _esc(_sale_type(data)), rtl=True))

    qr = qr_vector_data_uri(data.get("qr_payload"))
    if qr:
        out.append(f'<img src="{qr}" alt="QR" style="position:absolute; left:{_p(_QR_LEFT)}px; '
                   f'top:{_p(_QR_TOP)}px; width:{_p(_QR_SIZE)}px; height:{_p(_QR_SIZE)}px; display:block; '
                   'background:#ffffff;">')
    return "".join(out), rules


def _columns(show_unit: bool, show_desc: bool) -> list[tuple[str, str, str, float]]:
    out: list[tuple[str, str, str, float]] = []
    for key, ar, en, width in _COLS:
        if key == "name":
            width -= (_UNIT_W if show_unit else 0) + (_PDESC_W if show_desc else 0)
            out.append((key, ar, en, width))
            if show_desc:
                out.append(("pdesc", "وصف الصنف", "Item Note", _PDESC_W))
        elif key == "price" and show_unit:
            out.append(("unit", "الوحدة", "Unit", _UNIT_W))
            out.append((key, ar, en, width))
        else:
            out.append((key, ar, en, width))
    return out


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row height in pt: a long name wraps and grows the row (house rule)."""
    pt = row_height(str(line.get("name") or ""), base=_p(_ROW), width_px=_p(widths["name"] - 6),
                    font_px=_p(10.0), line_height=1.22, chrome=_p(6.0)) / _SCALE
    if "pdesc" in widths:
        pt = max(pt, row_height(str(line.get("print_description") or ""), base=_p(_ROW),
                                width_px=_p(widths["pdesc"] - 6), font_px=_p(9.0), line_height=1.22,
                                chrome=_p(6.0)) / _SCALE)
    return pt


def _band_height(data: dict[str, Any]) -> float:
    band = _BOX_OVER + _BAND_GAP + 3 * _TOT_PITCH + _TOT_H
    if data.get("show_stamp") and company_stamp_data_uri(data.get("seller") or {}):
        band += _STAMP_GAP + _STAMP_H
    return band


def _band_html(data: dict[str, Any], top: float) -> tuple[str, str]:
    """The four totals rows (blank | caption | amount), the words in the last blank box."""
    totals = data.get("totals") or {}
    rows = (                 # English caption x, Arabic caption right edge: the source's, row by row
        ("Total", 351.0, "الإجمالى", 481.0, _money(totals.get("subtotal", totals.get("taxable", 0)))),
        ("Discount", 350.4, "الخصم", 481.6, _money(totals.get("discount", 0))),
        ("Vat", 348.2, f'ضريبة القيمة المضافة <bdi dir="ltr">%{_vat_rate(data)}</bdi>', 483.6,
         _money(totals.get("vat", 0))),
        ("Net Total", 353.2, "الصافى", 479.2, _money(totals.get("total", 0))),
    )
    out = []
    rules = ""
    y = top + _BOX_OVER + _BAND_GAP
    for i, (en, en_x, ar, ar_right, amount) in enumerate(rows):
        bottom = y + _TOT_H
        base = y + 12.3
        rules += (_rect((_WORDS_BOX[0], y, _WORDS_BOX[1], bottom), _GOLD)
                  + _rect((_CAP_BOX[0], y, _CAP_BOX[1], bottom), _GOLD)
                  + _rect((_AMT_BOX[0], y, _AMT_BOX[1], bottom), _GOLD))
        out.append(_text(en_x, en_x + 80, base, 9.0, en, align="left"))
        out.append(_text(_CAP_BOX[0] + 30, ar_right, base, 9.0, ar, align="right", rtl=True))
        out.append(_text(_AMT_BOX[0], _AMT_BOX[1], base, 9.0, amount))
        if i == 3:
            out.append(_cell(_WORDS_BOX[0] + 3, y, _WORDS_BOX[1] - 3, bottom - 1.6, 9.0,
                             _esc(amount_in_words_jood(totals.get("total", 0)))))
        y += _TOT_PITCH
    stamp = company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""
    if stamp:
        centre = (_WORDS_BOX[0] + _WORDS_BOX[1]) / 2
        out.append(f'<div data-company-stamp="1" style="position:absolute; left:{_p(centre - _STAMP_W / 2)}px; '
                   f'top:{_p(y - _TOT_PITCH + _TOT_H + _STAMP_GAP)}px; width:{_p(_STAMP_W)}px; height:{_p(_STAMP_H)}px;">'
                   f'<img src="{stamp}" alt="stamp" style="width:100%; height:100%; object-fit:contain; '
                   f'display:block; filter:{_STAMP_FILTER};"></div>')
    return "".join(out), rules


def build_invoice_html_v36(data: dict[str, Any]) -> str:
    """Build «جود اقمشة» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    cols = _columns(bool(data.get("show_unit")), bool(data.get("show_description")))
    widths = {k: w for k, _a, _e, w in cols}
    info, info_rules = _info_html(data)
    header = _letterhead(data.get("seller") or {}) + info

    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)

    def th(key: str, ar: str, en: str, width: float) -> str:
        if key == "name" and width >= 170:   # the source's one line; stacked once the column narrows
            pad = _p(45.0 * width / 237.8)
            return (f'<th class="h-name"><div style="display:flex; justify-content:space-between; '
                    f'padding:0 {pad}px;"><span>{en}</span><span dir="rtl">{ar}</span></div></th>')
        return f'<th><div class="ar">{ar}</div><div>{en}</div></th>'

    head = "<tr>" + "".join(th(*c) for c in cols) + "</tr>"

    def row(line: dict[str, Any]) -> str:
        cells = {
            "code": f'<bdi dir="ltr">{_esc(line.get("code"))}</bdi>',
            "name": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "qty": _general(line.get("qty")),
            "unit": _esc(line.get("unit")),
            "price": _general(line.get("price")),
            "total": _general(line.get("before")),
        }
        return f'<tr style="height:{_p(_row_h(line, widths))}px;">' + "".join(
            f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in cols) + "</tr>"

    def grid(heights: list[float]) -> str:
        """Every head and row cell as its own 1pt gold box, as the source draws them."""
        edges = [_ITEMS_L]
        for *_r, w in cols:
            edges.append(edges[-1] + w)
        bands = [(_ITEMS_TOP, _ITEMS_TOP + _HEAD_H + 1.0)]
        y = _ITEMS_TOP + _HEAD_H
        for h in heights:
            bands.append((y, y + h + _BOX_OVER))
            y += h
        out = []
        for top, bottom in bands:
            for i in range(len(cols)):
                right = edges[i + 1] + (_CELL_OVER if i < len(cols) - 1 else 0.0)
                out.append(_rect((edges[i], top, right, bottom), _GOLD))
        return "".join(out)

    rows_top = _ITEMS_TOP + _HEAD_H
    band = _band_height(data)
    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=_PAGE_BOT - rows_top,
                     budget_last=_PAGE_BOT - rows_top - band)
    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        body = "".join(row(ln) for ln in page_lines)
        heights = [_row_h(ln, widths) for ln in page_lines]
        table_end = rows_top + sum(heights)
        band, band_rules = _band_html(data, table_end) if last else ("", "")
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
  <table class="items" style="left:{_p(_ITEMS_L)}px; top:{_p(_ITEMS_TOP)}px;">
    <colgroup>{colgroup}</colgroup>
    <thead>{head}</thead>
    <tbody>{body}</tbody>
  </table>
{band}
{_rules_svg(info_rules + grid(heights) + band_rules)}
</div>""")

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{CALIBRI}; font-weight:700; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
  .cell {{ position:absolute; display:flex; align-items:center; justify-content:center; text-align:center;
           line-height:1.15; overflow:hidden; }}
  .cell > div {{ max-width:100%; overflow-wrap:anywhere; }}
  svg.rules {{ position:absolute; left:0; top:0; pointer-events:none; }}
  .items {{ position:absolute; border-collapse:collapse; table-layout:fixed; direction:ltr;
            width:{_p(_ITEMS_R - _ITEMS_L)}px; }}
  .items th, .items td {{ box-sizing:border-box; border:0; text-align:center; vertical-align:middle;
                         padding:0 {_p(2.0)}px; overflow:hidden; }}
  .items th {{ height:{_p(_HEAD_H)}px; padding-top:{_p(1.4)}px; font-size:{_p(11.0)}px; line-height:{_p(13.4)}px; font-weight:700;
              white-space:nowrap; }}
  .items th .ar {{ direction:rtl; }}
  .items td {{ font-size:{_p(11.0)}px; line-height:1.22; white-space:nowrap; }}
  .items td.c-name, .items td.c-pdesc {{ direction:rtl; white-space:normal; overflow-wrap:anywhere;
                                        font-size:{_p(10.0)}px; padding-bottom:{_p(5.5)}px; }}
  .items td.c-pdesc {{ font-size:{_p(9.0)}px; }}
  .items td.c-unit {{ direction:rtl; font-size:{_p(10.0)}px; }}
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


__all__ = ["build_invoice_html_v36", "amount_in_words_jood"]
