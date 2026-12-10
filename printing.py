"""หน้าพิมพ์: ใบเสนอราคา และ Bar Cutting List (พิมพ์หรือบันทึกเป็น PDF จากเบราว์เซอร์)"""
from html import escape

from calc import SHAPES, fmt_num_fixed


def money(value):
    return f"{float(value):,.2f}"


def thai_date(iso):
    parts = (iso or "").split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 else (iso or "")


def lines(text):
    return "<br>".join(escape(line) for line in (text or "").splitlines())


def page(title, body, extra_class=""):
    return f"""<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<link rel="stylesheet" href="/static/print.css">
{"<style>@page { size: A4 landscape; margin: 8mm; }</style>" if extra_class == "bcl-page" else ""}
</head><body class="{extra_class}">
<div class="toolbar"><button onclick="window.print()">พิมพ์ / บันทึกเป็น PDF</button>
<span>ในหน้าต่างพิมพ์ เลือกปลายทาง "บันทึกเป็น PDF" เพื่อส่งไฟล์ให้ลูกค้า</span></div>
{body}
</body></html>"""


def quotation_sheet(quote, result, settings):
    """เนื้อหาใบเสนอราคา (ใช้ทั้งหน้าพิมพ์และภาพตัวอย่างในหน้ากรอกข้อมูล)"""
    company = settings["company"]
    customer = quote.get("customer") or {}
    rows = []
    for index, item in enumerate(result["items"], 1):
        rows.append(
            f"""<tr data-row="{index - 1}"><td class="c">{index}</td><td class="desc">{lines(item["desc"])}</td>
<td class="r">{money(item["qty"])}</td><td class="unit">{escape(item["unit"])}</td>
<td class="r">{money(item["price"])}</td><td class="r">{money(item["amount"])}</td></tr>"""
        )
    vat_rows = ""
    if quote.get("vat", True):
        vat_rows = f"""<tr><th>ภาษีมูลค่าเพิ่ม 7%</th><td>{money(result["vat"])} บาท</td></tr>"""
    customer_tax = (f"<div>เลขประจำตัวผู้เสียภาษี {escape(customer.get('tax_id'))}</div>"
                    if customer.get("tax_id") else "")
    return f"""
<main class="sheet">
  <div class="corner"></div>
  <header class="head">
    <div class="company">
      <div class="strong">{escape(company.get("name", ""))}</div>
      <div>{escape(company.get("address", ""))}</div>
      <div>เลขประจำตัวผู้เสียภาษี {escape(company.get("tax_id", ""))}</div>
      <div>เบอร์มือถือ {escape(company.get("phone", ""))}</div>
      <div class="label gap">ลูกค้า</div>
      <div class="strong">{escape(customer.get("name", ""))}</div>
      <div>{lines(customer.get("address", ""))}</div>
      {customer_tax}
    </div>
    <div class="meta">
      <h1>ใบเสนอราคา</h1>
      <table>
        <tr><th>เลขที่</th><td>{escape(quote.get("number", ""))}</td></tr>
        <tr><th>วันที่</th><td>{escape(thai_date(quote.get("date", "")))}</td></tr>
        <tr><th>ผู้ขาย</th><td>{escape(quote.get("seller", ""))}</td></tr>
        <tr class="sep"><th>ชื่องาน</th><td>{escape(quote.get("job", ""))}</td></tr>
      </table>
    </div>
  </header>
  <table class="items">
    <thead><tr><th class="c">#</th><th>รายละเอียด</th><th class="r" colspan="2">จำนวน</th>
    <th class="r">ราคาต่อหน่วย</th><th class="r">ยอดรวม</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
  <section class="after">
    <table class="totals">
      <tr><th>รวมเป็นเงิน</th><td>{money(result["subtotal"])} บาท</td></tr>
      {vat_rows}
      <tr><th>จำนวนเงินรวมทั้งสิ้น</th><td>{money(result["grand"])} บาท</td></tr>
    </table>
    <div class="baht">({escape(result["grand_text"])})</div>
    <div class="label gap">หมายเหตุ</div>
    <div class="notes">{lines(quote.get("notes", ""))}</div>
    <div class="signs">
      <div><div class="for">ในนาม {escape(customer.get("name", "").replace(" (สำนักงานใหญ่)", ""))}</div>
        <div class="lines"><span>ผู้สั่งซื้อสินค้า</span><span>วันที่</span></div></div>
      <div><div class="for">ในนาม {escape(company.get("name", "").replace(" (สำนักงานใหญ่)", ""))}</div>
        <div class="lines"><span>ผู้อนุมัติ</span><span>วันที่</span></div></div>
    </div>
  </section>
</main>"""


