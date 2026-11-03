"""«سند المتكاملة» — a replica of the Odoo «Payment Receipt» the user supplied
(``receipt_…_3004_21000.0.pdf``, PBNK2/2026/00134 of «Oil Integrated Industrial
Company» / شركة الزيوت المتكاملة الصناعية, 2026-11-03).

The voucher twin of «متكاملة جديد» (:mod:`saudi_invoice_print_v41`) and drawn with
the same pieces: the fixed OIIC brand (logo + English name + «Saudi Arabia») at the
top, the rule / seller VAT number / «Page 1 / 1» at the foot, and the same bundled
fonts — Lato for Latin, DejaVu Sans for Arabic (:func:`font_face_css`).

Odoo's receipt is English-only and plain: the «Payment Receipt: <number>» title,
then Payment Date · Customer · Payment Method · Payment Amount · Memo, then a
four-column table (Invoice Date · Invoice Number · Reference · Amount). Field
mapping (our vouchers have no Odoo payment method or reconciliation lines):

* «Payment Method» prints Odoo's own «Manual Payment», as the source;
* «Memo» = the voucher's ``purpose``;
* the table lists the settled invoice when the voucher has one — ``reference``
  (the sales-invoice screen passes its invoice number) on the voucher's date for the
  voucher's amount; a voucher without one leaves the table empty, as the source.

No QR (a voucher carries none). The stamp prints under the table when the seller
has one, like every voucher layout. Measured off the source with PyMuPDF (A4
points) and scaled ×794/595 onto the voucher's A4 sheet.
"""

from __future__ import annotations

import datetime
from typing import Any

from app.ui.screens.saudi_invoice_print import _STAMP_FILTER, _asset_data_uri, company_stamp_data_uri
from app.ui.screens.saudi_invoice_print_v41 import (
    _BRAND_NAME,
    _BRAND_VAT,
    _FONT,
    _INK,
    _LOGO_ASSET,
    _MUTED,
    _esc,
    _num,
    font_face_css,
)

_A4_W, _A4_H = 794, 1123
_K = _A4_W / 595.0            # source pt → sheet px

_LEFT, _RIGHT, _MID = 10.24, 584.96, 297.6
_FS, _LH = 10.24, 15.36       # body font size / line height, pt
_TITLE_FS, _TITLE_LH = 17.92, 21.5
_TITLE_TOP = 145.9           # measured against the source render (its line boxes sit ~1 pt higher)
_RULE_H = 0.64
_PAD = 5.12

# Receipt table: (head, left edge, right edge), pt — the source's four rule segments.
_COLS = (
    ("Invoice Date", 10.24, 156.8),
    ("Invoice Number", 156.8, 352.64),
    ("Reference", 352.64, 485.76),
    ("Amount", 485.76, 584.96),
)


def _p(pt: float) -> float:
    return round(pt * _K, 2)


def _text(left: float, top: float, width: float, body: str, *, size: float = _FS, color: str = _INK,
          weight: int = 400, align: str = "left") -> str:
    """One absolutely placed line box (top = the source's line-box top)."""
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(width)}px; '
            f'text-align:{align}; font-size:{_p(size)}px; line-height:{_p(_LH)}px; font-weight:{weight}; '
            f'color:{color}; white-space:nowrap;">{body}</div>')


def _rule(top: float, left: float = _LEFT, right: float = _RIGHT) -> str:
    return (f'<div style="position:absolute; left:{_p(left)}px; top:{_p(top)}px; width:{_p(right - left)}px; '
            f'height:{_p(_RULE_H)}px; background:{_INK};"></div>')


def _us_date(value: Any) -> str:
    """«10/31/2026», as Odoo prints it."""
    if isinstance(value, datetime.datetime):
        value = value.date()
    if isinstance(value, datetime.date):
        return value.strftime("%m/%d/%Y")
    text = str(value or "")[:10]
    try:
        return datetime.date.fromisoformat(text).strftime("%m/%d/%Y")
    except ValueError:
        return text


def _chrome(data: dict[str, Any]) -> str:
    """The fixed OIIC brand at the top; rule / seller VAT / page at the foot."""
    out = []
    logo = _asset_data_uri(_LOGO_ASSET)
    if logo:
        out.append(f'<img src="{logo}" alt="logo" style="position:absolute; left:{_p(_LEFT)}px; '
                   f'top:{_p(-0.45)}px; width:{_p(40.96)}px; height:{_p(40.96)}px; display:block;">')
    out.append(_text(_LEFT, 44.6, 300, _esc(_BRAND_NAME)))
    out.append(_text(_LEFT, 60.3, 300, "Saudi Arabia"))
    seller_vat = (data.get("seller") or {}).get("vat") or _BRAND_VAT
    out.append(_rule(752.0))
    out.append(_text(_LEFT, 756.4, 250, f"<bdi>{_esc(seller_vat)}</bdi>"))
    out.append(_text(_RIGHT - 250, 771.3, 250, "Page 1 / 1", color=_MUTED, align="right"))
    return "".join(out)


