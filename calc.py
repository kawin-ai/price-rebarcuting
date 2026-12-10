"""สูตรคำนวณเหล็กปลอก — ย้ายมาจากไฟล์ (For sale) Bar-Cutting-List(Master).xlsx

ตำแหน่งช่องกรอกใช้ชื่อแบบเดียวกับ Excel: C0..C6 คือช่องฝั่งซ้ายของรูป (บนลงล่าง)
E0..E6 คือช่องฝั่งขวาของรูป ระยะรวม = ผลรวมของ (ตัวคูณ x ค่าที่กรอก) ตามรูปแบบ
"""
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

# น้ำหนักเหล็ก (กก./เมตร) และระยะงอ 135° (เมตร) จากชีต Data
DEFAULT_STEELS = [
    {"name": "RB6", "kg_per_m": 0.222, "hook": 0.05},
    {"name": "RB9", "kg_per_m": 0.499, "hook": 0.07},
    {"name": "RB12", "kg_per_m": 0.888, "hook": 0.10},
    {"name": "DB12", "kg_per_m": 0.888, "hook": 0.10},
    {"name": "DB16", "kg_per_m": 1.58, "hook": 0.13},
    {"name": "DB20", "kg_per_m": 2.47, "hook": 0.26},
]

# รูปแบบ -> ตัวคูณของแต่ละช่อง (ตามสูตรคอลัมน์ G ใน Excel)
SHAPES = {
    2: {"name": "เหล็กตรง", "terms": {"E2": 1}},
    3: {"name": "งอฉาก (ตัว L)", "terms": {"C3": 1, "E5": 1}},
    4: {"name": "ปลอกปิด สี่เหลี่ยมจัตุรัส", "terms": {"C3": 2, "C6": 2, "E1": 2}, "hook": "E1"},
    5: {"name": "ปลอกปิด สี่เหลี่ยมผืนผ้า", "terms": {"C3": 2, "C6": 2, "E1": 2}, "hook": "E1"},
    6: {"name": "เหล็กคอม้า", "terms": {"C4": 1, "C6": 1, "E1": 1, "E3": 1}},
    7: {"name": "ปลอกเปิดล่าง", "terms": {"C4": 2, "E1": 1, "E5": 2}},
    8: {"name": "ปลอกเปิดบน", "terms": {"C0": 2, "C5": 1, "E2": 2}},
    9: {"name": "ปลอกเปิดล่าง (กว้าง)", "terms": {"C3": 2, "E0": 1, "E6": 2}},
    10: {"name": "ปลอกเปิดบน (กว้าง)", "terms": {"C0": 2, "C6": 1, "E2": 2, "E3": 2}},
    11: {"name": "ตัว U", "terms": {"C1": 2, "C6": 1, "E1": 2, "E2": 2}},
}

VAT_RATE = Decimal("0.07")


def D(value):
    """แปลงค่าที่กรอกเป็น Decimal; ค่าว่างหรือค่าที่ไม่ใช่ตัวเลขนับเป็น 0"""
    try:
        if value is None or value == "":
            return Decimal(0)
        return Decimal(str(value))
    except Exception:
        return Decimal(0)


