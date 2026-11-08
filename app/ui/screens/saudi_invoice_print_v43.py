"""«البساتين» — a replica of the sales invoice the user supplied on 2026-11-08
(«المتكامل» report printed through PDFium, A4: مؤسسه بيت البساتين للتجارة →
مؤسسة موسي حمد على شاجري التجارية, document 0273).

A *layout* replica for any seller: the seller (name, CR, VAT), the buyer, the
items, the totals, the amount in words, the QR and the stamp come live from the
shared ``data`` dict; every caption, box, colour and font size is the source's.

Fonts, as the source: Arial / Arial Bold for nearly everything, Tahoma for the two
VAT columns' figures (Windows system faces, nothing bundled), and «مبيعات» in
Traditional Arabic Bold — a Microsoft face that cannot ship, so it prints in the
bundled Amiri Bold (``amiri_arabic_700.woff2``, SIL OFL), the closest free Naskh.

What the program has no data for, and how it prints (user 2026-11-08):

* «هاتف / Tel» prints the seller's commercial registration (the source's
  1010884952 is the CR); «فاكس / Fax» stays empty, as in the source;
* «رقم الحساب» is the customer's code and «رقم المستند» the invoice number, each
  zero-padded like the source (02260, 0273); «المستودع» prints «الرئيسي»;
* the «- (1)» copy mark and «مبيعات» are fixed; «Print Date» is the print time;
* the summary row under the items sums the quantities, prices, VAT and totals and
  repeats the VAT rate, as the source's own row does;
* the report vendor's line under the bottom frame is left out (the frame stays);
* the stamp, which the source has none of, sits in the empty space left of the
  totals when «إظهار الختم» is ticked; «وصف الصنف» goes under the item name.

Geometry, measured from the A4 source with PyMuPDF (the header is a raster in the
source and was measured off its pixels), is kept in source points and scaled
×1056/841.92 onto the 816×1056 Letter sheet, like «الجهني» (v42). Shapes are one
SVG per sheet drawn in source points; text is absolutely placed on its baseline.
The header, the info boxes and the column heads repeat on every page with
«Page NO. x / y»; the summary row, the totals and the signatures print on the last.
"""

from __future__ import annotations

import base64
import datetime
import html
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.ui.screens.invoice_pagination import paginate, sheet_style
from app.ui.screens.saudi_invoice_print import (
    _ASSETS_DIR,
    _STAMP_FILTER,
    _clean_ar_words,
    company_stamp_data_uri,
    qr_vector_data_uri,
    with_print_descriptions,
)
# Arial's own advances (shaped joining forms), measured for «الجهني».
from app.ui.screens.saudi_invoice_print_v42 import _em as _arial_em
from app.ui.screens.saudi_invoice_print_v42 import _qr_modules

# ---------------------------------------------------------------------------
# Geometry — source points (A4, 595.32 × 841.92), scaled onto the Letter sheet.
# ---------------------------------------------------------------------------
_SHEET_W = 816
_SHEET_H = 1056
_SCALE = _SHEET_H / 841.92
_OFF_X = round((_SHEET_W - 595.32 * _SCALE) / 2, 2)


def _p(pt: float) -> float:
    """A length in source points → sheet px."""
    return round(pt * _SCALE, 3)


def _x(pt: float) -> float:
    return round(_OFF_X + pt * _SCALE, 3)


_INK = "#000000"
_ARIAL = "Arial,'Liberation Sans',sans-serif"
_TAHOMA = "Tahoma,Arial,sans-serif"
_AMIRI = "'Basateen Amiri','Traditional Arabic','Amiri',serif"
# Ascent / descent in ems (hhea) and the lift Chromium gives a line over GDI.
_METRICS = {
    "arial": (0.905, 0.212, 0.1),
    "tahoma": (1.0005, 0.2065, 0.1),
    "amiri": (1.124, 0.634, 0.06),
}
_FAMILY = {"arial": _ARIAL, "tahoma": _TAHOMA, "amiri": _AMIRI}

