"""«سند النخبة» — receipt-voucher layout replica (added 2026-10-26).

Copied, frame for frame, from the user's PDF
``E:\\مشكاة\\كريم\\سند قبض فاتورة رقم 0095.pdf`` (a «Microsoft: Print To PDF»
print of شركة عبير النخبة's «سند قبض»). The source is a US-Letter page whose
text was printed as outlines; every box, rule and text line below was measured
from it (PyMuPDF, in pt) and is reproduced 1:1 in CSS px (pt × 4/3). Vouchers
print on A4 (794 px wide, 22 px narrower than Letter), so the whole layout is
shifted 11 px left — it keeps the source's offset from the page centre.

Layout (top → bottom):

* a navy band (#1a1a2e) — the seller's Arabic name right / English name left,
  then three bilingual rows (س.ت / C.R · رقم الجوال / Mobile · الرقم الضريبي /
  VAT No) split by slate hairlines, then the address centred;
* «سند قبض» in a rounded outlined box, centred; a pale full-width rule;
* a #ddd-ruled table: «استلمت من :» (the payer block) · «لصالح» (the seller
  block) · the QR cell, left EMPTY — the user asked for no QR and no frame
  either, so only the cell keeps the code's space; «القيمة :» +
  the amount in words; «حرر في:» · «الرقم المرجعي:» · «طريقة الدفع :»;
  «ملاحظة :»; the «المستلم» / «المدير العام» signature lines with the company
  stamp over the manager's cell; a second pale rule below.

LIVE from ``data``: the seller (name / name_en / cr / vat / address / optional
phone, stamp), the payer (``received_from`` plus the optional
``received_from_address`` / ``received_from_vat`` / ``received_from_phone``
that the sales-invoice screen passes — lines with no value are left out), the
amount (figures + words), ``issue_date`` (+ the time when it is a datetime),
``number`` (الرقم المرجعي), ``payment_type`` and ``purpose`` (ملاحظة).

FIXED text copied from the source (no data field): the band's labels, «سند قبض»,
«استلمت من :», «لصالح», «القيمة :», «حرر في:», «الرقم المرجعي:», «طريقة الدفع :»,
«ملاحظة :», «رقم الضريبي:» (the source's own spelling in the لصالح block),
«الرقم الضريبي:» / «رقم الجوال:» in the payer block, and the «المستلم :» /
«المدير العام :» signature lines. The source has no logo, so none is printed.

Font: Readex Pro (the source's face), bundled as
``readex_pro_arabic_wght.woff`` — a weight-variable subset (SIL OFL, licence in
``READEX_PRO_LICENSE.txt``) — so the print never depends on an installed font.
"""

from __future__ import annotations

import base64
import datetime
import html
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.ui.screens.saudi_invoice_print import amount_in_words_ar, company_stamp_data_uri

_FONT_FILE = Path(__file__).resolve().parents[1] / "assets" / "saudi_invoice" / "readex_pro_arabic_wght.woff"
_FONT_URI: str | None = None

_NAVY = "#1a1a2e"        # the band and the title box
_BAND_INK = "#dbdbdb"    # the band's three bilingual rows
_BAND_RULE = "#464759"   # the hairlines between the band's rows
_GRID = "#dddddd"        # the table's borders


def _font_face_css() -> str:
    global _FONT_URI
    if _FONT_URI is None:
        try:
            _FONT_URI = "data:font/woff;base64," + base64.b64encode(_FONT_FILE.read_bytes()).decode("ascii")
        except OSError:
            _FONT_URI = ""
    if not _FONT_URI:
        return ""
    # Two faces over one file: the source's Latin letters and digits print ~9% smaller
    # than its Arabic at the same size, so the Latin range gets a size-adjust.
    def face(extra: str) -> str:
        return ("@font-face { font-family:'Readex Pro Nokhba'; font-weight:160 700; font-style:normal; "
                f"src:url({_FONT_URI}) format('woff'); {extra} }}")

    return face("") + "\n  " + face("unicode-range:U+0021-007E, U+00A1-024F, U+2010-2027; size-adjust:91%;")


def _esc(value: Any) -> str:
    return html.escape(str(value or "").strip())


def _esc_lines(value: Any) -> str:
    text = str(value or "").strip()
    return "<br>".join(html.escape(part.strip()) for part in text.splitlines() if part.strip())


def _issued(value: Any) -> str:
    """«18/08/2026 09:55 AM» — the bidi run puts AM leftmost, like the source."""
    if isinstance(value, datetime.datetime):
        return value.strftime("%d/%m/%Y %I:%M %p")
    if isinstance(value, datetime.date):
        return value.strftime("%d/%m/%Y")
    return _esc(value)


