"""ทดสอบสูตรเทียบกับใบเสนอราคาตัวอย่าง QT2026110433 — รัน: python test_calc.py"""
from calc import DEFAULT_STEELS, baht_text, calc_quote

# (รูปแบบ, เหล็ก, ด้านตั้ง, ด้านนอน, จำนวน, น้ำหนักในใบเสนอราคา, ยอดเงินในใบเสนอราคา)
SAMPLE = [
    (4, "DB12", 0.55, 0.55, 635, 1353.31, 35186.06),
    (5, "DB12", 0.24, 0.55, 635, 1003.71, 26096.46),
    (5, "DB12", 0.35, 0.55, 1000, 1776.00, 46176.00),
    (5, "DB12", 0.18, 0.55, 1000, 1474.08, 38326.08),
    (5, "DB12", 0.28, 0.35, 1000, 1296.48, 33708.48),
    (5, "RB9", 0.35, 0.55, 800, 774.45, 20135.70),
    (5, "RB9", 0.18, 0.55, 800, 638.72, 16606.72),
    (5, "RB9", 0.28, 0.35, 800, 502.99, 13077.74),
    (5, "RB9", 0.35, 0.55, 800, 774.45, 20135.70),
    (5, "RB9", 0.18, 0.55, 800, 638.72, 16606.72),
    (5, "RB9", 0.14, 0.35, 800, 447.10, 11624.60),
    (4, "RB9", 0.35, 0.35, 1000, 768.46, 19979.96),
    (5, "RB9", 0.18, 0.35, 2500, 1497.00, 38922.00),
    (4, "RB9", 0.35, 0.35, 300, 230.54, 5994.04),
    (5, "RB9", 0.14, 0.35, 200, 111.78, 2906.28),
]

hooks = {s["name"]: s["hook"] for s in DEFAULT_STEELS}
items = [
    {"kind": "stirrup", "shape": shape, "steel": steel, "qty": qty, "sets": 1, "price": 26,
     "dims": {"C3": a, "C6": b, "E1": hooks[steel]}, "desc": "เหล็กปลอกคาน"}
    for shape, steel, a, b, qty, _, _ in SAMPLE
]
# รายการที่ 8 ในไฟล์ Excel ต้นฉบับไม่ได้รวมระยะงอ (ระยะรวม 1.26 ม. แทนที่จะเป็น 1.40 ม.)
# ใส่ระยะงอ 0 เพื่อให้ได้ตัวเลขเดียวกับใบเสนอราคาที่ออกไปจริง
items[7]["dims"]["E1"] = 0
result = calc_quote({"items": items, "vat": True}, DEFAULT_STEELS)

for i, (row, got) in enumerate(zip(SAMPLE, result["items"]), 1):
    assert abs(got["weight"] - row[5]) < 0.005, (i, got["weight"], row[5])
    assert abs(got["amount"] - row[6]) < 0.005, (i, got["amount"], row[6])

assert result["subtotal"] == 345482.54, result["subtotal"]
assert result["vat"] == 24183.78, result["vat"]
assert result["grand"] == 369666.32, result["grand"]
assert result["grand_text"] == "สามแสนหกหมื่นเก้าพันหกร้อยหกสิบหกบาทสามสิบสองสตางค์", result["grand_text"]
assert result["items"][0]["auto_line"] == "DB12 ขนาด 0.55x0.55 m. จำนวน 635 ปลอก"
# จำนวนปลอกจากความยาวคานและระยะเรียง
from calc import calc_item
auto = calc_item({"kind": "stirrup", "shape": 5, "steel": "RB9", "dims": {"C3": 0.2, "C6": 0.4, "E1": 0.07},
                  "span": 6, "spacing": 0.15, "members": 3, "qty": 999, "sets": 1, "price": 26}, DEFAULT_STEELS)
assert auto["count"] == 123 and auto["count_auto"], auto  # 6 ÷ 0.15 = 40, +1 = 41, x3 = 123
assert calc_item({"kind": "stirrup", "shape": 5, "steel": "RB9", "dims": {}, "span": 4, "spacing": 0.15,
                  "sets": 1}, DEFAULT_STEELS)["count"] == 28  # 26.67 ปัดขึ้น 27, +1 = 28
assert result["items"][0]["count"] == 635 and not result["items"][0]["count_auto"]
assert baht_text(1000000) == "หนึ่งล้านบาทถ้วน"
assert baht_text(21) == "ยี่สิบเอ็ดบาทถ้วน"
assert baht_text("101.50") == "หนึ่งร้อยเอ็ดบาทห้าสิบสตางค์"
print("OK: 15 รายการ น้ำหนัก ยอดเงิน ยอดรวม VAT และตัวอักษร ตรงกับใบเสนอราคาตัวอย่าง")
print({s["steel"]: s["weight"] for s in result["by_steel"]})