# Header (a rounded frame; the page pill with the copy circle; «فاتورة»; the dashed
# «مبيعات» box; Print Date; the QR; the seller block).
_FRAME = (20.16, 20.52, 574.44, 104.88)
_FRAME_W, _FRAME_R = 0.48, 9.36
_PILL = (22.08, 24.36, 191.52, 45.24)
_PILL_W = 0.84
_CIRCLE = (162.12, 25.68, 186.6, 44.16)
_CIRCLE_W = 1.44
_DASHED = (24.72, 63.0, 191.28, 91.6)
_DASHED_W, _DASH = 1.38, 2.88
_UNDERLINE = (92.88, 87.48, 123.24, 88.2)
_QR_BOX = (195.96, 27.24, 266.04, 97.32)
_QR_SIZE = _QR_BOX[3] - _QR_BOX[1]                 # printed square, centred in it
QR_PX = _p(_QR_SIZE)
_SELLER_CENTRE, _SELLER_HALF = 421.07, 139.0

# Info boxes (each its own 0.6 pt frame).
_BOX_W = 0.6
_INFO_BOXES = (
    # row 1: رقم المستند | رقم الحساب | التاريخ
    (20.28, 107.28, 103.44, 125.16), (104.28, 107.28, 179.16, 125.16),
    (307.44, 107.28, 382.32, 125.16), (383.28, 107.28, 440.16, 125.16),
    (441.72, 107.28, 516.6, 125.16), (517.44, 107.28, 574.32, 125.16),
    # row 2: طريقة الدفع | اسم العميل
    (20.28, 126.72, 103.44, 144.6), (104.28, 126.72, 179.16, 144.6),
    (180.0, 126.72, 516.6, 144.6), (517.44, 126.72, 574.32, 144.6),
    # row 3: المستودع | الرقم الضريبي
    (20.28, 145.44, 133.44, 163.32), (134.28, 145.44, 179.16, 163.32),
    (366.72, 144.0, 512.04, 163.44), (513.72, 145.44, 575.04, 164.88),
)

# Items table: one framed box per cell (0.48 pt), the columns right → left.
_CELL_W = 0.48
_COLS = {
    "no": (552.0, 574.56), "desc": (354.0, 552.0), "qty": (305.28, 354.0),
    "unit": (264.72, 305.28), "price": (207.0, 264.72), "rate": (163.44, 206.88),
    "vat": (112.56, 163.56), "total": (37.44, 112.56),
}
_HEAD_TOP, _HEAD_BOT = 165.72, 192.72
_HEAD_FILL = "#d8d8d8"
_ROWS_TOP = 195.0
_ROW = 15.0                        # a one-line row
_ROW_GAP = 1.44                    # white between two rows
_ROW_LH = 10.4                     # each further line of a wrapped name / description
_NAME_W = 194.0                    # room for the name inside «الوصف»
_NAME_MIN = 9.0                    # below this a long name wraps instead of shrinking
_BLUE = ("#9ebef5", "#e6effc")     # the «#» column, left → right
_CYAN = ("#00ffff", "#d2ffca")     # the summary row, top → bottom

# Below the last row: the summary row (T), then the totals, words and signatures
# at the source's offsets from T (the source's T is 211.44).
_T0 = 211.44
_TOTALS = (
    # (caption box, value box, caption, caption size, caption base, value base)
    ((502.56, 225.72, 573.72, 245.88), (427.44, 227.28, 502.32, 246.72), "الإجمالي", 14.0, 239.76, 240.96),
    ((503.28, 246.72, 574.44, 266.88), (426.72, 246.0, 502.32, 267.6), "الخصم المقطوع", 12.0, 260.04, 260.76),
    ((501.0, 267.0, 574.44, 287.88), (427.44, 267.0, 502.32, 288.0), "الضريبة المضافة", 9.96, 279.96, 281.4),
    ((503.28, 287.28, 574.44, 307.44), (426.72, 287.28, 502.32, 307.44), "صافي الفاتورة", 14.0, 301.32, 301.32),
)
_WORDS_BOX = (20.28, 287.28, 425.88, 307.44)
_SIGN_BOX = (20.28, 309.0, 574.44, 358.32)
_SIGN_BASE = 322.44
_SIGNERS = ((543.2, "العميـــــــــل..."), (325.69, "البـــــــــــائع..."), (98.1, "المـــــــدير..."))
_STAMP = (250.0, 226.0, 150.0, 58.0)              # left, top (at T0), width, height
_BOTTOM_BOX = (20.28, 783.0, 574.44, 812.16)      # the empty frame at the foot of every page
_ROUND_W, _ROUND_R = 1.44, 9.36