def _money(value: Any) -> str:
    try:
        amount = Decimal(str(value or 0))
    except Exception:  # noqa: BLE001 - defensive formatting
        amount = Decimal(0)
    return f"{amount:,.2f}"


def _words(amount: Any) -> str:
    """The source's wording: «ثلاثة عشر ألف ومئة وعشرة ريالات» (no فقط / لا غير)."""
    text = amount_in_words_ar(amount).strip()
    if text.startswith("فقط "):
        text = text[len("فقط "):]
    if text.endswith("لا غير"):
        text = text[: -len("لا غير")].rstrip()
    text = text.replace("ألفاً", "ألف").replace("مائة", "مئة").replace("ريالاً", "ريالات")
    return html.escape(text)


def _payment(payment_type: Any) -> str:
    text = str(payment_type or "").strip()
    if not text or "نقد" in text or "كاش" in text or text.lower() == "cash":
        return "نقدا"
    return html.escape(text)


def build_receipt_voucher_html_v13(data: dict[str, Any]) -> str:
    """Build the «سند النخبة» receipt voucher from a live voucher ``data`` dict."""
    seller = data.get("seller") or {}
    name_ar = _esc(seller.get("name"))
    name_en = _esc(seller.get("name_en"))
    cr = _esc(seller.get("cr"))
    vat = _esc(seller.get("vat"))
    phone = _esc(seller.get("phone"))
    address = _esc(" ".join(str(seller.get("address") or "").split()))
    seller_address = _esc_lines(seller.get("address"))
    stamp = company_stamp_data_uri(seller)
    stamp_html = f'<img class="stamp" src="{stamp}" alt="ختم الشركة">' if stamp else ""
    name_px = 18.1 if len(name_ar) <= 30 and len(name_en) <= 40 else 14.5

    payer_lines = [f"{_esc(data.get('received_from'))},"] if _esc(data.get("received_from")) else []
    if _esc(data.get("received_from_address")):
        payer_lines.append(_esc_lines(data.get("received_from_address")))
    if _esc(data.get("received_from_vat")):
        payer_lines.append(f"الرقم الضريبي: {_esc(data.get('received_from_vat'))}")
    if _esc(data.get("received_from_phone")):
        payer_lines.append(f"رقم الجوال: {_esc(data.get('received_from_phone'))}")
    seller_lines = [name_ar] if name_ar else []
    if seller_address:
        seller_lines.append(seller_address)
    if vat:
        seller_lines.append(f"رقم الضريبي: {vat}")

    mobile_en = (f'Mobile :&nbsp; <b>{phone}</b>' if phone
                 else '<span dir="rtl">Mobile :</span>')
    mobile_ar = f'رقم الجوال :&nbsp; <b>{phone}</b>' if phone else "رقم الجوال :"

    return f"""<!DOCTYPE html>
<html lang="ar">
<head>
<meta charset="utf-8">
<style>
  {_font_face_css()}
  html, body {{ margin:0; padding:0; background:#e9eaec; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
  .sheet {{ width:794px; min-height:1123px; position:relative; margin:0 auto; background:#fff; color:#000;
    font-family:'Readex Pro Nokhba','Readex Pro',Tahoma,sans-serif; box-sizing:border-box; padding-top:63.2px;
    box-shadow:0 1px 6px rgba(0,0,0,.12); overflow:hidden; }}
  b {{ font-weight:700; }}

  .band {{ margin-left:81.96px; width:653.76px; background:{_NAVY}; color:{_BAND_INK}; }}
  .band .row {{ position:relative; box-sizing:border-box; }}
  .band .hr {{ background:{_BAND_RULE}; }}
  .band .t {{ position:absolute; white-space:nowrap; line-height:20px; }}
  /* Flow, not absolute: a long name wraps inside its half and the row grows. */
  .band .names {{ min-height:41.6px; display:flex; direction:rtl; justify-content:space-between; gap:16px; padding:0 9.8px 4px 8.1px;
    color:#fff; font-weight:600; font-size:{name_px}px; line-height:20px; }}
  .band .names div {{ max-width:50%; overflow-wrap:anywhere; }}
  .band .kv {{ height:27.07px; font-size:14.9px; font-weight:400; }}
  .band .kv b {{ font-weight:600; }}
  .band .addr {{ min-height:27.15px; padding:3px 12px 2px; color:#fff; font-weight:600; font-size:15.6px;
    line-height:20px; text-align:center; direction:rtl; overflow-wrap:anywhere; }}

  .title {{ margin:6.0px 0 0 340.9px; width:135.8px; height:47.6px; box-sizing:border-box; border:2.08px solid {_NAVY};
    border-radius:4px; text-align:center; direction:rtl; font-size:21.5px; font-weight:600; line-height:41px; }}
  .rule {{ margin-left:51.56px; width:714.56px; height:1.12px; background:#f4f4f4; }}

  table {{ border-collapse:collapse; table-layout:fixed; margin-left:66.76px; width:684.16px; direction:rtl; }}
  td {{ border:1.12px solid {_GRID}; padding:0 9.6px 0 9.6px; vertical-align:middle; text-align:right;
    font-size:12px; font-weight:300; line-height:18.3px; overflow-wrap:anywhere; }}
  td.blk {{ vertical-align:top; padding-top:10px; padding-bottom:8px; font-weight:700; }}
  td.lbl {{ font-weight:700; }}
  td.qr {{ vertical-align:top; padding:0; position:relative; }}
  td.sig {{ vertical-align:bottom; padding-bottom:9px; text-align:center; font-size:13px; position:relative; }}
  .stamp {{ position:absolute; left:104.4px; top:6.6px; width:141px; height:144px; object-fit:contain; }}
  .ul {{ display:inline-block; height:0; border-bottom:0.64px solid #000; margin-right:4.2px; position:relative; top:1.6px; }}
  .nw {{ white-space:nowrap; }}
  @page {{ size:A4; margin:0; }}
  @media print {{
    html, body {{ background:#fff; }}
    .sheet {{ margin:0; box-shadow:none; break-inside:avoid; page-break-inside:avoid; }}
  }}
</style>
</head>
<body>
  <div class="sheet">
    <div class="band">
      <div class="row names">
        <div style="margin-top:8.5px; direction:rtl; text-align:right;">{name_ar}</div>
        <div style="margin-top:9.8px; direction:ltr; text-align:left;">{name_en}</div>
      </div>
      <div class="hr" style="height:1.07px;"></div>
      <div class="row kv">
        <div class="t" style="right:5.5px; top:4.3px; direction:rtl;">س.ت :&nbsp; <b>{cr}</b></div>
        <div class="t" style="left:5.8px; top:4.3px; direction:ltr;">C.R :&nbsp; <b>{cr}</b></div>
      </div>
      <div class="hr" style="height:1.33px;"></div>
      <div class="row kv">
        <div class="t" style="right:5.5px; top:4.3px; direction:rtl;">{mobile_ar}</div>
        <div class="t" style="left:14.5px; top:4.3px; direction:ltr;">{mobile_en}</div>
      </div>
      <div class="hr" style="height:1.07px;"></div>
      <div class="row kv" style="height:27.33px;">
        <div class="t" style="right:5.5px; top:4.3px; direction:rtl;">الرقم الضريبي :&nbsp; <b>{vat}</b></div>
        <div class="t" style="left:5.3px; top:4.3px; direction:ltr;">VAT No :&nbsp; <b>{vat}</b></div>
      </div>
      <div class="hr" style="height:1.2px;"></div>
      <div class="row addr">{address}</div>
    </div>

    <div class="title">سند قبض</div>
    <div class="rule" style="margin-top:23.3px;"></div>

    <table style="margin-top:15.04px;">
      <colgroup><col style="width:240px"><col style="width:238.72px"><col style="width:205.44px"></colgroup>
      <tr style="height:35.44px;">
        <td class="lbl">استلمت من :</td>
        <td class="lbl">لصالح</td>
        <td class="qr" rowspan="2"></td>
      </tr>
      <tr style="height:128.4px;">
        <td class="blk">{"<br>".join(payer_lines)}</td>
        <td class="blk">{"<br>".join(seller_lines)}</td>
      </tr>
      <tr style="height:35.36px;">
        <td><b>القيمة :</b> <span dir="ltr">{_money(data.get("amount"))}</span></td>
        <td colspan="2">{_words(data.get("amount"))}</td>
      </tr>
      <tr style="height:35.52px;">
        <td class="nw">حرر في: {_issued(data.get("issue_date"))}</td>
        <td class="nw">الرقم المرجعي: {_esc(data.get("number"))}</td>
        <td class="nw"><b>طريقة الدفع :</b> {_payment(data.get("payment_type"))}</td>
      </tr>
      <tr style="height:35.36px;">
        <td colspan="3"><b>ملاحظة :</b> {_esc_lines(data.get("purpose"))}</td>
      </tr>
      <tr style="height:161.92px;">
        <td class="sig">المستلم :<span class="ul" style="width:105.6px;"></span></td>
        <td class="sig" colspan="2">المدير العام :<span class="ul" style="width:146px;"></span>{stamp_html}</td>
      </tr>
    </table>
    <div class="rule" style="margin-top:65.76px;"></div>
  </div>
</body>
</html>"""


__all__ = ["build_receipt_voucher_html_v13"]
