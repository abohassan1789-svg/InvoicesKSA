"""«الجهني» — a replica of the tax invoice the user supplied on 2026-11-04
(an ActiveReports A4 page printed through «Microsoft Print to PDF»: شركة المحرك
المتميز لتجارة الجملة والتجزئة → محل عيد سعيد سعد الجهني للتجارة, SALES-3278).

A *layout* replica: the seller (name, address, CR, VAT, logo), the buyer, the
items, the totals, the amount in words, the QR and the stamp come live from the
shared ``data`` dict; every caption is the source's own.

The source is set in Arial (regular, and bold for the seller name and the title)
— Windows system faces, nothing bundled. ActiveReports stretches every *data*
field with kashida (``ـ``) — «شـركة المحـرك المتمـيز», «حبـة», «نقـد» — while the
captions stay plain; :func:`_kashida` puts one stretch in each Arabic word at the
joint Windows' Uniscribe picks (Seen → final Ha → Alef → Ba+Ra → final Ra → Ba+Ya
→ the last joint), with the source's own length per field.

What the program has no data for, and how it prints:

* «الفرع» prints the source's «المركز الرئيسي»;
* «التاريخ هجري» is the invoice date in Umm al-Qura (Chromium's ICU, filled in at
  load like the statements' Hijri dates);
* «م.الخصم» is the line discount — always «0» (the program's discount is the
  invoice-level «مبلغ الخصم» in the totals);
* «عدد الاصناف» is the sum of the quantities, as the source's 262;
* «المبلغ المدفوع» is the total for a cash invoice and 0 otherwise;
* «جوال العميل» is the customer's phone; an empty customer address prints the
  source's «, ,»;
* «وصف الصنف» (``show_description``) goes on a second line under the name, where
  the source's own rows carry one;
* the stamp, which the source has none of, sits in the empty space left of the
  totals when «إظهار الختم» is ticked.

Geometry, measured from the A4 source with PyMuPDF, is kept in source points and
scaled ×1056/841.92 onto the 816×1056 Letter sheet (the whole A4 page, centred),
like «تموينات» (v38). The QR and the logo are the source's own size and place.
The header block (frame, info, column heads) repeats on every page; the totals
print on the last page only; «صفحة x من y» on every page, as the source.
"""

from __future__ import annotations