_PAGE_ROWS_BOT = 778.0                            # rows stop above the bottom frame …
_LAST_ROWS_BOT = 778.0 - (_SIGN_BOX[3] - _T0) - _ROW_GAP   # … and leave room for the band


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


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _ltr(value: Any) -> str:
    return f'<bdi dir="ltr">{_esc(value)}</bdi>'


def _one_line(text: Any) -> str:
    return " ".join(str(text or "").split())


def _padded(value: Any, width: int) -> str:
    """«273» → «0273»: the source pads its numeric document / account numbers."""
    text = str(value or "").strip()
    return text.zfill(width) if text.isdigit() else text


def _as_datetime(value: Any) -> datetime.datetime | None:
    if isinstance(value, datetime.datetime):
        return value
    if isinstance(value, datetime.date):
        return datetime.datetime(value.year, value.month, value.day)
    try:
        return datetime.datetime.fromisoformat(str(value or "").strip())
    except ValueError:
        return None


def _date(value: Any) -> str:
    moment = _as_datetime(value)
    return moment.strftime("%Y/%m/%d") if moment else _esc(str(value or "")[:10])


def _payment(data: dict[str, Any]) -> str:
    label = str(data.get("payment_label") or "").strip()
    if not label or "نقد" in label or "كاش" in label:
        return "نقدي"
    return label


def _rate(lines: list[dict[str, Any]]) -> Decimal:
    rates = {_dec(15 if ln.get("vat_rate") in (None, "") else ln.get("vat_rate")) for ln in lines}
    return rates.pop() if len(rates) == 1 else Decimal("15")


def _words(total: Any) -> str:
    """«فقط ثلاثة آلاف وستمائة وثمانون ريال سعودي» — the source's wording."""
    amount = _dec(total).quantize(Decimal("0.01"), ROUND_HALF_UP)
    riyals = int(amount)
    halalas = int((amount - riyals) * 100)
    try:
        from num2words import num2words

        def spell(n: int) -> str:
            return _clean_ar_words(num2words(n, lang="ar"))
    except Exception:  # noqa: BLE001 - fall back to digits if the lib is missing
        def spell(n: int) -> str:
            return str(n)
    text = f"فقط {spell(riyals)} ريال سعودي"
    if halalas:
        text += f" و{spell(halalas)} هللة"
    return text


def _fit(text: str, width: float, size: float, floor: float, *, bold: bool = False) -> float:
    """The font size (pt) that keeps ``text`` on one line within ``width`` pt."""
    need = _arial_em(text, bold=bold) * size
    return size if need <= width else max(floor, size * width / need)


