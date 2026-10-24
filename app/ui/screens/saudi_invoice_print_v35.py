"""«جود اكسسوار» — a replica of the tax invoice the user supplied on 2026-10-23
(``جود اكسسوار.pdf``: مؤسسة جود محمد صالح للتجارة → شركة قمة حركات التجارية,
invoice 740, one Letter page printed from a Microsoft Access report).

A *layout* replica, like «ثمار اليرموك» (v31): the seller (name, English name,
address, VAT, logo), the buyer, the items, the totals, the QR and the stamp come
live from the shared ``data`` dict.

What the program has no data for, and how it prints:

* the header's activity lines «لبيع الاكسسوارات والحقائب بالجملة» / «Selling
  Wholesale accessories and handbags» are fixed text from the source;
* «مؤسسة: » / «EST: » prefix the seller's names unless the name already starts
  with them;
* «نوع البيع» prints «نقدا» for a cash invoice (the source's word), else the
  invoice's payment label;
* the stamp («إظهار الختم»), which the source has none of, sits under the
  words box, left of the totals.

Copied on purpose: the source's spellings («Salles Type», «Adress:.», «Date:.»,
«الكميه», «الإجمالى», «الصافى», «%15»); the items' «السعر» and «المبلغ الاجمالي»
(= the line's amount before VAT) print as plain numbers with no thousands
separator and no trailing zeros («14», «2590», «12.5»); the totals 2dp.

Geometry, measured from the source with PyMuPDF, is kept in source points: the
source is US Letter like our sheet, so px = pt × 4/3 with no offset. Every frame
and box is the source's own size and place — the QR too: it prints at the
source's 90.8pt (``_QR_SIZE_PT``), not the shared ``QR_PRINT_PX``, because the
user asked for this layout to be identical to the PDF (2026-10-23). The header (seller block, frame) repeats on every page; the
totals follow the last row and move to a page of their own when the rows leave
no room (:mod:`invoice_pagination`).

Fonts as the source: Arial Bold everywhere; the seller header (a raster in the
source) is Calibri Bold. Both are Windows system fonts with Arabic glyphs.
"""

from __future__ import annotations

