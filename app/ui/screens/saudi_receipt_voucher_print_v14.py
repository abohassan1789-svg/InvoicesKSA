"""«سند الذهب» — a receipt voucher drawn exactly like the gold invoice «نموذج
الذهب» (:mod:`saudi_invoice_print_v40`), approved by the user from a preview on
2026-10-30.

Same letterhead (seller Arabic/English name, address, CR, mobile, VAT, logo),
title boxes («سند قبض» over the receipt type), customer grid («استلمنا من») and
date grid («رقم السند»), then ONE table with the columns of the user's sheet —
تاريخ السند · رقم السند · نوع القبض · الكمية · البيان — a «إجمالى الكمية
المستلمة» box, the per-karat «الملخص» and two signature lines («المستلم» /
«المسلم»). No QR (a voucher carries none). The stamp prints when the seller has
one, like every voucher layout.

A gold receipt is a quantity of gold, not money, so the voucher reads three
optional keys on top of the usual voucher dict:

* ``quantity`` — the weight received (falls back to ``amount``);
* ``receipt_type`` — e.g. «ذهب كسر عيار 21» (falls back to the payment type);
* ``karat`` — «21K» etc. for the summary (falls back to the «عيار NN» in
  ``receipt_type``).

The design is the invoice's Letter geometry (816 px) scaled onto the voucher's A4
sheet (794 px), since vouchers print A4.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from app.ui.screens import saudi_invoice_print_v40 as g
from app.ui.screens.saudi_invoice_print import _STAMP_FILTER, company_logo_data_uri, company_stamp_data_uri

_A4_W, _A4_H = 794, 1123
_K = _A4_W / g._SHEET_W          # Letter design → A4 width

# Items table: physical left → right, widths in pt (sum = the invoice table's 548.7).
_COLS = (
    ("desc", "البيان", "Description", 178.0),
    ("qty", "الكمية", "Quantity", 72.0),
    ("type", "نوع القبض", "Receipt Type", 118.0),
    ("no", "رقم السند", "Voucher No", 72.0),
    ("date", "تاريخ السند", "Date", 80.0),
    ("sn", "#", "", 28.7),
)
_QTY_BOX_L = g._TOT_X[1] - 33.5   # the total-quantity box spans the invoice's riyal + figure cells
_SUM_CAP_DT = 45.0                # «الملخص» caption, below the total box top
_SUM_TOP_DT = 64.0                # karat grid top, below the total box top
_SIGNS = ((420.0, "المستلم", "Receiver"), (60.0, "المسلم", "Deliverer"))
_SIGN_DT, _SIGN_W, _SIGN_LINE_DT = 70.0, 130.0, 110.0
_STAMP = (300.0, 4.0, 160.0, 78.0)    # left, top below the total box top, width, height


def _quantity(data: dict[str, Any]) -> Decimal:
    raw = data.get("quantity")
    if raw in (None, ""):
        raw = data.get("amount")
    try:
        return Decimal(str(raw if raw not in (None, "") else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _receipt_type(data: dict[str, Any]) -> str:
    return str(data.get("receipt_type") or data.get("payment_type") or "نقدي").strip()


def _karat(data: dict[str, Any]) -> str:
    karat = g._karat(data.get("karat"))
    if karat:
        return karat
    match = re.search(r"عيار\s*(\d{2})", _receipt_type(data))
    return f"{match.group(1)}K" if match else ""


def _header(data: dict[str, Any]) -> str:
    seller = data.get("seller") or {}
    out = []
    logo = company_logo_data_uri(seller)
    if logo:
        ll, lt, lr, lb = g._LOGO
        out.append(g._box(ll, lt, lr - ll, lb - lt,
                          f'<img src="{logo}" alt="logo" style="width:100%; height:100%; object-fit:contain; '
                          'display:block;">'))

    # English column (left) and Arabic column (right) — the invoice's own lines.
    name_en = str(seller.get("name_en") or seller.get("name") or "")
    cr, vat, phone = (g._esc(seller.get(k)) for k in ("cr", "vat", "phone"))
    out.append(g._text(27.7, 32.8, g._EN_R - 27.7, g._fit(name_en, g._EN_R - 27.7, 11.98), g._esc(name_en)))
    out.append(g._flow(g._EN_L, 55.7, g._EN_R - g._EN_L, 10.97,
                       g._one_line(seller.get("address_en") or seller.get("address")), rtl=False, align="left"))
    out.append(g._text(27.5, 79.4, 50.0, 11.98, "C.R"))
    out.append(g._text(g._EN_VAL_L, 80.8, 126.0, 10.97, cr))
    out.append(g._text(27.5, 96.1, 50.0, 11.98, "Mobile"))
    out.append(g._text(g._EN_VAL_L, 97.6, 126.0, 10.97, phone))
    out.append(g._text(29.0, 113.1, 50.0, 11.98, "VAT NO"))
    out.append(g._text(g._EN_VAL_L, 113.1, 126.0, 10.97, vat))
    name_ar = str(seller.get("name") or "")
    out.append(g._rtext(g._AR_R, 32.8, g._AR_NAME_W, g._fit(name_ar, g._AR_NAME_W, 11.98), g._esc(name_ar)))
    out.append(g._flow(g._AR_R - g._AR_NAME_W, 55.7, g._AR_NAME_W - 0.6, 10.97, g._one_line(seller.get("address")),
                       rtl=True, align="right"))
    out.append(g._rtext(580.9, 79.4, 60.0, 11.98, "سجل تجارى"))
    out.append(g._rtext(g._AR_VAL_R, 80.8, 95.0, 10.97, f'<bdi dir="ltr">{cr}</bdi>'))
    out.append(g._rtext(580.9, 96.1, 40.0, 11.98, "جوال"))
    out.append(g._rtext(g._AR_VAL_R, 97.6, 95.0, 10.97, f'<bdi dir="ltr">{phone}</bdi>' if phone else ""))
    out.append(g._rtext(581.1, 113.1, 64.0, 11.98, "الرقم الضريبى"))
    out.append(g._rtext(g._AR_VAL_R, 114.6, 95.0, 10.97, f'<bdi dir="ltr">{vat}</bdi>'))

    # «سند قبض» over the receipt type.
    for (l, t, r, b), body, top in ((g._TITLE_BOX, "سند قبض", 171.4),
                                    (g._PAY_BOX, g._esc(_receipt_type(data)), 197.2)):
        out.append(g._frame(l, t, r, b, g._SHADE))
        out.append(g._ctext(l, r, top, 13.97, body, rtl=True))

    # «استلمنا من»: the payer.
    vx0, vx1, vx2 = g._CUST_X
    for top, bottom in g._CUST_ROWS:
        out.append(g._frame(vx0, top, vx1 + g._RULE, bottom))
        out.append(g._frame(vx1, top, vx2, bottom, g._SHADE))
    out.append(g._rtext(581.6, 239.0, 70.0, 9.0, "استلمنا من"))
    out.append(g._text(512.0, 249.8, 69.4, 9.0, "Received From", align="right"))
    out.append(g._rtext(581.6, 267.7, 70.0, 9.0, "العنوان"))
    out.append(g._rtext(581.6, 288.0, 70.0, 9.0, "الرقم الضريبى"))
    vw = vx1 - vx0 - 6.0
    out.append(g._flow(vx0 + 3.0, 240.5, vw, 9.99, str(data.get("received_from") or ""), rtl=True, align="center"))
    address = g._one_line(data.get("received_from_address"))
    out.append(g._ctext(vx0 + 3.0, vx1 - 3.0, 268.6, g._fit(address, vw, 9.99), f"<bdi>{g._esc(address)}</bdi>",
                        rtl=True))
    out.append(g._ctext(vx0 + 3.0, vx1 - 3.0, 288.0, 9.99, g._esc(data.get("received_from_vat"))))

    # Date grid: Date · Time · Voucher N#.
    mx0, mx1, mx2, mx3 = g._META_X
    issued = data.get("issue_date")
    rows = (("Date", "التاريخ", g._esc(g._date(issued)), 260.6),
            ("Time", "الوقت", g._esc(g._time(issued)), 280.6),
            ("Voucher N#", "رقم السند", f'<bdi dir="ltr">{g._esc(data.get("number"))}</bdi>', 296.5))
    for (top, bottom), (en, ar, value, text_top) in zip(g._META_ROWS, rows):
        out.append(g._frame(mx0, top, mx1 + g._RULE, bottom, g._SHADE))
        out.append(g._frame(mx1, top, mx2 + g._RULE, bottom))
        out.append(g._frame(mx2, top, mx3, bottom, g._SHADE))
        out.append(g._text(49.7, text_top, 70.0, 9.0, en))
        out.append(g._ctext(mx1, mx2 + g._RULE, text_top, 9.99, value))
        out.append(g._text(201.3, text_top, 42.0, 9.0, ar, rtl=True, align="left"))
    return "".join(out)


def _band(data: dict[str, Any], qty: Decimal, foot: float) -> str:
    """Total quantity · «الملخص» per karat · signatures · stamp; ``foot`` = table foot, pt."""
    top = foot + g._TOT_GAP
    _x0, _x1, x2, x3 = g._TOT_X
    out = [g._frame(_QTY_BOX_L, top, x2 + g._RULE, top + g._TOT_ROW + g._RULE),
           g._frame(x2, top, x3, top + g._TOT_ROW + g._RULE, g._SHADE),
           g._ctext(_QTY_BOX_L, x2 + g._RULE, top + g._TOT_AMT_TOP, g._TOT_AMT_FONT, g._measure(qty)),
           g._ctext(x2, x3, top + g._TOT_CAP_TOP, g._TOT_CAP_FONT, "إجمالى الكمية المستلمة", rtl=True)]

    karat = _karat(data)
    out.append(g._text(34.7, top + _SUM_CAP_DT, 200.0, 11.0, "Summary TransctionS / الملخص"))
    st = top + _SUM_TOP_DT
    for i, k in enumerate(g._KARATS):
        l, r = g._SUM_X[i], g._SUM_X[i + 1]
        out.append(g._box(l, st, r - l, g._SUM_HEAD_H + g._RULE, "",
                          f"box-sizing:border-box; border:{g._p(g._RULE)}px solid {g._GRID}; background:{g._SHADE};"))
        out.append(g._box(l, st + g._SUM_HEAD_H, r - l, g._SUM_ROW_H + g._RULE, "",
                          f"box-sizing:border-box; border:{g._p(g._RULE)}px solid {g._GRID}; background:#ffffff;"))
        out.append(g._ctext(l, r, st + 1.6, 11.0, k))
        if k == karat and qty:
            out.append(g._ctext(l, r, st + 18.7, 12.01, g._plain(qty)))

    for left, ar, en in _SIGNS:
        out.append(g._ctext(left, left + _SIGN_W, st + _SIGN_DT, 11.0, f"{ar} / {en}", rtl=True))
        out.append(g._box(left + 5.0, st + _SIGN_LINE_DT, _SIGN_W - 10.0, 0.8, "", f"background:{g._INK};"))

    stamp = company_stamp_data_uri(data.get("seller") or {})
    if stamp:
        sl, sdt, sw, sh = _STAMP
        out.append(g._box(sl, top + sdt, sw, sh,
                          f'<img src="{stamp}" alt="stamp" style="width:100%; height:100%; object-fit:contain; '
                          f'display:block; filter:{_STAMP_FILTER};">')
                   .replace("<div ", '<div data-company-stamp="1" ', 1))
    return "".join(out)


def build_receipt_voucher_html_v14(data: dict[str, Any]) -> str:
    """Build «سند الذهب» from the shared receipt-voucher data dict."""
    qty = _quantity(data)
    head = "<tr>" + "".join(
        f'<th><div class="ar">{ar}</div><div class="en">{en}</div></th>' if k != "sn"
        else f'<th><div class="sn">{ar}</div></th>' for k, ar, en, _w in _COLS) + "</tr>"
    cells = {
        "sn": "1",
        "date": g._esc(g._date(data.get("issue_date"))),
        "no": f'<bdi dir="ltr">{g._esc(data.get("number"))}</bdi>',
        "type": g._esc(_receipt_type(data)),
        "qty": g._measure(qty),
        "desc": g._esc(g._one_line(data.get("purpose"))),
    }
    body = f'<tr style="height:{g._p(g._ROW)}px;">' + "".join(
        f'<td class="c-{k}">{cells[k]}</td>' for k, *_r in _COLS) + "</tr>"
    colgroup = "".join(f'<col style="width:{g._p(w)}px">' for *_r, w in _COLS)
    foot = g._ITEMS_TOP + g._HEAD_H - g._RULE + g._ROW
    asc = round(g._ASC_FIX * g._ROW_FONT, 2)

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body {{ margin:0; padding:0; }}
  body {{ background:#e9e9ea; font-family:{g._FONT}; font-weight:700; color:{g._INK};
         -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .a4 {{ position:relative; width:{_A4_W}px; height:{_A4_H}px; margin:24px auto; background:#ffffff;
         overflow:hidden; box-shadow:0 6px 28px rgba(0,0,0,.16); }}
  .sheet {{ position:absolute; left:0; top:0; width:{g._SHEET_W}px; height:{g._SHEET_H}px;
            transform:scale({_K:.5f}); transform-origin:0 0; }}
  .sheet div {{ font-weight:700; }}
  bdi {{ unicode-bidi:isolate; }}
  table {{ border-collapse:collapse; position:absolute; table-layout:fixed; direction:ltr; }}
  .items {{ width:{g._p(g._TABLE_R - g._COLS[0][3])}px; }}
  .items th {{ box-sizing:border-box; height:{g._p(g._HEAD_H)}px; padding:0; background:{g._HEAD_SHADE};
              border:{g._p(g._RULE)}px solid {g._INK}; color:{g._HEAD_INK}; font-size:{g._p(g._HEAD_FONT)}px;
              line-height:{g._p(g._HEAD_FONT)}px; font-weight:700; text-align:center; vertical-align:top;
              white-space:nowrap; overflow:hidden; }}
  .items th .ar {{ direction:rtl; margin-top:{g._p(g._HEAD_AR_TOP - g._ITEMS_TOP - g._RULE + g._ASC_FIX * g._HEAD_FONT)}px; }}
  .items th .en {{ margin-top:{g._p(g._HEAD_EN_TOP - g._HEAD_AR_TOP - g._HEAD_FONT)}px; }}
  .items th .sn {{ margin-top:{g._p(g._HEAD_SN_TOP - g._ITEMS_TOP - g._RULE + g._ASC_FIX * g._HEAD_FONT)}px; }}
  .items td {{ box-sizing:border-box; vertical-align:top;
              padding:{g._p(g._ROW_TOP - g._RULE - (g._ROW_LH - 1) * g._ROW_FONT / 2 + asc)}px {g._p(2)}px 0;
              border:{g._p(g._RULE)}px solid {g._INK}; font-size:{g._p(g._ROW_FONT)}px;
              line-height:{g._p(g._ROW_FONT * g._ROW_LH)}px; text-align:center; white-space:nowrap; overflow:hidden; }}
  .items td.c-desc, .items td.c-type {{ direction:rtl; }}
  @page {{ size:A4; margin:0; }}
  @media print {{
    body {{ background:#ffffff; }}
    .a4 {{ margin:0; box-shadow:none; }}
  }}
</style>
</head>
<body>
<div class="a4"><div class="sheet">
{_header(data)}
  <table class="items" style="left:{g._p(g._COLS[0][3])}px; top:{g._p(g._ITEMS_TOP)}px;">
    <colgroup>{colgroup}</colgroup>
    <thead>{head}</thead>
    <tbody>{body}</tbody>
  </table>
{_band(data, qty, foot)}
</div></div>
</body>
</html>"""


__all__ = ["build_receipt_voucher_html_v14"]