def _wrap(text: str, width: float, size: float) -> list[str]:
    """``text`` word-wrapped to ``width`` pt at ``size`` on Arial's own advances."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}" if current else word
        if current and _arial_em(trial) * size * 1.02 > width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current or not lines:
        lines.append(current)
    return lines


# ---------------------------------------------------------------------------
# Drawing primitives
# ---------------------------------------------------------------------------
def _text(left: float, right: float, base: float, body: str, *, size: float = 12.0,
          face: str = "arial", bold: bool = False, align: str = "center", extra: str = "") -> str:
    """One RTL text line between ``left`` and ``right`` (pt) sitting on ``base``."""
    asc, desc, lift = _METRICS[face]
    top = base - (asc - lift) * size
    return (f'<div style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'direction:rtl; text-align:{align}; font-family:{_FAMILY[face]}; font-size:{_p(size)}px; '
            f'font-weight:{700 if bold else 400}; line-height:{_p((asc + desc) * size)}px; '
            f'white-space:nowrap; overflow:visible; {extra}">{body}</div>')


def _framed(x0: float, y0: float, x1: float, y1: float, width: float, *, fill: str = "",
            sides: dict[str, float] | None = None) -> str:
    """A box whose ink spans ``x0..x1 × y0..y1`` (outer edges), its rules ``width``
    thick (or per side in ``sides``), drawn as filled bars like the source's clusters."""
    w = {"top": width, "bottom": width, "left": width, "right": width, **(sides or {})}
    out = []
    if fill:
        out.append(f'<rect x="{x0}" y="{y0}" width="{round(x1 - x0, 3)}" height="{round(y1 - y0, 3)}" '
                   f'fill="{fill}"/>')
    out.append(f'<rect x="{x0}" y="{y0}" width="{round(x1 - x0, 3)}" height="{w["top"]}" fill="{_INK}"/>')
    out.append(f'<rect x="{x0}" y="{round(y1 - w["bottom"], 3)}" width="{round(x1 - x0, 3)}" '
               f'height="{w["bottom"]}" fill="{_INK}"/>')
    out.append(f'<rect x="{x0}" y="{y0}" width="{w["left"]}" height="{round(y1 - y0, 3)}" fill="{_INK}"/>')
    out.append(f'<rect x="{round(x1 - w["right"], 3)}" y="{y0}" width="{w["right"]}" '
               f'height="{round(y1 - y0, 3)}" fill="{_INK}"/>')
    return "".join(out)


def _rounded(box: tuple[float, float, float, float], width: float, radius: float, **attrs: str) -> str:
    """A rounded frame whose ink's outer edge is ``box``."""
    x0, y0, x1, y1 = box
    half = width / 2
    extra = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return (f'<rect x="{x0 + half}" y="{y0 + half}" width="{round(x1 - x0 - width, 3)}" '
            f'height="{round(y1 - y0 - width, 3)}" rx="{radius}" fill="none" stroke="{_INK}" '
            f'stroke-width="{width}"{extra}/>')


_DEFS = (f'<defs><linearGradient id="b43blue" x1="0" y1="0" x2="1" y2="0">'
         f'<stop offset="0" stop-color="{_BLUE[0]}"/><stop offset="1" stop-color="{_BLUE[1]}"/>'
         f'</linearGradient><linearGradient id="b43cyan" x1="0" y1="0" x2="0" y2="1">'
         f'<stop offset="0" stop-color="{_CYAN[0]}"/><stop offset="1" stop-color="{_CYAN[1]}"/>'
         f'</linearGradient></defs>')


def _svg(shapes: str) -> str:
    """The sheet's shapes, drawn in source points over the whole Letter sheet."""
    view = f"{round(-_OFF_X / _SCALE, 4)} 0 {round(_SHEET_W / _SCALE, 4)} {round(_SHEET_H / _SCALE, 4)}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_SHEET_W}" height="{_SHEET_H}" '
            f'viewBox="{view}" style="position:absolute; left:0; top:0;" shape-rendering="geometricPrecision">'
            f"{_DEFS}{shapes}</svg>")


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
_AMIRI_FILE = "amiri_arabic_700.woff2"
_FONT_CACHE: dict[str, str] = {}


