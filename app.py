"""โปรแกรมคำนวณเหล็กปลอกและออกใบเสนอราคา

รัน:  python app.py   แล้วเปิด http://127.0.0.1:8765
ใช้เฉพาะไลบรารีมาตรฐานของ Python (ไม่ต้องติดตั้งอะไรเพิ่ม)
"""
import datetime
import json
import mimetypes
import os
import re
import sqlite3
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import printing
from calc import DEFAULT_STEELS, SHAPES, calc_quote

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")
DATA = os.path.join(BASE, "data")
DB_PATH = os.path.join(DATA, "quotes.db")
SETTINGS_PATH = os.path.join(DATA, "settings.json")
# 0.0.0.0 = เปิดให้เครื่องอื่นในวง LAN เข้าได้; ตั้ง HOST=127.0.0.1 ถ้าต้องการใช้เฉพาะเครื่องนี้
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8765"))

DEFAULT_SETTINGS = {
    "company": {
        "name": "บริษัท เค การ์เด้น แอนด์ เฟนซ์ จำกัด (สำนักงานใหญ่)",
        "address": "17/5 หมู่ที่ 3 ตำบลบางม่วง อำเภอบางใหญ่ จังหวัดนนทบุรี 11140",
        "tax_id": "0125558026218",
        "phone": "085-808-8124",
    },
    "seller": "",
    "default_price": 26,
    "default_desc": "เหล็กปลอกคาน สั่งทำตามแบบวิศวกร\nตามระยะเรียงในแบบวิศวกร · SR24 · มอก.",
    "notes": "\n".join([
        "1. เงื่อนไขการชำระเงิน",
        "• งวดที่ 1: มัดจำค่าสินค้า 40%",
        "• งวดที่ 2: ชำระค่าสินค้า 60% เมื่อสินค้าผลิตเสร็จ",
        "2. กรุณาตรวจสอบความถูกต้อง ของจำนวน และรายละเอียดในใบเสนอราคา (บริษัทจะยึดถือรายละเอียดในใบเสนอราคาเท่านั้น)",
        "3. ราคาที่เสนอเป็นราคาหน้าโรงงานไม่รวมค่าขนส่งและค่าขนถ่ายสินค้า โดยค่าขนส่งจะคิดตามสถานที่จัดส่งและปริมาณการสั่งซื้อ",
        "4. ในกรณีสั่งผลิต 10-15 วันทำการ หลังจากได้รับการยืนยันคำสั่งซื้อและชำระเงิน (ขึ้นอยู่กับปริมาณสินค้าและคิวการผลิต)",
        "5. ขนาด จำนวน และรายละเอียดของสินค้าเป็นไปตามที่ระบุในใบเสนอราคา หากมีการเปลี่ยนแปลงอาจส่งผลต่อราคาและระยะเวลาการผลิต",
        "6. สินค้าผลิตตามแบบและขนาดที่ลูกค้ากำหนด จึงไม่สามารถยกเลิก เปลี่ยน หรือคืนสินค้าได้ หลังจากยืนยันการสั่งผลิต เว้นแต่เกิดจากความผิดพลาดของบริษัท",
        "7. ราคาที่เสนอยืนที่ 14 วัน สอบถามฝ่ายขายที่รับผิดชอบโดยตรง",
    ]),
    "steels": DEFAULT_STEELS,
}


def load_settings():
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    if os.path.exists(SETTINGS_PATH):
        with open(SETTINGS_PATH, encoding="utf-8") as fh:
            saved = json.load(fh)
        for key, value in saved.items():
            if key == "company" and isinstance(value, dict):
                settings["company"].update(value)
            elif key in settings:
                settings[key] = value
    return settings