def q2(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fmt_num(value):
    """ตัดศูนย์ท้ายทศนิยม เช่น 0.550 -> 0.55"""
    text = format(D(value).normalize(), "f")
    return text


def calc_item(item, steels):
    """คืนผลคำนวณของ 1 รายการ (ไม่แก้ค่า item เดิม)"""
    price = D(item.get("price"))
    if item.get("kind") == "other":
        qty = D(item.get("qty"))
        amount = q2(qty * price)
        return {"kind": "other", "qty": float(qty), "unit": item.get("unit") or "",
                "price": float(price), "amount": float(amount), "desc": item.get("desc") or ""}

    shape = SHAPES.get(int(item.get("shape") or 0))
    steel = next((s for s in steels if s["name"] == item.get("steel")), None)
    dims = item.get("dims") or {}
    terms = shape["terms"] if shape else {}
    length = sum((D(dims.get(key)) * coef for key, coef in terms.items()), Decimal(0))
    kg_per_m = D(steel["kg_per_m"]) if steel else Decimal(0)
    count, count_note = count_from_span(item)
    count_auto = count is not None
    if not count_auto:
        count = D(item.get("qty"))
    pieces = count * D(item.get("sets") if item.get("sets") not in (None, "") else 1)
    per_piece = length * kg_per_m
    weight = q2(per_piece * pieces)
    amount = q2(weight * price)

    formula = " + ".join(
        (f"{coef}×" if coef != 1 else "") + fmt_num(dims.get(key)) for key, coef in terms.items()
    )
    hook_key = shape.get("hook") if shape else None
    size = "x".join(fmt_num_fixed(dims.get(key)) for key in terms if key != hook_key)
    auto_line = f"{item.get('steel') or ''} ขนาด {size} m. จำนวน {fmt_int(pieces)} ปลอก"
    return {
        "kind": "stirrup",
        "length": float(length),
        "kg_per_m": float(kg_per_m),
        "per_piece": float(per_piece),
        "pieces": float(pieces),
        "count": float(count),
        "count_auto": count_auto,
        "count_note": count_note,
        "weight": float(weight),
        "qty": float(weight),
        "unit": "กก.",
        "price": float(price),
        "amount": float(amount),
        "formula": formula,
        "auto_line": auto_line,
        "desc": ((item.get("desc") or "").rstrip() + "\n" + auto_line).strip(),
    }


def count_from_span(item):
    """จำนวนปลอกจากความยาวคานและระยะเรียง: (ความยาว ÷ ระยะเรียง ปัดขึ้น + 1) x จำนวนคาน

    คืน (None, "") ถ้าไม่ได้กรอกความยาวหรือระยะเรียง — ให้ใช้จำนวนที่กรอกเองแทน
    """
    span, spacing = D(item.get("span")), D(item.get("spacing"))
    if span <= 0 or spacing <= 0:
        return None, ""
    members = D(item.get("members")) if item.get("members") not in (None, "") else Decimal(1)
    per_member = (span / spacing).to_integral_value(rounding=ROUND_CEILING) + 1
    count = per_member * members
    note = f"{fmt_num(span)} ÷ {fmt_num(spacing)} ปัดขึ้น + 1 = {fmt_int(per_member)} ปลอก"
    if members != 1:
        note += f" × {fmt_int(members)} = {fmt_int(count)} ปลอก"
    return count, note


def fmt_num_fixed(value):
    return format(q2(D(value)), "f")


def fmt_int(value):
    value = D(value)
    if value == value.to_integral_value():
        return f"{int(value):,}"
    return f"{value:,}"


def calc_quote(quote, steels):
    results = [calc_item(item, steels) for item in quote.get("items") or []]
    subtotal = sum((Decimal(str(r["amount"])) for r in results), Decimal(0))
    vat = q2(subtotal * VAT_RATE) if quote.get("vat", True) else Decimal(0)
    grand = subtotal + vat
    by_steel = {}
    for item, r in zip(quote.get("items") or [], results):
        if r["kind"] == "stirrup":
            name = item.get("steel") or "-"
            by_steel[name] = by_steel.get(name, Decimal(0)) + Decimal(str(r["weight"]))
    return {
        "items": results,
        "subtotal": float(subtotal),
        "vat": float(vat),
        "grand": float(grand),
        "grand_text": baht_text(grand),
        "weight_total": float(sum(by_steel.values(), Decimal(0))),
        "by_steel": [{"steel": k, "weight": float(v)} for k, v in by_steel.items()],
    }


_DIGITS = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
_PLACES = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]


def _read_under_million(n):
    text = ""
    digits = str(n)
    size = len(digits)
    for i, ch in enumerate(digits):
        d = int(ch)
        place = size - i - 1
        if d == 0:
            continue
        if place == 0 and d == 1 and size > 1:
            text += "เอ็ด"
        elif place == 1 and d == 2:
            text += "ยี่สิบ"
        elif place == 1 and d == 1:
            text += "สิบ"
        else:
            text += _DIGITS[d] + _PLACES[place]
    return text


def _read_int(n):
    if n == 0:
        return "ศูนย์"
    parts = []
    while n > 0:
        parts.append(n % 1_000_000)
        n //= 1_000_000
    text = ""
    for i in range(len(parts) - 1, -1, -1):
        if parts[i]:
            chunk = _read_under_million(parts[i])
            # "หนึ่งล้านเอ็ด" ใช้เฉพาะเมื่อมีหลักที่สูงกว่า
            if i < len(parts) - 1 and parts[i] == 1:
                chunk = "เอ็ด"
            text += chunk
        if i > 0:
            text += "ล้าน"
    return text


def baht_text(amount):
    amount = q2(D(amount))
    baht = int(amount)
    satang = int((amount - baht) * 100)
    if satang == 0:
        return _read_int(baht) + "บาทถ้วน"
    return _read_int(baht) + "บาท" + _read_int(satang) + "สตางค์"