def _font_face_css() -> str:
    if _AMIRI_FILE not in _FONT_CACHE:
        try:
            raw = (_ASSETS_DIR / _AMIRI_FILE).read_bytes()
            _FONT_CACHE[_AMIRI_FILE] = "data:font/woff2;base64," + base64.b64encode(raw).decode("ascii")
        except OSError:
            _FONT_CACHE[_AMIRI_FILE] = ""
    uri = _FONT_CACHE[_AMIRI_FILE]
    if not uri:
        return ""
    return ("@font-face { font-family:'Basateen Amiri'; font-weight:700; "
            f"src:url({uri}) format('woff2'); }}")


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def _qr_html(payload: Any) -> str:
    """The QR filling the source's square box, its
    4-module quiet zone trimmed as the source prints it edge to edge."""
    uri = qr_vector_data_uri(payload)
    if not uri:
        return ""
    modules = _qr_modules(str(payload)) if payload else 0
    scale = (modules + 8) / modules if modules else 1.0
    img = round(QR_PX * scale, 3)
    shift = round((QR_PX - img) / 2, 3)
    left = (_QR_BOX[0] + _QR_BOX[2]) / 2 - _QR_SIZE / 2
    return (f'<div style="position:absolute; left:{_x(left)}px; top:{_p(_QR_BOX[1])}px; width:{QR_PX}px; '
            f'height:{QR_PX}px; overflow:hidden; background:#fff;"><img src="{uri}" alt="QR" '
            f'style="position:absolute; left:{shift}px; top:{shift}px; width:{img}px; height:{img}px; '
            f'display:block;"></div>')