def save_settings(settings):
    clean = {key: settings[key] for key in DEFAULT_SETTINGS if key in settings}
    steels = []
    for row in clean.get("steels") or []:
        name = str(row.get("name") or "").strip()
        if name:
            steels.append({"name": name, "kg_per_m": float(row.get("kg_per_m") or 0),
                           "hook": float(row.get("hook") or 0)})
    clean["steels"] = steels
    with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
        json.dump(clean, fh, ensure_ascii=False, indent=2)


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(DATA, exist_ok=True)
    with db() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT, date TEXT, customer TEXT, job TEXT,
                total REAL, weight REAL, data TEXT, updated TEXT)"""
        )


def next_number():
    prefix = "QT" + datetime.date.today().strftime("%Y%m")
    with db() as conn:
        rows = conn.execute("SELECT number FROM quotes WHERE number LIKE ?", (prefix + "%",)).fetchall()
    last = 0
    for row in rows:
        tail = row["number"][len(prefix):]
        if tail.isdigit():
            last = max(last, int(tail))
    return f"{prefix}{last + 1:04d}"


def save_quote(quote, quote_id=None):
    settings = load_settings()
    result = calc_quote(quote, settings["steels"])
    # เก็บตารางเหล็กที่ใช้ ณ วันที่บันทึก เพื่อให้พิมพ์ซ้ำได้ตัวเลขเดิมแม้แก้ตารางภายหลัง
    quote["steels"] = settings["steels"]
    customer = (quote.get("customer") or {}).get("name") or ""
    values = (quote.get("number") or "", quote.get("date") or "", customer, quote.get("job") or "",
              result["grand"], result["weight_total"], json.dumps(quote, ensure_ascii=False),
              datetime.datetime.now().isoformat(timespec="seconds"))
    with db() as conn:
        if quote_id is None:
            cur = conn.execute(
                "INSERT INTO quotes (number, date, customer, job, total, weight, data, updated) VALUES (?,?,?,?,?,?,?,?)",
                values)
            return cur.lastrowid
        conn.execute(
            "UPDATE quotes SET number=?, date=?, customer=?, job=?, total=?, weight=?, data=?, updated=? WHERE id=?",
            values + (quote_id,))
        return quote_id


def get_quote(quote_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM quotes WHERE id=?", (quote_id,)).fetchone()
    if not row:
        return None
    quote = json.loads(row["data"])
    quote["id"] = row["id"]
    return quote


class Handler(BaseHTTPRequestHandler):
    server_version = "StirrupQuote/1.0"

    def log_message(self, fmt, *args):  # เงียบ ไม่พิมพ์ทุกคำขอ
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, text, status=200):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

    def send_static(self, rel):
        path = os.path.normpath(os.path.join(STATIC, rel))
        if not path.startswith(STATIC) or not os.path.isfile(path):
            return self.send_json({"error": "ไม่พบไฟล์"}, 404)
        with open(path, "rb") as fh:
            body = fh.read()
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            return self.send_static("index.html")
        if path.startswith("/static/"):
            return self.send_static(path[len("/static/"):])
        if path == "/api/config":
            settings = load_settings()
            shapes = [{"code": code, "name": s["name"], "terms": s["terms"], "hook": s.get("hook")}
                      for code, s in SHAPES.items()]
            return self.send_json({"settings": settings, "shapes": shapes, "next_number": next_number(),
                                   "today": datetime.date.today().isoformat()})
        if path == "/api/quotes":
            with db() as conn:
                rows = conn.execute(
                    "SELECT id, number, date, customer, job, total, weight, updated FROM quotes ORDER BY id DESC"
                ).fetchall()
            return self.send_json([dict(r) for r in rows])
        if path == "/api/customers":
            seen = {}
            with db() as conn:
                for row in conn.execute("SELECT data FROM quotes ORDER BY id DESC"):
                    customer = json.loads(row["data"]).get("customer") or {}
                    if customer.get("name") and customer["name"] not in seen:
                        seen[customer["name"]] = customer
            return self.send_json(list(seen.values()))
        match = re.fullmatch(r"/api/quotes/(\d+)", path)
        if match:
            quote = get_quote(int(match.group(1)))
            return self.send_json(quote) if quote else self.send_json({"error": "ไม่พบใบเสนอราคา"}, 404)
        match = re.fullmatch(r"/quote/(\d+)/(print|bcl)", path)
        if match:
            quote = get_quote(int(match.group(1)))
            if not quote:
                return self.send_html("<p>ไม่พบใบเสนอราคา</p>", 404)
            settings = load_settings()
            steels = quote.get("steels") or settings["steels"]
            result = calc_quote(quote, steels)
            if match.group(2) == "print":
                return self.send_html(printing.quotation_html(quote, result, settings))
            return self.send_html(printing.bcl_html(quote, result))
        return self.send_json({"error": "ไม่พบหน้า"}, 404)

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            body = self.read_json()
        except ValueError:
            return self.send_json({"error": "ข้อมูลไม่ถูกต้อง"}, 400)
        if path == "/api/calc":
            settings = load_settings()
            result = calc_quote(body, settings["steels"])
            result["preview"] = printing.quotation_sheet(body, result, settings)
            return self.send_json(result)
        if path == "/api/quotes":
            if not body.get("number"):
                body["number"] = next_number()
            return self.send_json({"id": save_quote(body)})
        return self.send_json({"error": "ไม่พบหน้า"}, 404)

    def do_PUT(self):
        path = self.path.split("?")[0]
        try:
            body = self.read_json()
        except ValueError:
            return self.send_json({"error": "ข้อมูลไม่ถูกต้อง"}, 400)
        if path == "/api/config":
            save_settings(body)
            return self.send_json({"ok": True})
        match = re.fullmatch(r"/api/quotes/(\d+)", path)
        if match:
            quote_id = int(match.group(1))
            if not get_quote(quote_id):
                return self.send_json({"error": "ไม่พบใบเสนอราคา"}, 404)
            body.pop("id", None)
            return self.send_json({"id": save_quote(body, quote_id)})
        return self.send_json({"error": "ไม่พบหน้า"}, 404)

    def do_DELETE(self):
        match = re.fullmatch(r"/api/quotes/(\d+)", self.path.split("?")[0])
        if not match:
            return self.send_json({"error": "ไม่พบหน้า"}, 404)
        with db() as conn:
            conn.execute("DELETE FROM quotes WHERE id=?", (int(match.group(1)),))
        return self.send_json({"ok": True})


def lan_ip():
    """IP ของเครื่องนี้ในวง LAN (ไม่มีการส่งข้อมูลออกจริง แค่ถามระบบว่าจะออกทางการ์ดไหน)"""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.168.255.255", 9))
            return sock.getsockname()[0]
    except OSError:
        return ""


def main():
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"โปรแกรมคำนวณเหล็กปลอก เปิดที่ {url}  (กด Ctrl+C เพื่อปิด)")
    if HOST == "0.0.0.0":
        ip = lan_ip()
        if ip:
            print(f"เครื่องอื่นในวง LAN เปิดได้ที่  http://{ip}:{PORT}")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