import datetime
import html
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.models.sales_invoice import is_paid_payment
from app.ui.screens.invoice_pagination import paginate, sheet_style
from app.ui.screens.saudi_invoice_print import (
    _STAMP_FILTER,
    company_logo_data_uri,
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
    return round(pt * _SCALE, 3)


def _x(pt: float) -> float:
    return round(_OFF_X + pt * _SCALE, 3)


_ARIAL = "Arial,'Liberation Sans',sans-serif"
_ASC, _DESC = 0.905, 0.212        # Arial hhea ascent / descent, in ems
_BASELINE_FIX = 0.1               # Chromium seats an Arial line ~0.1 em higher than GDI did
_INK = "#000000"
_HEAD_FILL = "#e0e0e0"
_SIZE = 9.96                      # every line but the seller name
_NAME_SIZE = 12.0
# The source's «thick» rules are clusters of 0.375 pt hairlines starting at a
# given edge; they print (and rasterise) as ~0.8 pt from 0.12 pt before it.
_THICK = 0.8
_RULE_OFF = 0.12
_HAIR = 0.48                      # the header frame
_ROW_HAIR = 0.36                  # the rule under each item row, as it prints

# Header frame, QR, logo, seller lines.
_FRAME = (19.2, 12.24, 564.84, 114.24)
_QR_L, _QR_T, _QR_SIZE = 26.4, 19.32, 92.16
QR_PX = _p(_QR_SIZE)
_LOGO = (246.0, 19.2, 85.08, 78.0)          # left, top, width, height
_SELLER_R = 555.85

# Items table.
_HEAD_TOP, _HEAD_BOT = 255.96, 284.4          # the grey fills
_HEAD_RULES = (255.24, 284.28)                # top / bottom rules (as they print)
_COL_EDGES = (19.32, 68.88, 260.28, 302.76, 345.36, 394.92, 430.32, 465.84, 508.32, 572.16)
_ROWS_TOP = 288.24
_ROW = 14.4                                   # a one-line row
_ROW_EXTRA = 10.2                             # each further line of a wrapped name
_ROW_LH = 11.76                               # line pitch inside a row
_ROW_BASE = 9.36                              # row top → first baseline
_ROW_L, _ROW_R = 19.2, 572.04                 # the hairline under each row
_NAME_W = 187.0                               # room for the name inside «وصف الصنف»
_LAST_ROWS_BOT = 548.0                        # rows stop above the totals on the last page
_PAGE_ROWS_BOT = 708.0                        # … and above «صفحة» on the pages before it

# Totals (last page).
_TOT_BOXES = ((559.8, 573.96), (574.68, 588.12), (588.96, 602.28), (603.0, 616.44), (617.16, 631.32))
_TOT_BASES = (569.64, 583.8, 598.08, 612.24, 626.4)
_TOT_L, _TOT_R = 493.8, 572.52
_TOT_VAL_R = 485.1
_WORDS_BOX = (651.96, 666.84)
_NOTES_BOX = (673.2, 688.08)
_STAMP = (300.0, 556.0, 120.0, 84.0)          # left, top, width, height — beside the totals
_PAGE_BASE = 725.4
_ADDRESS_MIN = 8.5                            # below this a customer address wraps instead

# Kashida — tatweels per stretch, per field (the source's own lengths).
_K_SELLER, _K_ADDRESS, _K_BRANCH, _K_TITLE = 3, 2, 4, 5
_K_CUSTOMER, _K_PAYMENT, _K_UNIT, _K_ITEM, _K_WORDS, _K_PAGE = 2, 3, 2, 3, 3, 3


# ---------------------------------------------------------------------------
# Kashida
# ---------------------------------------------------------------------------
_TATWEEL = "ـ"
_DUAL = set("بتثجحخسشصضطظعغفقكلمنهيىئ" + _TATWEEL)      # join on both sides
_JOINING = _DUAL | set("اأإآدذرزوؤة")                    # join to the letter before
_SEEN, _HA, _ALEF, _BA = set("سشصض"), set("ةه"), set("اأإآ"), set("بتثنيىئ")
_NO_KASHIDA = {"ريال"}            # Arial draws it as the ﷼ ligature; the source never stretches it


def _kashida_word(word: str, count: int) -> str:
    """One stretch of ``count`` tatweels in an Arabic word, where Uniscribe puts it."""
    if count <= 0 or len(word) < 2 or word in _NO_KASHIDA or _TATWEEL in word:
        return word
    if any(not ("ء" <= ch <= "ي") for ch in word):
        return word
    n = len(word)
    joints = [i for i in range(n - 1)
              if word[i] in _DUAL and word[i + 1] in _JOINING
              and not (word[i] == "ل" and word[i + 1] in _ALEF)]     # never split lam-alef
    if not joints:
        return word

    def last(rule) -> int | None:
        hits = [i for i in joints if rule(i)]
        return hits[-1] if hits else None

    rules = (
        lambda i: word[i] in _SEEN,
        lambda i: i == n - 2 and word[i + 1] in _HA,
        lambda i: word[i + 1] in _ALEF or (word[i + 1] == "ل" and i + 2 < n and word[i + 2] in _ALEF),
        lambda i: word[i + 1] in _BA and i + 2 < n and word[i + 2] in "رز",
        lambda i: word[i + 1] == "ر",
        lambda i: word[i + 1] in _BA and i + 2 == n - 1 and word[i + 2] in "يى",
        lambda i: True,
    )
    for rule in rules:
        at = last(rule)
        if at is not None:
            return word[: at + 1] + _TATWEEL * count + word[at + 1:]
    return word


_ARABIC_RUN = re.compile("[ء-غف-ي]+")


def _kashida(text: Any, count: int) -> str:
    """``text`` with one kashida stretch in every Arabic word (spaces kept); a word
    glued to digits («ظلم14263») is stretched in its Arabic part, as the source."""
    def word(w: str) -> str:
        if _TATWEEL in w:                  # already stretched by hand: leave it
            return w
        return _ARABIC_RUN.sub(lambda m: _kashida_word(m.group(0), count), w)
    return " ".join(word(w) for w in str(text or "").split(" "))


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


def _qty(value: Any) -> str:
    return f"{_dec(value).quantize(Decimal('0.001'), ROUND_HALF_UP):,.3f}"


def _general(value: Any) -> str:
    """The source's general number format: 2 dp at most, no trailing zeros, no
    thousands separator («2046.52», «15690.02», «0», «262»)."""
    text = f"{_dec(value).quantize(Decimal('0.01'), ROUND_HALF_UP):f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _rate(line: dict[str, Any]) -> str:
    rate = line.get("vat_rate")
    return f"{_general(15 if rate in (None, '') else rate)}%"


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def _ltr(value: Any) -> str:
    return f'<bdi dir="ltr">{_esc(value)}</bdi>'


def _as_date(value: Any) -> datetime.date | None:
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _gregorian(value: Any) -> str:
    d = _as_date(value)
    return d.strftime("%Y/%m/%d") if d else _esc(str(value or "")[:10])


def _hijri(value: Any) -> str:
    """«1446/04/20» — Qt's civil Hijri date, upgraded to Umm al-Qura at load."""
    d = _as_date(value)
    if not d:
        return ""
    from PySide6.QtCore import QCalendar, QDate  # noqa: PLC0415 - local, rarely used
    parts = QCalendar(QCalendar.System.IslamicCivil).partsFromDate(QDate(d.year, d.month, d.day))
    return (f'<bdi dir="ltr" data-hijri="{d.isoformat()}">'
            f"{parts.year}/{parts.month:02d}/{parts.day:02d}</bdi>")


_HIJRI_SCRIPT = """<script>
(function(){
  var fmt; try { fmt = new Intl.DateTimeFormat('en-US-u-ca-islamic-umalqura',
      {day:'numeric', month:'numeric', year:'numeric', timeZone:'UTC'}); } catch (e) { return; }
  document.querySelectorAll('[data-hijri]').forEach(function(el){
    var p = {}; fmt.formatToParts(new Date(el.getAttribute('data-hijri') + 'T00:00:00Z'))
      .forEach(function(x){ p[x.type] = x.value; });
    var y = String(p.year).replace(/\\D/g, ''), m = +p.month, d = +p.day;
    if (!y || !m || !d) return;
    el.textContent = y + '/' + (m < 10 ? '0' : '') + m + '/' + (d < 10 ? '0' : '') + d;
  });
})();
</script>"""


def _one_line(text: Any) -> str:
    """A stored multi-line address as one line."""
    return " - ".join(part.strip() for part in str(text or "").splitlines() if part.strip())


def _payment(data: dict[str, Any]) -> str:
    label = str(data.get("payment_label") or "").strip()
    return "نقد" if (not label or "نقد" in label or "كاش" in label) else label


def _is_cash(data: dict[str, Any]) -> bool:
    return _payment(data) == "نقد"


def _is_paid(data: dict[str, Any]) -> bool:
    """Paid on the invoice: نقدي, تحويل, شيك or نقاط بيع — anything but آجل."""
    return is_paid_payment(data.get("payment_label") or data.get("payment_type"))


def _words(total: Any) -> str:
    """«فقط خمسة عشر ألف و ستمائة و تسعون ريال واثنان هلله لا غير» — the source's
    wording: «ألف» (not «ألفاً»), «ريال», halalas joined with «و», «هلله»."""
    amount = _dec(total).quantize(Decimal("0.01"), ROUND_HALF_UP)
    riyals = int(amount)
    halalas = int((amount - riyals) * 100)
    try:
        from num2words import num2words

        def spell(n: int) -> str:
            words = " ".join(num2words(n, lang="ar").split())
            return " ".join({"ألفاً": "ألف", "ألفا": "ألف"}.get(w, w) for w in words.split())
    except Exception:  # noqa: BLE001 - fall back to digits if the lib is missing
        def spell(n: int) -> str:
            return str(n)
    text = f"فقط {spell(riyals)} ريال"
    if halalas:
        text += f" و{spell(halalas)} هلله"
    return text + " لا غير"


# ---------------------------------------------------------------------------
# Drawing primitives
# ---------------------------------------------------------------------------
def _line(left: float, right: float, base: float, body: str, *, size: float = _SIZE,
          align: str = "right", bold: bool = False, extra: str = "") -> str:
    """One RTL text line between ``left`` and ``right`` (pt) sitting on ``base``."""
    top = base - (_ASC - _BASELINE_FIX) * size
    weight = 700 if bold else 400
    return (f'<div style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'direction:rtl; text-align:{align}; font-size:{_p(size)}px; font-weight:{weight}; '
            f'line-height:{_p((_ASC + _DESC) * size)}px; white-space:nowrap; overflow:visible; {extra}">'
            f"{body}</div>")


# Arial (regular) advances in ems, from the font's own hmtx: ASCII 0x20–0x7E, and
# every Arabic letter's isolated / final / initial / medial presentation form, so a
# word's width is summed shape by shape the way the browser will draw it.
_ASCII_EM = tuple(float(v) for v in (
    "0.278,0.278,0.355,0.556,0.556,0.889,0.667,0.191,0.333,0.333,0.389,0.584,0.278,0.333,0.278,0.278,"
    "0.556,0.556,0.556,0.556,0.556,0.556,0.556,0.556,0.556,0.556,0.278,0.278,0.584,0.584,0.584,0.556,"
    "1.015,0.667,0.667,0.722,0.722,0.667,0.611,0.778,0.722,0.278,0.500,0.667,0.556,0.833,0.722,0.778,"
    "0.667,0.778,0.722,0.667,0.611,0.722,0.667,0.944,0.667,0.667,0.611,0.278,0.278,0.278,0.469,0.556,"
    "0.333,0.556,0.556,0.500,0.556,0.556,0.278,0.556,0.556,0.222,0.222,0.500,0.222,0.833,0.556,0.556,"
    "0.556,0.556,0.333,0.500,0.278,0.556,0.500,0.722,0.500,0.500,0.500,0.334,0.260,0.334,0.584").split(","))
_AR_EM = {   # isolated, final, initial, medial
    "ء": (0.413, 0.413, 0.413, 0.413), "آ": (0.207, 0.229, 0.207, 0.229), "أ": (0.207, 0.229, 0.207, 0.229),
    "ؤ": (0.432, 0.432, 0.432, 0.432), "إ": (0.207, 0.229, 0.207, 0.229), "ئ": (0.638, 0.588, 0.244, 0.244),
    "ا": (0.207, 0.229, 0.207, 0.229), "ب": (0.713, 0.713, 0.244, 0.244), "ة": (0.282, 0.375, 0.282, 0.375),
    "ت": (0.713, 0.713, 0.244, 0.244), "ث": (0.713, 0.713, 0.244, 0.244), "ج": (0.563, 0.526, 0.53, 0.53),
    "ح": (0.563, 0.526, 0.53, 0.53), "خ": (0.563, 0.526, 0.53, 0.53), "د": (0.337, 0.337, 0.337, 0.337),
    "ذ": (0.337, 0.337, 0.337, 0.337), "ر": (0.489, 0.489, 0.489, 0.489), "ز": (0.489, 0.489, 0.489, 0.489),
    "س": (0.821, 0.821, 0.531, 0.531), "ش": (0.821, 0.821, 0.531, 0.531), "ص": (1.098, 1.098, 0.846, 0.846),
    "ض": (1.098, 1.098, 0.846, 0.846), "ط": (0.582, 0.582, 0.582, 0.582), "ظ": (0.582, 0.582, 0.582, 0.582),
    "ع": (0.544, 0.45, 0.526, 0.394), "غ": (0.544, 0.45, 0.526, 0.394), "ـ": (0.207, 0.207, 0.207, 0.207),
    "ف": (0.789, 0.789, 0.268, 0.263), "ق": (0.582, 0.582, 0.268, 0.263), "ك": (0.601, 0.601, 0.394, 0.394),
    "ل": (0.506, 0.506, 0.207, 0.207), "م": (0.338, 0.338, 0.394, 0.394), "ن": (0.526, 0.526, 0.244, 0.244),
    "ه": (0.282, 0.375, 0.45, 0.394), "و": (0.432, 0.432, 0.432, 0.432), "ى": (0.638, 0.588, 0.244, 0.244),
    "ي": (0.638, 0.588, 0.244, 0.244),
}
_LAM_ALEF_EM = (0.544, 0.601)      # «لا» (and its hamza/madda forms): isolated, final
_BOLD_FACTOR = 1.04                # Arial Bold letters run ~4 % wider (measured on the source)
_BOLD_TATWEEL_EM = 0.198           # … but its tatweel is narrower


def _em(text: str, *, bold: bool = False) -> float:
    """The Arial width of ``text`` in ems, shaped letter by letter (joining forms,
    lam-alef), harakat zero; unknown characters count as a wide 0.6 em."""
    tatweels = text.count(_TATWEEL)
    if bold:                       # bold tatweels are summed apart (narrower than bold letters)
        text = text.replace(_TATWEEL, "")
    total, i, n = 0.0, 0, len(text)
    while i < n:
        ch = text[i]
        if ch in _AR_EM:
            joins_prev = i > 0 and text[i - 1] in _DUAL and ch in _JOINING
            if ch == "ل" and i + 1 < n and text[i + 1] in _ALEF:
                total += _LAM_ALEF_EM[1 if joins_prev else 0]
                i += 2
                continue
            joins_next = ch in _DUAL and i + 1 < n and text[i + 1] in _JOINING
            form = (3 if joins_next else 1) if joins_prev else (2 if joins_next else 0)
            total += _AR_EM[ch][form]
        elif " " <= ch <= "~":
            total += _ASCII_EM[ord(ch) - 0x20]
        elif "ً" <= ch <= "ْ" or ch in "‌‍‎‏":
            pass
        elif "٠" <= ch <= "٩":
            total += 0.526
        else:
            total += 0.6
        i += 1
    return total * _BOLD_FACTOR + tatweels * _BOLD_TATWEEL_EM if bold else total


def _fit(text: str, width: float, size: float = _SIZE, floor: float = 7.0, *, bold: bool = False) -> float:
    """The font size (pt) that keeps ``text`` on one line within ``width`` pt."""
    need = _em(text, bold=bold) * size
    return size if need <= width else max(floor, size * width / need)


def _box(x0: float, y0: float, x1: float, y1: float, *, fill: str = "", border: str = "") -> str:
    style = f"background:{fill};" if fill else ""
    if border:
        style += f"box-sizing:border-box; border:{border};"
    return (f'<div style="position:absolute; left:{_x(x0)}px; top:{_p(y0)}px; '
            f'width:{_p(x1 - x0)}px; height:{_p(y1 - y0)}px; {style}"></div>')


def _hrule(x0: float, x1: float, y: float) -> str:
    """A thick rule whose source cluster starts at ``y``."""
    return _box(x0 - _RULE_OFF, y - _RULE_OFF, x1 + _RULE_OFF, y - _RULE_OFF + _THICK, fill=_INK)


def _vrule(x: float, y0: float, y1: float) -> str:
    """A thick rule whose source cluster starts at ``x``."""
    return _box(x - _RULE_OFF, y0 - _RULE_OFF, x - _RULE_OFF + _THICK, y1 + _RULE_OFF, fill=_INK)


def _framed(x0: float, y0: float, x1: float, y1: float) -> str:
    """A box ruled the source's way: thick rules starting at ``x0 / x1`` and ``y0 / y1``."""
    return (_hrule(x0, x1 + _THICK, y0) + _hrule(x0, x1 + _THICK, y1)
            + _vrule(x0, y0, y1 + _THICK) + _vrule(x1, y0, y1 + _THICK))


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
_QR_FILL = 294 / 318              # the source QR image: modules span 12…306 of 318 px


def _qr_modules(payload: str) -> int:
    """The module count of the code :func:`qr_vector_data_uri` draws (its own
    settings: level L, 4-module border), or 0 when it cannot be built."""
    try:
        import qrcode

        qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_L,
                           box_size=1, border=0)
        qr.add_data(payload)
        qr.make(fit=True)
        return qr.modules_count
    except Exception:  # noqa: BLE001 - no qrcode lib: keep the plain image
        return 0