def _header(data: dict[str, Any], index: int, count: int, printed: datetime.datetime) -> tuple[str, str]:
    """(shapes, text) of the block that repeats on every page."""
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    shapes = [
        _rounded(_FRAME, _FRAME_W, _FRAME_R),
        _rounded(_PILL, _PILL_W, (_PILL[3] - _PILL[1]) / 2),
    ]
    cx0, cy0, cx1, cy1 = _CIRCLE
    shapes.append(f'<ellipse cx="{(cx0 + cx1) / 2}" cy="{(cy0 + cy1) / 2}" rx="{(cx1 - cx0 - _CIRCLE_W) / 2}" '
                  f'ry="{(cy1 - cy0 - _CIRCLE_W) / 2}" fill="none" stroke="{_INK}" stroke-width="{_CIRCLE_W}"/>')
    shapes.append(_rounded(_DASHED, _DASHED_W, 0, stroke_dasharray=f"{_DASH} {_DASH}"))
    ux0, uy0, ux1, uy1 = _UNDERLINE
    shapes.append(f'<rect x="{ux0}" y="{uy0}" width="{round(ux1 - ux0, 3)}" height="{round(uy1 - uy0, 3)}" '
                  f'fill="{_INK}"/>')
    for box in _INFO_BOXES:
        shapes.append(_framed(*box, _BOX_W))
    for key, (x0, x1) in _COLS.items():
        fill = "url(#b43blue)" if key == "no" else _HEAD_FILL
        shapes.append(_framed(x0, _HEAD_TOP, x1, _HEAD_BOT, _CELL_W, fill=fill))
    shapes.append(_rounded(_BOTTOM_BOX, _ROUND_W, _ROUND_R))

    text = [
        _text(34.2, 100.0, 36.84, "Page NO.", size=7.92, bold=True, align="left", extra="direction:ltr;"),
        _text(80.0, 106.5, 37.68, _ltr(index), size=9.96, bold=True, align="left",
              extra="direction:ltr; text-align:right;"),
        _text(108.84, 112.0, 36.84, "/", size=7.92, bold=True, align="left", extra="direction:ltr;"),
        _text(114.72, 140.0, 37.68, _ltr(count), size=9.96, bold=True, align="left", extra="direction:ltr;"),
        _text(148.1, 160.0, 36.84, "ــ", size=7.92, bold=True, align="left", extra="direction:ltr;"),
        _text(170.16, 180.0, 38.52, "1", size=12.0, bold=True, align="left", extra="direction:ltr;"),
        _text(60.0, 156.0, 56.88, "فاتــــــــــــورة", size=14.04),
        _text(60.0, 156.12, 81.6, "مبيعات", size=16.0, face="amiri", bold=True),
        _text(36.96, 90.0, 99.36, "Print Date", size=7.92, bold=True, align="left", extra="direction:ltr;"),
        _text(90.24, 140.0, 99.36, printed.strftime("%Y/%m/%d"), size=7.92, align="left", extra="direction:ltr;"),
        _text(141.46, 186.0, 99.36, printed.strftime("%I:%M %p").lower(), size=7.92, align="left",
              extra="direction:ltr;"),
        _qr_html(data.get("qr_payload")),
    ]

    # Seller: the name centred where the source's sits; «Tel» = CR, «Fax» empty; VAT.
    name = _one_line(seller.get("name"))
    if name:
        size = _fit(name, 2 * _SELLER_HALF, 14.04, 9.0)
        text.append(_text(_SELLER_CENTRE - _SELLER_HALF, _SELLER_CENTRE + _SELLER_HALF, 38.04,
                          f"<bdi>{_esc(name)}</bdi>", size=size))
    text.append(_text(500.0, 564.8, 61.92, "هاتف / Tel", bold=True, align="right"))
    text.append(_text(400.0, 509.9, 61.92, _ltr(seller.get("cr")), bold=True, align="right"))
    text.append(_text(330.0, 394.7, 61.08, "فاكس / Fax", size=9.96, bold=True, align="right"))
    text.append(_text(450.0, 515.1, 83.04, "الرقم الضريبي", bold=True, align="right"))
    text.append(_text(290.0, 452.97, 83.76, _ltr(seller.get("vat")), bold=True, align="right"))

    # Info boxes: captions and values centred in their boxes, the source's way.
    def centred(box: int, base: float, body: str, size: float = 12.0) -> str:
        x0, _, x1, _ = _INFO_BOXES[box]
        return _text(x0, x1, base, body, size=size)

    def right(box: int, base: float, body: str, pad: float, size: float = 12.0) -> str:
        x0, _, x1, _ = _INFO_BOXES[box]
        return _text(x0 + 1.0, x1 - pad, base, body, size=size, align="right")

    cname = _one_line(customer.get("name"))
    cname_box = _INFO_BOXES[8][2] - _INFO_BOXES[8][0] - 3.0
    text += [
        centred(0, 119.52, _ltr(_padded(data.get("invoice_number"), 4))),
        centred(1, 119.52, "رقم المستند"),
        centred(2, 119.52, _ltr(_padded(customer.get("code"), 5))),
        centred(3, 119.52, "رقم الحساب"),
        centred(4, 119.52, _ltr(_date(data.get("issue_datetime")))),
        centred(5, 119.52, "التاريخ"),
        centred(6, 138.96, _esc(_payment(data))),
        centred(7, 138.96, "طريقة الدفع"),
        right(8, 138.96, f"<bdi>{_esc(cname)}</bdi>", 1.27, size=_fit(cname, cname_box, 12.0, 7.0)),
        right(9, 138.96, "اسم العميل", 1.42),
        centred(10, 157.68, "الرئيسي"),
        centred(11, 157.68, "المستودع"),
        right(12, 156.96, _ltr(customer.get("vat")), 1.35),
        centred(13, 158.4, "الرقم الضريبي"),
    ]

    # Column heads.
    heads = (
        ("no", ((181.8, "#", 7.92, False),)),
        ("desc", ((177.0, "الوصف", 9.96, False), (188.04, "Discreption", 9.96, False))),
        ("qty", ((177.0, "الكمية", 9.96, False), (188.04, "Qty", 9.96, False))),
        ("unit", ((177.0, "الوحدة", 9.96, False), (188.04, "Unit", 9.96, False))),
        ("price", ((177.0, "السـعر", 9.96, False), (188.04, "Price", 9.96, False))),
        ("rate", ((176.88, "<bdi dir=\"ltr\">VAT %</bdi>", 9.96, True), (188.4, "<bdi dir=\"ltr\">% ضريبة</bdi>", 9.96, True))),
        ("vat", ((176.4, "VAT", 9.36, True), (187.92, "<bdi dir=\"ltr\">...Amount</bdi>", 9.36, True))),
        ("total", ((177.0, "الإجمالي", 9.96, False), (188.04, "Total", 9.96, False))),
    )
    for key, rows in heads:
        x0, x1 = _COLS[key]
        for base, body, size, bold in rows:
            text.append(_text(x0, x1, base, body, size=size, bold=bold))
    return "".join(shapes), "".join(text)