def quotation_html(quote, result, settings):
    customer = quote.get("customer") or {}
    body = quotation_sheet(quote, result, settings)
    return page(f"{quote.get('number', '')}_{customer.get('name', '')}", body, "quotation")


def diagram(item):
    """รูปแบบปลอกพร้อมตัวเลขซ้าย-ขวา วางตำแหน่งเดียวกับไฟล์ Excel"""
    shape = SHAPES.get(int(item.get("shape") or 0))
    if not shape:
        return ""
    dims = item.get("dims") or {}
    cells = []
    for key in shape["terms"]:
        side = "l" if key[0] == "C" else "r"
        cells.append(f'<span class="{side}" style="grid-row:{int(key[1]) + 1}">{fmt_num_fixed(dims.get(key))}</span>')
    return (f'<div class="diagram">{"".join(cells)}'
            f'<img src="/static/shapes/{int(item["shape"])}.png" alt=""></div>')


def bcl_html(quote, result):
    rows = []
    number = 0
    for item, calc in zip(quote.get("items") or [], result["items"]):
        if calc["kind"] != "stirrup":
            continue
        number += 1
        rows.append(
            f"""<tr><td>{number}</td><td>{escape(str(item.get("shape", "")))}</td><td>{diagram(item)}</td>
<td class="strong">{escape(item.get("steel") or "")}</td><td>{calc["length"]:.2f}</td>
<td>{calc["kg_per_m"]:.3f}</td><td>{calc["per_piece"]:.3f}</td>
<td>{calc["count"]:,.0f}</td><td>{float(item.get("sets") or 1):,.0f}</td>
<td>{calc["weight"]:,.2f}</td><td>{escape(item.get("remark") or "")}</td></tr>"""
        )
    summary = "".join(
        f"<tr><th>รวม {escape(s['steel'])}</th><td>{s['weight']:,.2f}</td></tr>" for s in result["by_steel"]
    )
    customer = (quote.get("customer") or {}).get("name", "")
    body = f"""
<main class="sheet wide">
  <table class="bcl">
    <thead>
      <tr><th colspan="11" class="title">BAR CUTTING LIST</th></tr>
      <tr class="proj"><th colspan="8">Project: <span>{escape(quote.get("job", ""))} {escape(customer)}</span></th>
        <th colspan="3">Date : {escape(thai_date(quote.get("date", "")))}</th></tr>
      <tr class="cols"><th>No.</th><th>รูปแบบ</th><th>รูปแบบ</th><th>เหล็ก</th><th>ระยะรวม<br>(เมตร)</th>
        <th>น้ำหนักเหล็ก<br>(กก./เมตร)</th><th>น้ำหนักรวมต่อ 1<br>ปลอก (กก.)</th><th>จำนวน<br>(ชิ้น)</th>
        <th>จำนวนชุด<br>(ชุด)</th><th>น้ำหนักรวม<br>(กก.)</th><th>หมายเหตุ</th></tr>
    </thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
  <table class="summary"><tr><th></th><td>กก.</td></tr>{summary}
    <tr><th>รวมทั้งหมด</th><td>{result["weight_total"]:,.2f}</td></tr></table>
</main>"""
    return page(f"BCL_{quote.get('number', '')}", body, "bcl-page")