import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import paginate, row_height, sheet_style, text_em, wrapped_lines
from app.ui.screens.saudi_invoice_print import (
    _STAMP_FILTER,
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


_GOLD = "#ffd966"            # every cell border
_INK = "#000000"
_LINE = 1.0                  # border width, pt

_ARIAL = "'Arial','Arimo','Liberation Sans',sans-serif"
_CALIBRI = "'Calibri','Carlito','Arial',sans-serif"

# Seller header (rebuilt from the source's raster).
_HEAD_EN_L = 77.0
_HEAD_AR_R = 583.2
# The source's header is a raster pasted 8% wider than it is tall, so its type
# is drawn at the glyph height it shows and stretched sideways by the same factor.
_HEAD_EN_SIZE, _HEAD_EN_SX = 10.8, 1.085
_HEAD_AR_SIZE, _HEAD_AR_SX = 10.5, 1.108
_HEAD_EN_BASE = (46.45, 69.8, 89.1, 112.3)       # baselines of the four lines
_HEAD_AR_BASE = (46.7, 69.3, 89.0, 112.1)
_HEAD_VAT_GAP = 8.0                               # «الرقم الضريبي:» → number, before the stretch
_HEAD_EN_W = 232.0                               # up to the logo
_HEAD_AR_W = 175.0
_LOGO = (311.8, 44.1, 83.7, 69.8)                # left, top, width, height
_ACTIVITY_EN = "Selling Wholesale accessories and handbags"
_ACTIVITY_AR = "لبيع الاكسسوارات والحقائب بالجملة"

# Info frame.
_QR_SIZE_PT = 90.8            # the source's own QR (xref 14), not QR_PRINT_PX
_QR_L, _QR_T = 73.5, 199.2
_FRAME_L, _FRAME_R, _FRAME_T, _FRAME_B = 61.9, 589.1, 134.1, 300.2
_TOP_ROW = (141.3, 185.4)
_ROW_L = 177.1
_ROW_TOPS = (190.3, 226.3, 263.4)
_ROW_HS = (31.0, 30.9, 30.8)

# Items table: column edges, physical left → right.
_COLS = (
    ("code", "رقم الصنف", "Item No", 64.9),
    ("name", "البيان", "Description", 144.5),
    ("qty", "الكميه", "Quantity", 324.7),
    ("unit", "الوحدة", "Unit", 389.6),
    ("price", "السعر", "Price", 447.4),
    ("total", "المبلغ الاجمالي", "Total Amount", 512.3),
)
_TABLE_R = 588.8
_ITEMS_TOP = 306.4
_HEAD_H = 28.6
_ROW = 18.0
_CELL = 11.0                 # row text size, pt
_CELL_LH = 12.3              # its line box (Arial's 1.117 em)
_PRINT_DESC_W = 70.0         # «وصف الصنف», carved out of «البيان» when ticked
_DESC_TITLE = "وصف الصنف"

# Totals band under the rows.
_BAND_GAP = 2.0
_TOT_PITCH = 24.07
_TOT_H = 23.3
_TOT_WORDS = (64.9, 332.4)
_TOT_LABEL = (335.4, 495.1)
_TOT_VALUE = (494.3, 588.7)
_STAMP_H = 80.0
_PAGE_BOT = 760.0            # rows and band never run past this


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _money(value: Any) -> str:
    """Totals: «8,400.00»."""
    return f"{_dec(value).quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"


def _plain(value: Any) -> str:
    """The items' figures as the source prints them: «14», «2590», «12.5»."""
    num = _dec(value).quantize(Decimal("0.01"), ROUND_HALF_UP).normalize()
    text = f"{num:f}"
    return "0" if text in ("-0", "") else text


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _date(value: Any) -> str:
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.strftime("%d-%m-%Y")
    text = str(value or "")[:10]
    parts = text.split("-")
    if len(parts) == 3 and len(parts[0]) == 4:
        return f"{parts[2]}-{parts[1]}-{parts[0]}"
    return text


def _one_line(value: Any) -> str:
    """A free-text field folded onto one line (the source's address is one line)."""
    return " ".join(str(value or "").replace("\r", "\n").replace("\n", " ").split())


def _is_cash(data: dict[str, Any]) -> bool:
    label = str(data.get("payment_label") or data.get("payment_type") or "").lower()
    return "نقد" in label or "cash" in label


def _rate(data: dict[str, Any]) -> str:
    for line in data.get("lines") or []:
        if line.get("vat_rate") not in (None, ""):
            return f"{_dec(line.get('vat_rate')).normalize():f}"
    return "15"


def amount_in_words_jood(total: Any) -> str:
    """The source's wording: «فقط تسعة الاف وستمائة وستون ريال»."""
    amount = _dec(total).quantize(Decimal("0.01"), ROUND_HALF_UP)
    riyals = int(amount)
    halalas = int((amount - riyals) * 100)

    def words(n: int) -> str:
        try:
            from num2words import num2words

            text = " ".join(num2words(n, lang="ar").split()).replace(" و ", " و")
        except Exception:  # noqa: BLE001 - fall back to digits if the lib misbehaves
            return str(n)
        for src, dst in (("ألفاً", "ألف"), ("ألفا", "ألف"), ("آلاف", "الاف"), ("مليوناً", "مليون"),
                         ("ملياراً", "مليار")):
            text = text.replace(src, dst)
        return text

    text = f"فقط {words(riyals)} ريال"
    if halalas:
        text += f" و{words(halalas)} هللة"
    return text


def _fit(text: str, width_pt: float, size: float, floor: float = 7.0) -> float:
    """The largest size ≤ ``size`` at which ``text`` stays on one line."""
    em = text_em(text) or 1.0
    return round(max(floor, min(size, width_pt / em)), 2)


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _box(left: float, top: float, width: float, height: float, color: str = _GOLD, body: str = "",
         style: str = "") -> str:
    return (f'<div class="box" style="left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'height:{_p(height)}px; border-color:{color}; {style}">{body}</div>')


def _text(left: float, top: float, width: float, size: float, body: str, *, align: str = "left",
          rtl: bool = False, extra: str = "") -> str:
    """One absolutely placed Arial line whose box top is the source's span top
    (a line box of Arial's own 1.117 em, so the baseline lands where it did)."""
    direction = "rtl" if rtl else "ltr"
    return (f'<div class="t" style="left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'font-size:{_p(size)}px; line-height:{_p(size * 1.117)}px; direction:{direction}; '
            f'text-align:{align}; {extra}">{body}</div>')


def _mid(left: float, top: float, width: float, height: float, body: str, *, size: float = 10.0,
         align: str = "center", rtl: bool = False, lines: int = 1) -> str:
    """Text vertically centred in a box (a long name or address wraps to two lines in place)."""
    direction = "rtl" if rtl else "ltr"
    clamp = "white-space:nowrap;" if lines == 1 else "white-space:normal; overflow-wrap:anywhere;"
    return (f'<div class="m" style="left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'height:{_p(height)}px; font-size:{_p(size)}px; line-height:{_p(size * 1.117)}px; '
            f'direction:{direction}; text-align:{align};"><div style="width:100%; {clamp}">{body}</div></div>')


def _head_line(base: float, body: str, size: float, *, rtl: bool) -> str:
    """One Calibri line of the seller header, placed by its baseline and
    stretched sideways from its anchored edge like the source's raster."""
    lh = size * 1.22
    top = base - size * 0.952 - (lh - size * 1.221) / 2
    if rtl:
        sx, width = _HEAD_AR_SX, _HEAD_AR_W / _HEAD_AR_SX
        left, align, direction, origin = _HEAD_AR_R - width, "right", "rtl", "right"
    else:
        sx, width = _HEAD_EN_SX, _HEAD_EN_W / _HEAD_EN_SX
        left, align, direction, origin = _HEAD_EN_L, "left", "ltr", "left"
    return (f'<div class="h" style="left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'font-size:{_p(size)}px; line-height:{_p(lh)}px; direction:{direction}; text-align:{align}; '
            f'transform:scaleX({sx}); transform-origin:{origin} top;">{body}</div>')


def _head_size(text: str, width_pt: float, size: float, sx: float) -> float:
    """Shrink a long name to keep one line (Calibri Bold runs ~10-25% narrower
    than the Arial ems :func:`text_em` counts; 0.9 keeps the guess on the safe side)."""
    return round(min(size, width_pt / sx / max(text_em(text) * 0.9, 0.01)), 2)


def _prefixed(name: str, prefix: str) -> str:
    """«مؤسسة: name» like the source; a stored «مؤسسة name» gets the colon."""
    bare = prefix.rstrip(": ").strip()
    if not name:
        return name
    if not name.upper().startswith(bare.upper()) or name[len(bare):len(bare) + 1] not in ("", " ", ":"):
        return f"{prefix}{name}"
    rest = name[len(bare):].lstrip(" :")
    return f"{prefix}{rest}" if rest else name


def _seller_html(seller: dict[str, Any]) -> str:
    name = _one_line(seller.get("name"))
    name_en = _one_line(seller.get("name_en")) or name
    address = _one_line(seller.get("address"))
    address_en = _one_line(seller.get("address_en")) or address
    vat = _one_line(seller.get("vat"))
    en = (_prefixed(name_en, "EST: "), _ACTIVITY_EN, address_en, f"Vat No.: {vat}" if vat else "")
    ar = (_prefixed(name, "مؤسسة: "), _ACTIVITY_AR, address, "")
    out = []
    for base, text in zip(_HEAD_EN_BASE, en):
        if text:
            size = _HEAD_EN_SIZE if text == _ACTIVITY_EN else _head_size(text, _HEAD_EN_W, _HEAD_EN_SIZE, _HEAD_EN_SX)
            out.append(_head_line(base, f"<bdi>{_esc(text)}</bdi>", size, rtl=False))
    for base, text in zip(_HEAD_AR_BASE, ar):
        if text:
            size = _HEAD_AR_SIZE if text == _ACTIVITY_AR else _head_size(text, _HEAD_AR_W, _HEAD_AR_SIZE, _HEAD_AR_SX)
            out.append(_head_line(base, f"<bdi>{_esc(text)}</bdi>", size, rtl=True))
    if vat:
        out.append(_head_line(_HEAD_AR_BASE[3],
                              f'الرقم الضريبي:<span style="display:inline-block; width:{_p(_HEAD_VAT_GAP)}px;"></span>'
                              f'<bdi dir="ltr">{_esc(vat)}</bdi>',
                              _HEAD_AR_SIZE, rtl=True))
    logo = company_logo_data_uri(seller)
    if logo:
        left, top, width, height = _LOGO
        out.append(f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
                   f'height:{_p(height)}px;"><img src="{logo}" alt="logo" style="width:100%; height:100%; '
                   'object-fit:contain; display:block;"></div>')
    return "".join(out)


def _two(top_line: str, bottom_line: str) -> str:
    return f"{top_line}<br>{bottom_line}"


def _frame_html(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    out = [_box(_FRAME_L, _FRAME_T, _FRAME_R - _FRAME_L, _FRAME_B - _FRAME_T, _INK)]
    t0, t1 = _TOP_ROW
    h = t1 - t0
    # Top row: customer VAT · title · seller VAT.
    out.append(_box(66.0, t0, 279.6 - 66.0, h))
    out.append(_text(66.0, 150.4, 63.8, 10.0, _two("Customer", "Vat No:"), align="center",
                     extra=f"line-height:{_p(11.8)}px;"))
    out.append(_mid(124.0, t0, 95.2, h, f"<bdi>{_esc(customer.get('vat'))}</bdi>"))
    out.append(_text(214.0, 150.4, 63.0, 10.0, _two("الرقم", "الضريبي للعميل"), align="center", rtl=True,
                     extra=f"line-height:{_p(11.8)}px;"))
    out.append(_box(282.2, t0, 391.3 - 282.2, h, _INK))
    out.append(_text(282.2, 153.5, 109.1, 14.0, "فاتورة ضريبية", align="center", rtl=True))
    out.append(_box(397.5, t0, 582.4 - 397.5, h))
    out.append(_text(398.5, 150.4, 63.6, 10.0, _two("VAT Reg", "Cert.:"), align="center",
                     extra=f"line-height:{_p(11.8)}px;"))
    out.append(_mid(452.0, t0, 94.0, h, f"<bdi>{_esc(seller.get('vat'))}</bdi>"))
    out.append(_text(545.0, 150.4, 35.2, 10.0, _two("الرقم", "الضريبي"), align="center", rtl=True,
                     extra=f"line-height:{_p(11.8)}px;"))

    r1, r2, r3 = _ROW_TOPS
    # Invoice number · date.
    rh = _ROW_HS[0]
    out.append(_box(_ROW_L, r1, 409.3 - _ROW_L, rh))
    out.append(_mid(_ROW_L + 8.9, r1, 60.0, rh, "Inv :", align="left"))
    out.append(_mid(250.0, r1, 76.0, rh, f"<bdi>{_esc(data.get('invoice_number'))}</bdi>"))
    out.append(_mid(330.0, r1, 68.0, rh, "رقم الفاتورة", align="right", rtl=True))
    out.append(_box(412.0, r1, 582.4 - 412.0, rh))
    out.append(_mid(428.0, r1, 40.0, rh, "Date:.", align="left"))
    out.append(_mid(462.0, r1, 81.0, rh, _esc(_date(data.get("issue_datetime")))))
    out.append(_mid(530.0, r1, 43.5, rh, "التاريخ", align="right", rtl=True))
    # Customer name.
    name = _one_line(customer.get("name"))
    rh = _ROW_HS[1]
    label_end = _ROW_L + 8.7 + 82.0
    name_w = 446.5 - label_end - 6.0
    out.append(_box(_ROW_L, r2, 582.4 - _ROW_L, rh))
    out.append(_mid(_ROW_L + 8.7, r2, 90.0, rh, "Customer Name:.", align="left"))
    name_size = 10.0
    while name_size > 7.0 and wrapped_lines(name, _p(name_w), _p(name_size)) > 2:
        name_size -= 0.5
    out.append(_mid(label_end + 6.0, r2, name_w, rh, f"<bdi>{_esc(name)}</bdi>", size=name_size, align="right",
                    rtl=True, lines=2))
    out.append(_mid(500.0, r2, 76.0, rh, "اسم العميل", align="right", rtl=True))
    # Sale type · address.
    sale = "نقدا" if _is_cash(data) else _one_line(data.get("payment_label"))
    rh = _ROW_HS[2]
    out.append(_box(_ROW_L, r3, 358.3 - _ROW_L, rh))
    out.append(_mid(_ROW_L + 8.7, r3, 60.0, rh, "Salles Type", align="left"))
    out.append(_mid(244.0, r3, 284.8 - 244.0, rh, f"<bdi>{_esc(sale)}</bdi>", size=_fit(sale, 284.8 - 244.0, 10.0),
                    align="right", rtl=True))
    out.append(_mid(300.0, r3, 44.2, rh, "نوع البيع", align="right", rtl=True))
    address = _one_line(customer.get("address"))
    addr_l, addr_r = 418.0, 516.2
    addr_size = 10.0
    while addr_size > 7.0 and wrapped_lines(address, _p(addr_r - addr_l), _p(addr_size)) > 2:
        addr_size -= 0.5
    out.append(_box(364.5, r3, 582.4 - 364.5, rh))
    out.append(_mid(374.2, r3, 44.0, rh, "Adress:.", align="left"))
    out.append(_mid(addr_l, r3, addr_r - addr_l, rh, f"<bdi>{_esc(address)}</bdi>", size=addr_size, align="right",
                    rtl=True, lines=2))
    out.append(_mid(540.0, r3, 33.8, rh, "العنوان", align="right", rtl=True))

    qr_uri = qr_vector_data_uri(data.get("qr_payload"))
    if qr_uri:
        out.append(f'<img src="{qr_uri}" alt="QR" style="position:absolute; left:{_p(_QR_L)}px; '
                   f'top:{_p(_QR_T)}px; width:{_p(_QR_SIZE_PT)}px; height:{_p(_QR_SIZE_PT)}px; display:block; '
                   'background:#ffffff;">')
    return "".join(out)


def _columns(show_unit: bool, show_desc: bool) -> list[tuple[str, str, str, float]]:
    edges = [c[3] for c in _COLS] + [_TABLE_R]
    cols = [(k, ar, en, edges[i + 1] - edges[i]) for i, (k, ar, en, _l) in enumerate(_COLS)]
    if not show_unit:
        unit_w = next(w for k, _a, _e, w in cols if k == "unit")
        cols = [(k, a, e, w + unit_w if k == "name" else w) for k, a, e, w in cols if k != "unit"]
    if show_desc:
        out = []
        for k, a, e, w in cols:
            if k == "name":
                out += [(k, a, e, w - _PRINT_DESC_W), ("pdesc", _DESC_TITLE, "", _PRINT_DESC_W)]
            else:
                out.append((k, a, e, w))
        cols = out
    return cols


def _row_h(line: dict[str, Any], widths: dict[str, float]) -> float:
    """Row height in pt: a long name wraps and grows the row (house rule)."""
    chrome = _p(_ROW - _CELL_LH)
    px = row_height(str(line.get("name") or ""), base=_p(_ROW), width_px=_p(widths["name"] - 6),
                    font_px=_p(_CELL), line_height=_CELL_LH / _CELL, chrome=chrome)
    px = max(px, row_height(str(line.get("code") or ""), base=_p(_ROW), width_px=_p(widths["code"] - 6),
                            font_px=_p(_CELL), line_height=_CELL_LH / _CELL, chrome=chrome))
    if "pdesc" in widths:
        px = max(px, row_height(str(line.get("print_description") or ""), base=_p(_ROW),
                                width_px=_p(widths["pdesc"] - 6), font_px=_p(9.0), line_height=1.15,
                                chrome=chrome))
    return px / _SCALE


def _band_height(data: dict[str, Any]) -> float:
    band = _BAND_GAP + 3 * _TOT_PITCH + _TOT_H
    if data.get("show_stamp") and company_stamp_data_uri(data.get("seller") or {}):
        band += 6.0 + _STAMP_H
    return band


def _band_html(data: dict[str, Any], top: float) -> str:
    """Words box (left) · captions · amounts, four gold rows from ``top`` down."""
    totals = data.get("totals") or {}
    rate = _rate(data)
    rows = (
        ("Total", 338.6, "الإجمالى", 493.0, _money(totals.get("subtotal", totals.get("taxable", 0)))),
        ("Discount", 338.8, "الخصم", 492.6, _money(totals.get("discount", 0))),
        ("Vat", 342.1, f'ضريبة القيمة المضافة <bdi dir="ltr">%{rate}</bdi>', 488.3, _money(totals.get("vat", 0))),
        ("Net Total", 340.6, "الصافى", 491.5, _money(totals.get("total", 0))),
    )
    out = []
    top += _BAND_GAP
    for i, (en, en_l, ar, ar_r, amount) in enumerate(rows):
        t = top + i * _TOT_PITCH
        span = t + 4.3
        out.append(_box(_TOT_WORDS[0], t, _TOT_WORDS[1] - _TOT_WORDS[0], _TOT_H))
        out.append(_box(_TOT_LABEL[0], t, _TOT_LABEL[1] - _TOT_LABEL[0], _TOT_H))
        out.append(_box(_TOT_VALUE[0], t, _TOT_VALUE[1] - _TOT_VALUE[0], _TOT_H))
        out.append(_text(en_l, span, 80.0, 9.0, en))
        out.append(_text(ar_r - 130.0, span, 130.0, 9.0, ar, align="right", rtl=True))
        out.append(_text(_TOT_VALUE[0], span, _TOT_VALUE[1] - _TOT_VALUE[0], 9.0, amount, align="center"))
    words = amount_in_words_jood(totals.get("total", 0))
    width = _TOT_WORDS[1] - _TOT_WORDS[0] - 8.0
    out.append(_text(_TOT_WORDS[0] + 4.0, top + 3 * _TOT_PITCH + 4.3, width, _fit(words, width, 9.0, 6.5),
                     _esc(words), align="center", rtl=True, extra="white-space:nowrap;"))
    stamp_uri = company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""
    if stamp_uri:
        s_top = top + 3 * _TOT_PITCH + _TOT_H + 6.0
        centre = (_TOT_WORDS[0] + _TOT_WORDS[1]) / 2
        out.append(f'<div data-company-stamp="1" style="position:absolute; left:{_p(centre - 60)}px; '
                   f'top:{_p(s_top)}px; width:{_p(120)}px; height:{_p(_STAMP_H)}px;">'
                   f'<img src="{stamp_uri}" alt="stamp" style="width:100%; height:100%; object-fit:contain; '
                   f'display:block; filter:{_STAMP_FILTER};"></div>')
    return "".join(out)


def build_invoice_html_v35(data: dict[str, Any]) -> str:
    """Build «جود اكسسوار» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    cols = _columns(data.get("show_unit", True) is not False, bool(data.get("show_description")))
    widths = {k: w for k, _a, _e, w in cols}
    header = _seller_html(data.get("seller") or {}) + _frame_html(data)

    colgroup = "".join(f'<col style="width:{_p(w)}px">' for *_r, w in cols)

    # «Description» sits 21pt in from the left, «البيان» 20.5pt in from the right;
    # a column narrowed by «وصف الصنف» keeps only a small inset.
    name_pad = (21.0, 20.5) if widths["name"] >= 150 else (5.0, 5.0)

    def th(key: str, ar: str, en: str) -> str:
        if key == "name":
            return (f'<th class="h-name" style="padding:0 {_p(name_pad[1])}px 0 {_p(name_pad[0])}px;">'
                    '<div class="split"><span dir="ltr">Description</span>'
                    f'<span dir="rtl">{ar}</span></div></th>')
        if key == "pdesc":
            return f'<th class="h-pdesc"><div class="ar">{ar}</div></th>'
        return f'<th><div class="ar">{ar}</div><div class="en">{en}</div></th>'

    head = "<tr>" + "".join(th(k, ar, en) for k, ar, en, _w in cols) + "</tr>"

    def row(line: dict[str, Any]) -> str:
        cells = {
            "code": f'<bdi dir="ltr">{_esc(line.get("code"))}</bdi>',
            "name": f"<bdi>{_esc(line.get('name'))}</bdi>",
            "pdesc": f"<bdi>{_esc(line.get('print_description'))}</bdi>",
            "qty": _plain(line.get("qty")),
            "unit": f"<bdi>{_esc(line.get('unit'))}</bdi>",
            "price": _plain(line.get("price")),
            "total": _plain(line.get("before")),
        }
        return f'<tr style="height:{_p(_row_h(line, widths))}px;">' + "".join(
            f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in cols) + "</tr>"

    rows_top = _ITEMS_TOP + _HEAD_H
    band = _band_height(data)
    pages = paginate(lines, lambda ln: _row_h(ln, widths), budget=_PAGE_BOT - rows_top,
                     budget_last=_PAGE_BOT - rows_top - band)
    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        body = "".join(row(ln) for ln in page_lines)
        table_end = rows_top + sum(_row_h(ln, widths) for ln in page_lines)
        table = (f'<table class="items" style="left:{_p(_COLS[0][3])}px; top:{_p(_ITEMS_TOP)}px;">'
                 f"<colgroup>{colgroup}</colgroup><thead>{head}</thead><tbody>{body}</tbody></table>")
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
{table}
{_band_html(data, table_end) if last else ""}
</div>""")

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_ARIAL}; font-weight:700; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
  .box {{ position:absolute; box-sizing:border-box; border:{_p(_LINE)}px solid {_GOLD}; }}
  .t {{ position:absolute; white-space:nowrap; overflow:hidden; }}
  .m {{ position:absolute; display:flex; align-items:center; overflow:hidden; }}
  .h {{ position:absolute; font-family:{_CALIBRI}; white-space:nowrap; overflow:hidden; }}
  table.items {{ position:absolute; border-collapse:collapse; table-layout:fixed; direction:ltr;
                width:{_p(_TABLE_R - _COLS[0][3])}px; }}
  .items th, .items td {{ box-sizing:border-box; border:{_p(_LINE)}px solid {_GOLD}; text-align:center;
                         font-size:{_p(_CELL)}px; line-height:{_p(_CELL_LH)}px; padding:0 {_p(3)}px; }}
  .items th {{ height:{_p(_HEAD_H)}px; vertical-align:top; padding-top:{_p(0.9)}px; white-space:nowrap;
              overflow:hidden; }}
  .items th .ar {{ direction:rtl; line-height:{_p(13.2)}px; }}
  .items th .en {{ line-height:{_p(12.3)}px; }}
  .items th.h-name {{ vertical-align:middle; }}
  .items th.h-pdesc {{ vertical-align:middle; }}
  .items .split {{ display:flex; justify-content:space-between; }}
  .items td {{ vertical-align:top; padding-top:{_p(1.1)}px; padding-bottom:0; white-space:normal;
              overflow-wrap:anywhere; }}
  .items td.c-name {{ direction:rtl; }}
  .items td.c-pdesc {{ direction:rtl; font-size:{_p(9.0)}px; line-height:{_p(10.35)}px; }}
  .items td.c-qty, .items td.c-price, .items td.c-total {{ white-space:nowrap; }}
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


__all__ = ["build_invoice_html_v35", "amount_in_words_jood"]