def _name_lines(line: dict[str, Any]) -> tuple[list[str], float]:
    """The «الوصف» cell's lines and their size: the name on one line at 12 pt
    (shrunk down to 9 pt), else wrapped at 9 pt; «وصف الصنف» under it at 9 pt."""
    name = _one_line(line.get("name"))
    size = _fit(name, _NAME_W, 12.0, _NAME_MIN)
    names = [name]
    if _arial_em(name) * size > _NAME_W:
        names = _wrap(name, _NAME_W, _NAME_MIN)
    desc = _one_line(line.get("print_description"))
    if desc:
        size = min(size, _NAME_MIN) if len(names) > 1 else size
        names += _wrap(desc, _NAME_W, _NAME_MIN)
    return names, size


def _row_h(line: dict[str, Any]) -> float:
    names, _ = _name_lines(line)
    return _ROW + _ROW_LH * (len(names) - 1)


def _row(line: dict[str, Any], index: int, top: float, height: float, show_unit: bool) -> tuple[str, str]:
    bottom = top + height
    shapes = []
    for key, (x0, x1) in _COLS.items():
        shapes.append(_framed(x0, top, x1, bottom, _CELL_W, fill="url(#b43blue)" if key == "no" else ""))
    mid = top + (height - _ROW) / 2          # one-line figures sit centred in a tall row

    def cell(key: str, base: float, body: str, size: float, face: str = "arial") -> str:
        x0, x1 = _COLS[key]
        return _text(x0, x1, base, body, size=size, face=face)

    names, size = _name_lines(line)
    if len(names) == 1:
        name_html = _text(*_COLS["desc"], mid + 11.52, f"<bdi>{_esc(names[0])}</bdi>", size=size)
    else:
        x0, x1 = _COLS["desc"]
        lines = "<br>".join(f"<bdi>{_esc(t)}</bdi>" for t in names)
        name_html = _text(x0 + 2.0, x1 - 2.0, top + 9.6, lines, size=_NAME_MIN,
                          extra=f"white-space:normal; line-height:{_p(_ROW_LH)}px;")
    text = [
        cell("no", mid + 10.08, _ltr(index), 7.92),
        name_html,
        cell("qty", mid + 11.52, _ltr(_money(line.get("qty"))), 12.0),
        cell("unit", mid + 11.52, f"<bdi>{_esc(line.get('unit'))}</bdi>" if show_unit else "", 12.0),
        cell("price", mid + 11.52, _ltr(_money(line.get("price"))), 12.0),
        cell("rate", mid + 9.84, _ltr(_money(15 if line.get("vat_rate") in (None, "") else line.get("vat_rate"))),
             7.92, "tahoma"),
        cell("vat", mid + 9.84, _ltr(_money(line.get("vat_amount"))), 7.92, "tahoma"),
        cell("total", mid + 11.52, _ltr(_money(line.get("total"))), 12.0),
    ]
    return "".join(shapes), "".join(text)