def _qr_html(payload: Any) -> str:
    """The QR in the source's box, its modules as large as the source's: the 4-module
    quiet zone is trimmed to the source's margin (the frame keeps clear space round it)."""
    uri = qr_vector_data_uri(payload)
    if not uri:
        return ""
    modules = _qr_modules(str(payload)) if payload else 0
    scale = (modules + 8) / modules * _QR_FILL if modules else 1.0
    img = round(QR_PX * scale, 3)
    shift = round((QR_PX - img) / 2, 3)
    return (f'<div style="position:absolute; left:{_x(_QR_L)}px; top:{_p(_QR_T)}px; width:{QR_PX}px; '
            f'height:{QR_PX}px; overflow:hidden; background:#fff;"><img src="{uri}" alt="QR" '
            f'style="position:absolute; left:{shift}px; top:{shift}px; width:{img}px; height:{img}px; '
            f'display:block;"></div>')


def _header_html(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    customer = data.get("customer") or {}
    x0, y0, x1, y1 = _FRAME
    out = [f'<div style="position:absolute; box-sizing:border-box; left:{_x(x0 - _HAIR / 2)}px; '
           f'top:{_p(y0 - _HAIR / 2)}px; width:{_p(x1 - x0 + _HAIR)}px; height:{_p(y1 - y0 + _HAIR)}px; '
           f'border:{_p(_HAIR)}px solid {_INK}; border-radius:{_p(6.0 + _HAIR / 2)}px;"></div>']

    out.append(_qr_html(data.get("qr_payload")))
    logo = company_logo_data_uri(seller)
    if logo:
        left, top, width, height = _LOGO
        out.append(f'<img src="{logo}" alt="" style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; '
                   f'width:{_p(width)}px; height:{_p(height)}px; object-fit:contain; display:block;">')

    # Seller: name (bold), address, CR — right-aligned under the frame's right side.
    name = _one_line(seller.get("name"))
    if name:
        stretched = _kashida(name, _K_SELLER)
        size = _fit(stretched, _SELLER_R - 331.5, _NAME_SIZE, 8.0, bold=True)     # up to the logo
        out.append(_line(200.0, _SELLER_R, 30.12, f"<bdi>{_esc(stretched)}</bdi>", size=size, bold=True))
    address = _one_line(seller.get("address"))
    if address:
        stretched = _kashida(address, _K_ADDRESS)
        out.append(_line(200.0, _SELLER_R, 49.56, f"<bdi>{_esc(stretched)}</bdi>",
                         size=_fit(stretched, _SELLER_R - 334.0)))
    cr = seller.get("cr")
    if cr:
        out.append(_line(300.0, 555.79, 70.92, f"س ت : {_ltr(cr)}"))

    # Title.
    out.append(_line(199.1, 399.1, 162.96, _esc(_kashida("فاتورة ضريبية", _K_TITLE)), align="center",
                     bold=True))

    # Info, right half: captions right-aligned over their rules, values left of them.
    right_rows = (
        ("الفرع", 501.6, 572.52, 153.96, 149.04),
        ("التاريخ ميلادي", 499.2, 570.0, 175.2, 170.28),
        ("التاريخ هجري", 499.2, 570.0, 196.56, 191.52),
        ("اسم العميل", 499.08, 570.0, 217.68, 212.76),
        ("عنوان العميل", 499.08, 570.0, 238.92, 233.88),
    )
    for caption, r0, r1, rule_y, base in right_rows:
        out.append(_hrule(r0, r1, rule_y))
        out.append(_line(r0, r1 - 1.55, base, caption))
    out.append(_line(230.0, 492.24, 148.8, _esc(_kashida("المركز الرئيسي", _K_BRANCH))))
    issued = data.get("issue_datetime")
    out.append(_line(425.28, 495.0, 170.04, _ltr(_gregorian(issued)), align="left"))
    out.append(_line(425.28, 495.0, 191.4, _hijri(issued), align="left"))
    cname = _one_line(customer.get("name"))
    if cname:
        stretched = _kashida(cname, _K_CUSTOMER)
        out.append(_line(222.0, 492.08, 212.64, f"<bdi>{_esc(stretched)}</bdi>",
                         size=_fit(stretched, 492.08 - 222.0)))
    caddress = _one_line(customer.get("address")) or ", ,"
    size = _fit(caddress, 492.07 - 222.0)
    if size >= _ADDRESS_MIN:
        out.append(_line(222.0, 492.07, 233.88, f"<bdi>{_esc(caddress)}</bdi>", size=size))
    else:
        # A long national address wraps to a second line (room is left above the
        # column heads) rather than shrinking to an unreadable size.
        size = max(_ADDRESS_MIN, _fit(caddress, 2 * (492.07 - 222.0) * 0.92))
        out.append(_line(222.0, 492.07, 233.88, f"<bdi>{_esc(caddress)}</bdi>", size=size,
                         extra=f"white-space:normal; line-height:{_p(size * 1.12)}px;"))

    # Info, left half: captions left-aligned over their rules, values at the margin.
    left_rows = (
        ("الرقم الضريبي", 133.08, 218.16, 153.96, 148.8),
        ("رقم الفاتورة", 130.56, 215.64, 175.2, 170.28),
        ("طريقة الدفع", 130.56, 215.64, 196.56, 191.52),
        ("الرقم الضريبي للعميل", 133.08, 218.16, 217.68, 212.64),
        ("جوال العميل", 133.08, 218.16, 238.92, 234.0),
    )
    for caption, r0, r1, rule_y, base in left_rows:
        out.append(_hrule(r0, r1, rule_y))
        out.append(_line(r0 + 1.56, r1, base, caption, align="left"))
    values = (
        (148.8, _ltr(seller.get("vat"))),
        (170.04, _ltr(data.get("invoice_number"))),
        (191.4, _esc(_kashida(_payment(data), _K_PAYMENT))),
        (212.64, _ltr(customer.get("vat"))),
        (234.0, _ltr(customer.get("phone"))),
    )
    for base, body in values:
        out.append(_line(21.36, 129.0, base, body, align="left"))

    # Column heads: grey cells, thick rules, captions as the source places them.
    edges = _COL_EDGES
    for a, b in zip(edges, edges[1:]):
        out.append(_box(a, _HEAD_TOP, b, _HEAD_BOT, fill=_HEAD_FILL))
    for y in _HEAD_RULES:
        out.append(_hrule(18.6, edges[-1] + _THICK, y))
    out.append(_vrule(18.6, _HEAD_RULES[0], _HEAD_RULES[1] + _THICK - 2 * _RULE_OFF))   # left edge
    for edge in edges[1:-1]:
        out.append(_vrule(edge - 0.72, _HEAD_RULES[0], _HEAD_RULES[1] + _THICK - 2 * _RULE_OFF))
    out.append(_vrule(edges[-1] - 0.12, _HEAD_RULES[0], _HEAD_RULES[1] + _THICK - 2 * _RULE_OFF))
    heads = (
        (20.76, ("رقم الصنف",)), (70.44, ("وصف الصنف",)), (261.72, ("الوحدة",)),
        (304.32, ("الكمية",)), (346.8, ("السعر",)), (396.36, ("م.الخصم",)),
        (431.88, ("معدل", "الضريبة")), (467.28, ("إجمالي", "الضريبة")),
    )
    for left, lines in heads:
        for k, text in enumerate(lines):
            out.append(_line(left, left + 120, 265.2 + 10.8 * k, text, align="left"))
    out.append(_line(480.0, 570.65, 265.2, "+ إجمالي السعر"))   # «+» prints on the right
    out.append(_line(480.0, 570.65, 276.0, "الضريبة"))
    return "".join(out)


def _name_lines(line: dict[str, Any]) -> list[str]:
    name = " ".join(str(line.get("name") or "").split())
    lines = [_kashida(name, _K_ITEM)]
    desc = " ".join(str(line.get("print_description") or "").split())
    if desc:
        lines.append(_kashida(desc, _K_ITEM))
    return lines


def _wrap_count(text: str, width: float, size: float = _SIZE) -> int:
    """How many lines ``text`` takes in ``width`` pt: a greedy word wrap on Arial's
    own advances (a hair generous), breaking an over-long word anywhere."""
    words = text.split()
    if not words:
        return 1
    space = _ASCII_EM[0] * size
    lines, used = 1, 0.0
    for word in words:
        w = _em(word) * size * 1.03
        if used and used + space + w > width:
            lines, used = lines + 1, 0.0
        while w > width:
            lines, w = lines + 1, w - width
        used = used + space + w if used else w
    return lines


def _row_h(line: dict[str, Any]) -> float:
    """Row height in pt: the source's 14.4 for one line, 24.6 for two, then a line
    pitch (11.76) for each further line a long name wraps to."""
    count = max(1, sum(_wrap_count(text, _NAME_W) for text in _name_lines(line)))
    return max(_ROW + _ROW_EXTRA * (count - 1), _ROW_BASE + _ROW_LH * (count - 1) + 3.0)


def _row_html(line: dict[str, Any], top: float, height: float, show_unit: bool) -> str:
    def cell(left: float, right: float, body: str, align: str = "left") -> str:
        return _line(left, right, top + _ROW_BASE, body, align=align)

    name_html = "<br>".join(f"<bdi>{_esc(t)}</bdi>" for t in _name_lines(line))
    out = [
        cell(21.36, 68.0, _ltr(line.get("code"))),
        f'<div style="position:absolute; left:{_x(70.92)}px; top:{_p(top + _ROW_BASE - (_ASC - _BASELINE_FIX) * _SIZE)}px; '
        f'width:{_p(_NAME_W)}px; direction:rtl; text-align:left; font-size:{_p(_SIZE)}px; '
        f'line-height:{_p(_ROW_LH)}px; white-space:normal; overflow-wrap:anywhere;">{name_html}</div>',
        cell(262.2, 302.0, _esc(_kashida(line.get("unit"), _K_UNIT)) if show_unit else ""),
        cell(304.8, 345.0, _ltr(_qty(line.get("qty")))),
        cell(347.4, 394.5, _ltr(_money(line.get("price")))),
        cell(396.96, 430.0, "0"),
        cell(432.36, 465.5, _ltr(_rate(line))),
        cell(467.74, 508.0, _ltr(_money(line.get("vat_amount")))),
        cell(508.6, 570.14, _ltr(_money(line.get("total"))), align="right"),
        # The source's own marks: a short thick bar right of the total, a hairline under the row.
        _vrule(572.16 - 0.12, top + 0.36, top + 13.32),
        _box(_ROW_L, top + height - _ROW_HAIR / 2, _ROW_R, top + height + _ROW_HAIR / 2, fill=_INK),
    ]
    return "".join(out)


def _stamp_html(data: dict[str, Any]) -> str:
    stamp = company_stamp_data_uri(data.get("seller") or {}) if data.get("show_stamp") else ""
    if not stamp:
        return ""
    left, top, width, height = _STAMP
    return (f'<div data-company-stamp="1" style="position:absolute; left:{_x(left)}px; top:{_p(top)}px; '
            f'width:{_p(width)}px; height:{_p(height)}px;"><img src="{stamp}" alt="stamp" '
            f'style="width:100%; height:100%; object-fit:contain; display:block; filter:{_STAMP_FILTER};"></div>')


def _totals_html(data: dict[str, Any], lines: list[dict[str, Any]]) -> str:
    totals = data.get("totals") or {}
    total = totals.get("total", 0)
    rows = (
        ("إجمالي الفاتورة", _money(totals.get("subtotal", 0))),
        ("مبلغ الخصم", _general(totals.get("discount", 0))),
        ("القيمة المضافة", _general(totals.get("vat", 0))),
        ("صافي الفاتورة", _general(total)),
        ("المبلغ المدفوع", _general(total if (_is_cash(data) or _is_paid(data)) else 0)),
    )
    out = []
    for (top, bottom), base, (caption, value) in zip(_TOT_BOXES, _TOT_BASES, rows):
        out.append(_framed(_TOT_L, top, _TOT_R, bottom))
        out.append(_line(_TOT_L, 570.97, base, caption))
        out.append(_line(380.0, _TOT_VAL_R, base, _ltr(value)))

    count = _general(sum((_dec(ln.get("qty")) for ln in lines), Decimal(0)))
    out.append(_line(186.96, 232.0, 583.8, "عدد الاصناف", align="left"))
    out.append(_line(235.0, 257.52, 583.8, _ltr(count)))

    out.append(_framed(493.92, _WORDS_BOX[0], _TOT_R, _WORDS_BOX[1]))
    out.append(_line(493.92, 571.09, 661.92, "المبلغ كتابة"))
    words = _kashida(_words(total), _K_WORDS)
    # The source's own double spaces: after a hundreds word before «و», and before «هلله».
    spaced = _esc(words).replace(" هل", "&nbsp; هل")
    for hundreds in ("ئة", "ئتان", "ئتين"):
        spaced = spaced.replace(f"{hundreds} و ", f"{hundreds}&nbsp; و ")
    out.append(_line(19.32, 485.16, 661.68, spaced, size=_fit(words, 485.16 - 19.32)))
    out.append(_hrule(19.32, 487.08, _WORDS_BOX[1]))

    out.append(_framed(493.92, _NOTES_BOX[0], _TOT_R, _NOTES_BOX[1]))
    out.append(_line(493.92, 571.08, 683.16, "ملاحظات"))
    out.append(_stamp_html(data))
    return "".join(out)


def _page_html(index: int, count: int) -> str:
    word = _kashida("صفحة", _K_PAGE)
    return _line(21.36, 200.0, _PAGE_BASE, f"{word}&nbsp; {index} من {count}", align="left")


def build_invoice_html_v42(data: dict[str, Any]) -> str:
    """Build «الجهني» from the shared invoice data dict."""
    lines = with_print_descriptions(data)
    show_unit = data.get("show_unit", True) is not False
    header = _header_html(data)
    pages = paginate(lines, _row_h, budget=_PAGE_ROWS_BOT - _ROWS_TOP,
                     budget_last=_LAST_ROWS_BOT - _ROWS_TOP)
    count = len(pages)
    sheets = []
    for index, page_lines in enumerate(pages, start=1):
        last = index == count
        top, rows = _ROWS_TOP, []
        for ln in page_lines:
            height = _row_h(ln)
            rows.append(_row_html(ln, top, height, show_unit))
            top += height
        sheets.append(f"""
<div data-sheet class="sheet" style="{sheet_style(last=last)}">
{header}
{"".join(rows)}
{_totals_html(data, lines) if last else ""}
{_page_html(index, count)}
</div>""")

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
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
{_HIJRI_SCRIPT}
</body>
</html>"""


__all__ = ["build_invoice_html_v42", "QR_PX"]