def _body(data: dict[str, Any]) -> str:
    """Title, the five fields and the receipt table — one flow from the title down,
    so a long customer name or memo pushes the table down instead of over it."""
    number = _esc(data.get("number"))
    customer = _esc(data.get("received_from"))
    memo = _esc(" ".join(str(data.get("purpose") or "").split()))
    amount = f"{_num(data.get('amount'))}&nbsp;SR"

    def field(label: str, value: str) -> str:
        return f'<div class="f">{label}: <bdi>{value}</bdi></div>'

    cols = "".join(f'<col style="width:{_p(r - l)}px">' for _name, l, r in _COLS)
    head = "".join('<th class="amt">' + name + "</th>" if i == 3 else f"<th>{name}</th>"
                   for i, (name, _l, _r) in enumerate(_COLS))
    reference = str(data.get("reference") or "").strip()
    row = ""
    if reference:
        row = ("<tr>"
               f"<td>{_esc(_us_date(data.get('issue_date')))}</td>"
               f'<td><bdi dir="ltr">{_esc(reference)}</bdi></td>'
               "<td></td>"
               f'<td class="amt">{amount}</td>'
               "</tr>")

    stamp = company_stamp_data_uri(data.get("seller") or {})
    stamp_html = (
        f'<div class="stamp" data-company-stamp="1"><img src="{stamp}" alt="stamp" '
        f'style="width:{_p(130)}px; height:{_p(92)}px; object-fit:contain; filter:{_STAMP_FILTER};"></div>'
        if stamp else "")

    return f"""<div class="flow" style="left:{_p(_LEFT)}px; top:{_p(_TITLE_TOP)}px; width:{_p(_RIGHT - _LEFT)}px;">
    <div class="title">Payment Receipt: <bdi dir="ltr">{number}</bdi></div>
    <div class="row">{field("Payment Date", _esc(_us_date(data.get("issue_date"))))}</div>
    <div class="row"><div class="l">{field("Customer", customer)}</div>
      <div class="r">{field("Payment Method", "Manual Payment")}</div></div>
    <div class="row"><div class="l">{field("Payment Amount", amount)}</div>
      <div class="r">{field("Memo", memo)}</div></div>
    <table class="lines"><colgroup>{cols}</colgroup><thead><tr>{head}</tr></thead><tbody>{row}</tbody></table>
    {stamp_html}
  </div>"""


def build_receipt_voucher_html_v15(data: dict[str, Any]) -> str:
    """Build «سند المتكاملة» from the shared receipt-voucher data dict."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  {font_face_css()}
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{_FONT}; color:{_INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .a4 {{ position:relative; width:{_A4_W}px; height:{_A4_H}px; margin:24px auto; background:#ffffff;
         overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  bdi {{ unicode-bidi:isolate; }}
  .flow {{ position:absolute; font-size:{_p(_FS)}px; line-height:{_p(_LH)}px; }}
  .title {{ font-size:{_p(_TITLE_FS)}px; line-height:{_p(_TITLE_LH)}px; font-weight:700; white-space:nowrap;
            margin-bottom:{_p(178.43 - 147.43 - _TITLE_LH + 0.6)}px; }}
  .row {{ display:flex; }}
  .row .l {{ width:{_p(_MID - _LEFT)}px; flex:none; min-width:0; }}
  .row .r {{ flex:1; min-width:0; }}
  .f {{ overflow-wrap:anywhere; }}
  table.lines {{ border-collapse:collapse; table-layout:fixed; width:100%;
                 margin-top:{_p(239.88 - 224.51)}px; }}
  table.lines th {{ font-weight:400; text-align:left; white-space:nowrap;
                    padding:{_p(_PAD)}px {_p(_PAD)}px {_p(265.6 - 245.0 - _LH)}px;
                    border-bottom:{_p(_RULE_H)}px solid {_INK}; }}
  table.lines th:first-child, table.lines td:first-child {{ padding-left:0; }}
  table.lines th:last-child, table.lines td:last-child {{ padding-right:0; }}
  table.lines td {{ padding:{_p(_PAD)}px; vertical-align:top; overflow-wrap:anywhere; }}
  table.lines .amt {{ text-align:right; white-space:nowrap; }}
  .stamp {{ margin-top:{_p(24)}px; text-align:center; }}
  @page {{ size:A4; margin:0; }}
  @media print {{
    body {{ background:#ffffff; }}
    .a4 {{ margin:0; box-shadow:none; }}
  }}
</style>
</head>
<body>
<div class="a4">
{_chrome(data)}
  {_body(data)}
</div>
</body>
</html>"""


__all__ = ["build_receipt_voucher_html_v15"]