def _band(data: dict[str, Any], lines: list[dict[str, Any]], top: float) -> tuple[str, str]:
    """The summary row at ``top`` and, under it, the totals, the words and the signatures."""
    dy = top - _T0
    shapes, text = [], []
    for key, (x0, x1) in _COLS.items():
        fill = {"no": "url(#b43blue)", "rate": "", "vat": ""}.get(key, "url(#b43cyan)")
        shapes.append(_framed(x0, top, x1, top + _ROW, _CELL_W, fill=fill))

    def sum_of(key: str) -> Decimal:
        return sum((_dec(ln.get(key)) for ln in lines), Decimal(0))

    for key, body, size, face, base in (
        ("qty", _money(sum_of("qty")), 7.92, "arial", 10.08),
        ("price", _money(sum_of("price")), 7.92, "arial", 10.08),
        ("rate", _money(_rate(lines)), 9.96, "tahoma", 10.56),
        ("vat", _money(sum_of("vat_amount")), 9.96, "tahoma", 10.56),
        ("total", _money(sum_of("total")), 7.92, "arial", 10.08),
    ):
        x0, x1 = _COLS[key]
        text.append(_text(x0, x1, top + base, _ltr(body), size=size, face=face))

    totals = data.get("totals") or {}
    values = (totals.get("subtotal", 0), totals.get("discount", 0), totals.get("vat", 0), totals.get("total", 0))
    sides = ({}, {"top": 1.32, "bottom": 1.32}, {}, {"top": 1.32})
    caption_sides = ({}, {}, {"left": 1.32}, {})
    for (cap_box, val_box, caption, cap_size, cap_base, val_base), value, side, cap_side in zip(
            _TOTALS, values, sides, caption_sides):
        cx0, cy0, cx1, cy1 = cap_box
        vx0, vy0, vx1, vy1 = val_box
        shapes.append(_framed(cx0, cy0 + dy, cx1, cy1 + dy, _BOX_W, sides=cap_side))
        shapes.append(_framed(vx0, vy0 + dy, vx1, vy1 + dy, _BOX_W, sides=side))
        text.append(_text(cx0, cx1, cap_base + dy, caption, size=cap_size))
        text.append(_text(vx0, vx1, val_base + dy, _ltr(_money(value)), size=14.04))

    wx0, wy0, wx1, wy1 = _WORDS_BOX
    shapes.append(_framed(wx0, wy0 + dy, wx1, wy1 + dy, _BOX_W))
    words = _words(totals.get("total", 0))
    text.append(_text(wx0 + 1.0, wx1 - 1.29, 301.32 + dy, f"<bdi>{_esc(words)}</bdi>",
                      size=_fit(words, wx1 - wx0 - 3.0, 14.04, 8.0), align="right"))

    sx0, sy0, sx1, sy1 = _SIGN_BOX
    shapes.append(_rounded((sx0, sy0 + dy, sx1, sy1 + dy), _ROUND_W, _ROUND_R))
    for right, caption in _SIGNERS:
        text.append(_text(right - 120.0, right, _SIGN_BASE + dy, caption, bold=True, align="right"))

    stamp = company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""
    if stamp:
        left, stop, width, height = _STAMP
        text.append(f'<div data-company-stamp="1" style="position:absolute; left:{_x(left)}px; '
                    f'top:{_p(stop + dy)}px; width:{_p(width)}px; height:{_p(height)}px;"><img src="{stamp}" '
                    f'alt="stamp" style="width:100%; height:100%; object-fit:contain; display:block; '
                    f'filter:{_STAMP_FILTER};"></div>')
    return "".join(shapes), "".join(text)


def build_invoice_html_v43(data: dict[str, Any]) -> str:
    """Build «البساتين» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    show_unit = data.get("show_unit", True) is not False
    printed = datetime.datetime.now()
    pitch = lambda ln: _row_h(ln) + _ROW_GAP  # noqa: E731 - a row and the gap under it
    pages = paginate(lines, pitch, budget=_PAGE_ROWS_BOT - _ROWS_TOP,
                     budget_last=_LAST_ROWS_BOT - _ROWS_TOP)
    count = len(pages)
    number = 0
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        shapes, text = _header(data, index, count, printed)
        top = _ROWS_TOP
        for ln in page_lines:
            number += 1
            height = _row_h(ln)
            row_shapes, row_text = _row(ln, number, top, height, show_unit)
            shapes += row_shapes
            text += row_text
            top += height + _ROW_GAP
        if last:
            band_shapes, band_text = _band(data, lines, top)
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
  body {{ background:#e9e9ea; font-family:{_ARIAL}; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ position:relative; box-sizing:border-box; width:{_SHEET_W}px; height:{_SHEET_H}px;
            margin:24px auto; background:#ffffff; overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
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


__all__ = ["build_invoice_html_v43", "QR_PX"]
