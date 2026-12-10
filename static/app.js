"use strict";

const app = document.getElementById("app");
const state = { cfg: null, quote: null, result: null, customers: [] };

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n, d = 2) => Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const thaiDate = (iso) => (iso || "").split("-").reverse().join("/");

async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "เกิดข้อผิดพลาด");
  return data;
}

let toastTimer;
function toast(message, isError) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className = "show" + (isError ? " err" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.className = ""), 2600);
}

const shapeOf = (code) => state.cfg.shapes.find((s) => s.code === Number(code));
const steelOf = (name) => state.cfg.settings.steels.find((s) => s.name === name);

/* ---------- เส้นทางหน้า ---------- */
async function route() {
  const hash = location.hash || "#/";
  state.cfg = await api("GET", "/api/config");
  let nav = "list";
  if (hash.startsWith("#/new")) {
    nav = "new";
    const from = new URLSearchParams(hash.split("?")[1] || "").get("from");
    state.quote = from ? await api("GET", "/api/quotes/" + from) : blankQuote();
    if (from) {
      delete state.quote.id;
      state.quote.number = state.cfg.next_number;
      state.quote.date = state.cfg.today;
    }
    await openEditor();
  } else if (hash.startsWith("#/q/")) {
    nav = "";
    state.quote = await api("GET", "/api/quotes/" + hash.slice(4));
    await openEditor();
  } else if (hash.startsWith("#/settings")) {
    nav = "settings";
    renderSettings();
  } else {
    await renderList();
  }
  document.body.classList.toggle("editing", nav === "new" || nav === "");
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("on", a.dataset.nav === nav));
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);

/* ---------- รายการใบเสนอราคา ---------- */
async function renderList() {
  const rows = await api("GET", "/api/quotes");
  const body = rows.map((q) => `
    <tr>
      <td><a href="#/q/${q.id}"><b>${esc(q.number)}</b></a></td>
      <td class="hide-s">${esc(thaiDate(q.date))}</td>
      <td>${esc(q.customer)}</td>
      <td class="hide-s">${esc(q.job)}</td>
      <td class="r hide-s">${fmt(q.weight)}</td>
      <td class="r">${fmt(q.total)}</td>
      <td class="acts">
        <a class="btn" href="/quote/${q.id}/print" target="_blank">ใบเสนอราคา</a>
        <a class="btn" href="/quote/${q.id}/bcl" target="_blank">Bar Cutting List</a>
        <a class="btn" href="#/new?from=${q.id}">ทำสำเนา</a>
        <button class="link danger" data-act="delete-quote" data-id="${q.id}" data-no="${esc(q.number)}">ลบ</button>
      </td>
    </tr>`).join("");
  app.innerHTML = `
    <div class="row between" style="margin-bottom:14px">
      <h1 style="margin:0">รายการใบเสนอราคา</h1>
      <a class="btn" href="#/new" style="background:var(--navy);color:#fff;border-color:var(--navy);font-weight:600">+ สร้างใบเสนอราคาใหม่</a>
    </div>
    <div class="card">
      ${rows.length ? `<table class="list">
        <thead><tr><th>เลขที่</th><th class="hide-s">วันที่</th><th>ลูกค้า</th><th class="hide-s">ชื่องาน</th>
        <th class="r hide-s">น้ำหนักรวม (กก.)</th><th class="r">ยอดรวมทั้งสิ้น (บาท)</th><th></th></tr></thead>
        <tbody>${body}</tbody></table>`
      : `<div class="empty">ยังไม่มีใบเสนอราคา กด "สร้างใบเสนอราคาใหม่" เพื่อเริ่มคำนวณ</div>`}
    </div>`;
}

/* ---------- แก้ไขใบเสนอราคา ---------- */
function blankQuote() {
  const s = state.cfg.settings;
  const quote = {
    number: state.cfg.next_number, date: state.cfg.today, seller: s.seller || "", job: "",
    customer: { name: "", address: "", tax_id: "" }, vat: true, notes: s.notes, price: s.default_price, items: [],
  };
  quote.items.push(newItem(quote));
  return quote;
}

function newItem(quote) {
  const prev = [...quote.items].reverse().find((i) => i.kind === "stirrup");
  const item = {
    kind: "stirrup", shape: prev ? prev.shape : 5, steel: prev ? prev.steel : (state.cfg.settings.steels[0] || {}).name,
    dims: {}, qty: "", sets: 1, remark: "", price: quote.price,
    desc: prev ? prev.desc : state.cfg.settings.default_desc,
  };
  applyHook(item, true);
  return item;
}

/* เติมระยะงอ 135° จากตารางเหล็ก เว้นแต่แอดมินแก้ค่าเองแล้ว */
function applyHook(item, force) {
  const shape = shapeOf(item.shape);
  if (!shape || !shape.hook) return;
  if (item.hookManual && !force) return;
  const steel = steelOf(item.steel);
  item.dims[shape.hook] = steel ? steel.hook : "";
  item.hookManual = false;
}

async function openEditor() {
  activeIndex = -1;
  state.customers = await api("GET", "/api/customers");
  state.result = null;
  renderEditor();
  await recalc();
}

function itemCard(item, index) {
  const head = `
    <span class="no">${index + 1}</span>`;
  const tools = `
    <span class="sp"></span>
    <button class="link" data-act="dup" data-i="${index}">ทำซ้ำ</button>
    <button class="link" data-act="up" data-i="${index}" title="เลื่อนขึ้น">▲</button>
    <button class="link" data-act="down" data-i="${index}" title="เลื่อนลง">▼</button>
    <button class="link danger" data-act="remove" data-i="${index}">ลบ</button>`;
  if (item.kind === "other") {
    return `<section class="card item other" data-card="${index}">
      <div class="item-head">${head}<b>รายการอื่น</b>${tools}</div>
      <div class="item-body"><div class="row">
        <label class="f w">รายละเอียด<textarea rows="2" data-i="${index}" data-f="desc">${esc(item.desc)}</textarea></label>
        <label class="f s">จำนวน<input type="number" step="any" data-i="${index}" data-f="qty" value="${esc(item.qty)}"></label>
        <label class="f s">หน่วย<input data-i="${index}" data-f="unit" value="${esc(item.unit)}"></label>
        <label class="f s">ราคาต่อหน่วย<input type="number" step="any" data-i="${index}" data-f="price" value="${esc(item.price)}"></label>
        <label class="f s">ยอดเงิน (บาท)<input readonly tabindex="-1" data-out="${index}:amount"></label>
      </div></div></section>`;
  }
  const shape = shapeOf(item.shape);
  const cells = Object.entries(shape.terms).map(([key, coef]) => {
    const side = key[0] === "C" ? "l" : "r";
    const isHook = shape.hook === key;
    const label = (isHook ? "งอ 135° " : "") + (coef !== 1 ? "×" + coef : "");
    return `<div class="cell ${side}${isHook && !item.hookManual ? " auto" : ""}" style="grid-row:${Number(key[1]) + 1}">
      <small>${label}</small>
      <input type="number" step="0.01" min="0" inputmode="decimal" data-i="${index}" data-d="${key}" value="${esc(item.dims[key] ?? "")}"
        aria-label="ระยะช่อง ${key} (เมตร)">
    </div>`;
  }).join("");
  return `<section class="card item" data-card="${index}">
    <div class="item-head">${head}
      <select class="shape" data-i="${index}" data-f="shape" aria-label="รูปแบบปลอก">
        ${state.cfg.shapes.map((s) => `<option value="${s.code}"${s.code === Number(item.shape) ? " selected" : ""}>รูปแบบ ${s.code} · ${esc(s.name)}</option>`).join("")}
      </select>
      <select class="steel" data-i="${index}" data-f="steel" aria-label="ขนาดเหล็ก">
        ${state.cfg.settings.steels.map((s) => `<option${s.name === item.steel ? " selected" : ""}>${esc(s.name)}</option>`).join("")}
      </select>
      <input class="remark" data-i="${index}" data-f="remark" value="${esc(item.remark)}" placeholder="หมายเหตุ เช่น S1-1">
      ${tools}
    </div>
    <div class="item-body">
      <div>
        <div class="diagram">${cells}<img src="/static/shapes/${shape.code}.png" alt="รูปแบบ ${shape.code}"></div>
        <div class="formula">ระยะรวม = <span data-out="${index}:formula"></span> เมตร (กรอกหน่วยเป็นเมตร)</div>
      </div>
      <div class="side">
        <div class="row span-row">
          <label class="f s">ความยาวคาน (ม.)<input type="number" step="0.01" min="0" data-i="${index}" data-f="span" value="${esc(item.span ?? "")}"></label>
          <label class="f s">ระยะเรียง @ (ม.)<input type="number" step="0.01" min="0" data-i="${index}" data-f="spacing" value="${esc(item.spacing ?? "")}"></label>
          <label class="f s">จำนวนคาน<input type="number" step="1" min="0" data-i="${index}" data-f="members" value="${esc(item.members ?? "")}" placeholder="1"></label>
          <div class="span-note" data-out="${index}:count_note">กรอกความยาวและระยะเรียงเพื่อให้ระบบคิดจำนวนปลอก หรือกรอกจำนวนเองด้านล่าง</div>
        </div>
        <div class="row">
          <label class="f s">จำนวน (ปลอก)<input type="number" step="1" min="0" data-i="${index}" data-f="qty" value="${esc(item.qty)}"></label>
          <label class="f s">จำนวนชุด<input type="number" step="1" min="0" data-i="${index}" data-f="sets" value="${esc(item.sets)}"></label>
          <label class="f s">ราคา (บาท/กก.)<input type="number" step="any" min="0" data-i="${index}" data-f="price" value="${esc(item.price)}"></label>
        </div>
        <div class="results">
          <div><small>ระยะรวม (ม.)</small><b data-out="${index}:length">-</b></div>
          <div><small>กก./เมตร</small><b data-out="${index}:kg_per_m">-</b></div>
          <div><small>กก./ปลอก</small><b data-out="${index}:per_piece">-</b></div>
          <div><small>น้ำหนักรวม (กก.)</small><b data-out="${index}:weight">-</b></div>
          <div><small>ยอดเงิน (บาท)</small><b data-out="${index}:amount">-</b></div>
        </div>
        <label class="f">รายละเอียดในใบเสนอราคา
          <textarea rows="2" data-i="${index}" data-f="desc">${esc(item.desc)}</textarea></label>
        <div class="autoline" title="บรรทัดนี้ระบบเติมให้อัตโนมัติต่อท้ายรายละเอียด" data-out="${index}:auto_line"></div>
      </div>
    </div>
  </section>`;
}

function renderEditor() {
  const q = state.quote;
  app.innerHTML = `
    <h1>${q.id ? "แก้ไขใบเสนอราคา " + esc(q.number) : "สร้างใบเสนอราคาใหม่"}</h1>
    <div class="split"><div class="left">
    <div class="grid2" style="margin-bottom:14px">
      <div class="card">
        <h2>ลูกค้า</h2>
        <div class="row">
          <label class="f w">ชื่อลูกค้า / บริษัท<input list="customers" data-c="name" value="${esc(q.customer.name)}"></label>
          <label class="f">เลขประจำตัวผู้เสียภาษี<input data-c="tax_id" value="${esc(q.customer.tax_id)}"></label>
        </div>
        <div class="row" style="margin-top:8px">
          <label class="f">ที่อยู่<textarea rows="2" data-c="address">${esc(q.customer.address)}</textarea></label>
        </div>
        <datalist id="customers">${state.customers.map((c) => `<option value="${esc(c.name)}">`).join("")}</datalist>
      </div>
      <div class="card">
        <h2>เอกสาร</h2>
        <div class="row">
          <label class="f">เลขที่<input data-q="number" value="${esc(q.number)}"></label>
          <label class="f">วันที่<input type="date" data-q="date" value="${esc(q.date)}"></label>
          <label class="f">ผู้ขาย<input data-q="seller" value="${esc(q.seller)}"></label>
        </div>
        <div class="row" style="margin-top:8px">
          <label class="f w">ชื่องาน<input data-q="job" value="${esc(q.job)}"></label>
          <label class="f s">ราคา บาท/กก. (ทุกรายการ)<input type="number" step="any" min="0" data-q="price" value="${esc(q.price ?? "")}"></label>
        </div>
      </div>
    </div>
    <div id="items">${q.items.map(itemCard).join("")}</div>
    <div class="row" style="margin-bottom:14px">
      <button class="primary" data-act="add">+ เพิ่มเหล็กปลอก</button>
      <button data-act="add-other">+ เพิ่มรายการอื่น (เช่น ค่าขนส่ง)</button>
    </div>
    <div class="card">
      <div class="row between"><h2>หมายเหตุท้ายใบเสนอราคา</h2>
        <label style="font-size:14px"><input type="checkbox" data-q="vat"${q.vat !== false ? " checked" : ""}> คิดภาษีมูลค่าเพิ่ม 7%</label></div>
      <textarea rows="9" data-q="notes">${esc(q.notes)}</textarea>
    </div>
    </div>
    <aside class="preview">
      <div class="pv-head">ตัวอย่างใบเสนอราคา <span>คลิกรายการฝั่งซ้ายหรือแถวในใบ เพื่อดูว่าคู่กับช่องไหน</span></div>
      <iframe id="pv" src="/static/preview.html" title="ตัวอย่างใบเสนอราคา"></iframe>
    </aside></div>
    <div class="sumbar"><div class="in">
      <div class="k"><small>น้ำหนักรวม</small><b id="s-weight">-</b></div>
      <div class="k"><small>รวมเป็นเงิน</small><b id="s-sub">-</b></div>
      <div class="k"><small>VAT 7%</small><b id="s-vat">-</b></div>
      <div class="k big"><small>รวมทั้งสิ้น (บาท)</small><b id="s-grand">-</b></div>
      <span class="sp"></span>
      <div class="acts">
        <button class="primary" data-act="save">บันทึก</button>
        <button data-act="print">บันทึก + ใบเสนอราคา</button>
        <button data-act="bcl">บันทึก + Bar Cutting List</button>
      </div>
    </div></div>`;
  document.getElementById("pv").addEventListener("load", patchPreview);
  patchResults();
}

/* วาดใบเสนอราคาในกรอบฝั่งขวา ย่อให้พอดีความกว้างกรอบ */
function patchPreview() {
  const frame = document.getElementById("pv");
  const doc = frame && frame.contentDocument;
  if (!doc || !doc.body || !doc.body.classList.contains("pv") || !state.result) return;
  const top = doc.documentElement.scrollTop;
  doc.body.innerHTML = state.result.preview || "";
  doc.documentElement.style.zoom = Math.min(1, (frame.clientWidth - 18) / 800);
  doc.documentElement.scrollTop = top;
  if (!doc.pairBound) {
    // คลิกแถวในใบเสนอราคา -> ไปที่รายการฝั่งซ้ายที่ตรงกัน
    doc.pairBound = true;
    doc.addEventListener("click", (event) => {
      const row = event.target.closest("tr[data-row]");
      if (!row) return;
      const index = Number(row.dataset.row);
      setActive(index, false);
      const card = app.querySelector(`[data-card="${index}"]`);
      if (!card) return;
      card.scrollIntoView({ behavior: "smooth", block: "center" });
      const input = card.querySelector(".diagram input, textarea");
      if (input) input.focus({ preventScroll: true });
    });
  }
  markActive(false);
}

/* จับคู่รายการฝั่งซ้ายกับแถวในใบเสนอราคาฝั่งขวา */
let activeIndex = -1;
function setActive(index, scrollPreview) {
  if (index === activeIndex) return;
  activeIndex = index;
  markActive(scrollPreview);
}
function markActive(scrollPreview) {
  app.querySelectorAll("[data-card]").forEach((card) => card.classList.toggle("on", Number(card.dataset.card) === activeIndex));
  const frame = document.getElementById("pv");
  const doc = frame && frame.contentDocument;
  if (!doc) return;
  doc.querySelectorAll("tr[data-row]").forEach((row) => {
    const on = Number(row.dataset.row) === activeIndex;
    row.classList.toggle("on", on);
    if (on && scrollPreview) row.scrollIntoView({ behavior: "smooth", block: "center" });
  });
}
function onCardActive(event) {
  const card = event.target.closest && event.target.closest("[data-card]");
  if (card) setActive(Number(card.dataset.card), true);
}
app.addEventListener("focusin", onCardActive);
app.addEventListener("click", onCardActive);
window.addEventListener("resize", patchPreview);

let calcTimer, calcSeq = 0;
function scheduleCalc() {
  clearTimeout(calcTimer);
  calcTimer = setTimeout(recalc, 120);
}
async function recalc() {
  const seq = ++calcSeq;
  const result = await api("POST", "/api/calc", state.quote);
  if (seq !== calcSeq) return;
  state.result = result;
  patchResults();
}

function patchResults() {
  const r = state.result;
  if (!r || !state.quote) return;
  r.items.forEach((it, i) => {
    const set = (field, text) => {
      const el = app.querySelector(`[data-out="${i}:${field}"]`);
      if (!el) return;
      if (el.tagName === "INPUT") el.value = text; else el.textContent = text;
    };
    set("amount", fmt(it.amount));
    if (it.kind !== "stirrup") return;
    set("length", fmt(it.length));
    set("kg_per_m", fmt(it.kg_per_m, 3));
    set("per_piece", fmt(it.per_piece, 3));
    set("weight", fmt(it.weight));
    set("formula", `${it.formula} = ${fmt(it.length)}`);
    set("auto_line", it.auto_line);
    const qtyInput = app.querySelector(`[data-i="${i}"][data-f="qty"]`);
    if (qtyInput) qtyInput.classList.toggle("auto", it.count_auto);
    if (it.count_auto) {
      state.quote.items[i].qty = it.count;
      if (qtyInput) qtyInput.value = it.count;
      set("count_note", it.count_note);
    } else {
      set("count_note", "กรอกความยาวและระยะเรียงเพื่อให้ระบบคิดจำนวนปลอก หรือกรอกจำนวนเองด้านล่าง");
    }
  });
  const by = r.by_steel.map((s) => `${s.steel} ${fmt(s.weight)}`).join(" · ");
  const text = (id, value) => { const el = document.getElementById(id); if (el) el.textContent = value; };
  text("s-weight", `${fmt(r.weight_total)} กก.` + (r.by_steel.length > 1 ? `  (${by})` : ""));
  text("s-sub", fmt(r.subtotal));
  text("s-vat", fmt(r.vat));
  text("s-grand", fmt(r.grand));
  patchPreview();
}

function rerenderItems() {
  activeIndex = -1;
  document.getElementById("items").innerHTML = state.quote.items.map(itemCard).join("");
  patchResults();
  scheduleCalc();
}

function onField(event) {
  const t = event.target;
  const q = state.quote;
  if (!q || !t.dataset) return;
  if (t.dataset.s !== undefined) return;
  if (t.dataset.q) {
    const key = t.dataset.q;
    q[key] = t.type === "checkbox" ? t.checked : t.value;
    if (key === "price") {
      q.items.forEach((item, i) => {
        if (item.kind !== "stirrup") return;
        item.price = t.value;
        const input = app.querySelector(`[data-i="${i}"][data-f="price"]`);
        if (input) input.value = t.value;
      });
    }
    return scheduleCalc();
  }
  if (t.dataset.c) {
    q.customer[t.dataset.c] = t.value;
    scheduleCalc();
    if (t.dataset.c === "name") {
      const known = state.customers.find((c) => c.name === t.value);
      if (known) {
        q.customer = { ...known };
        app.querySelector('[data-c="address"]').value = known.address || "";
        app.querySelector('[data-c="tax_id"]').value = known.tax_id || "";
      }
    }
    return;
  }
  if (t.dataset.i === undefined) return;
  const item = q.items[Number(t.dataset.i)];
  if (!item) return;
  if (t.dataset.d) {
    item.dims[t.dataset.d] = t.value;
    const shape = shapeOf(item.shape);
    if (shape.hook === t.dataset.d) {
      item.hookManual = true;
      t.closest(".cell").classList.remove("auto");
    }
    return scheduleCalc();
  }
  const field = t.dataset.f;
  if (field === "shape") {
    if (event.type !== "change") return;
    item.shape = Number(t.value);
    const keep = shapeOf(item.shape).terms;
    Object.keys(item.dims).forEach((key) => { if (!(key in keep)) delete item.dims[key]; });
    applyHook(item, true);
    return rerenderItems();
  }
  if (field === "steel") {
    if (event.type !== "change") return;
    item.steel = t.value;
    applyHook(item, false);
    return rerenderItems();
  }
  item[field] = t.value;
  if (field === "qty" && item.kind === "stirrup") {
    // กรอกจำนวนเอง = เลิกใช้ค่าที่คิดจากความยาวคาน
    ["span", "spacing", "members"].forEach((key) => {
      delete item[key];
      const input = app.querySelector(`[data-i="${t.dataset.i}"][data-f="${key}"]`);
      if (input) input.value = "";
    });
  }
  scheduleCalc();
}
app.addEventListener("input", onField);
app.addEventListener("change", onField);

app.addEventListener("click", async (event) => {
  const btn = event.target.closest("[data-act]");
  if (!btn) return;
  const act = btn.dataset.act;
  const q = state.quote;
  const i = Number(btn.dataset.i);
  try {
    if (act === "add") { q.items.push(newItem(q)); rerenderItems(); focusLast(); }
    else if (act === "add-other") { q.items.push({ kind: "other", desc: "", qty: 1, unit: "", price: "" }); rerenderItems(); focusLast(); }
    else if (act === "remove") { q.items.splice(i, 1); rerenderItems(); }
    else if (act === "dup") { q.items.splice(i + 1, 0, JSON.parse(JSON.stringify(q.items[i]))); rerenderItems(); }
    else if (act === "up" && i > 0) { [q.items[i - 1], q.items[i]] = [q.items[i], q.items[i - 1]]; rerenderItems(); }
    else if (act === "down" && i < q.items.length - 1) { [q.items[i + 1], q.items[i]] = [q.items[i], q.items[i + 1]]; rerenderItems(); }
    else if (act === "save") { await saveQuote(); toast("บันทึกแล้ว"); }
    else if (act === "print" || act === "bcl") {
      const win = window.open("about:blank", "_blank");
      const id = await saveQuote();
      const url = `/quote/${id}/${act}`;
      if (win) win.location = url; else location.href = url;
    }
    else if (act === "delete-quote") {
      if (!confirm(`ลบใบเสนอราคา ${btn.dataset.no} ใช่ไหม? ลบแล้วกู้คืนไม่ได้`)) return;
      await api("DELETE", "/api/quotes/" + btn.dataset.id);
      await renderList();
    }
    else if (act === "steel-add") { collectSettings(); state.cfg.settings.steels.push({ name: "", kg_per_m: "", hook: "" }); renderSettings(); }
    else if (act === "steel-remove") { collectSettings(); state.cfg.settings.steels.splice(i, 1); renderSettings(); }
    else if (act === "save-settings") {
      collectSettings();
      await api("PUT", "/api/config", state.cfg.settings);
      toast("บันทึกการตั้งค่าแล้ว");
    }
  } catch (err) {
    toast(err.message, true);
  }
});

function focusLast() {
  const cards = app.querySelectorAll(".item");
  const last = cards[cards.length - 1];
  if (!last) return;
  last.scrollIntoView({ behavior: "smooth", block: "center" });
  const input = last.querySelector(".diagram input, textarea");
  if (input) input.focus({ preventScroll: true });
}

async function saveQuote() {
  const q = state.quote;
  if (!q.customer.name.trim()) throw new Error("กรุณากรอกชื่อลูกค้าก่อนบันทึก");
  if (!q.items.length) throw new Error("ยังไม่มีรายการ");
  const res = q.id ? await api("PUT", "/api/quotes/" + q.id, q) : await api("POST", "/api/quotes", q);
  if (!q.id) {
    q.id = res.id;
    history.replaceState(null, "", "#/q/" + q.id);
    app.querySelector("h1").textContent = "แก้ไขใบเสนอราคา " + q.number;
  }
  return q.id;
}

/* ---------- ตั้งค่า ---------- */
function renderSettings() {
  const s = state.cfg.settings;
  app.innerHTML = `
    <h1>ตั้งค่า</h1>
    <div class="grid2" style="margin-bottom:14px">
      <div class="card">
        <h2>ข้อมูลบริษัท (หัวใบเสนอราคา)</h2>
        <div class="row"><label class="f">ชื่อบริษัท<input data-s="company.name" value="${esc(s.company.name)}"></label></div>
        <div class="row" style="margin-top:8px"><label class="f">ที่อยู่<input data-s="company.address" value="${esc(s.company.address)}"></label></div>
        <div class="row" style="margin-top:8px">
          <label class="f">เลขประจำตัวผู้เสียภาษี<input data-s="company.tax_id" value="${esc(s.company.tax_id)}"></label>
          <label class="f">เบอร์โทร<input data-s="company.phone" value="${esc(s.company.phone)}"></label>
        </div>
      </div>
      <div class="card">
        <h2>ค่าเริ่มต้นของใบเสนอราคาใหม่</h2>
        <div class="row">
          <label class="f">ผู้ขาย<input data-s="seller" value="${esc(s.seller)}" placeholder="ชื่อ (เบอร์โทร)"></label>
          <label class="f s">ราคา บาท/กก.<input type="number" step="any" data-s="default_price" value="${esc(s.default_price)}"></label>
        </div>
        <div class="row" style="margin-top:8px"><label class="f">รายละเอียดสินค้า (2 บรรทัดแรกของแต่ละรายการ)
          <textarea rows="2" data-s="default_desc">${esc(s.default_desc)}</textarea></label></div>
      </div>
    </div>
    <div class="card">
      <h2>ตารางเหล็ก</h2>
      <table class="steels">
        <thead><tr><th>ขนาดเหล็ก</th><th>น้ำหนัก (กก./เมตร)</th><th>ระยะงอ 135° (เมตร)</th><th></th></tr></thead>
        <tbody>${s.steels.map((row, i) => `<tr>
          <td><input data-s="steel" data-k="name" value="${esc(row.name)}"></td>
          <td><input type="number" step="any" data-s="steel" data-k="kg_per_m" value="${esc(row.kg_per_m)}"></td>
          <td><input type="number" step="any" data-s="steel" data-k="hook" value="${esc(row.hook)}"></td>
          <td><button class="link danger" data-act="steel-remove" data-i="${i}">ลบ</button></td></tr>`).join("")}</tbody>
      </table>
      <button data-act="steel-add" style="margin-top:8px">+ เพิ่มขนาดเหล็ก</button>
    </div>
    <div class="card">
      <h2>หมายเหตุท้ายใบเสนอราคา (ค่าเริ่มต้น)</h2>
      <textarea rows="10" data-s="notes">${esc(s.notes)}</textarea>
    </div>
    <button class="primary" data-act="save-settings">บันทึกการตั้งค่า</button>`;
}

function collectSettings() {
  const s = state.cfg.settings;
  app.querySelectorAll("[data-s]").forEach((el) => {
    const key = el.dataset.s;
    if (key === "steel") return;
    if (key.startsWith("company.")) s.company[key.slice(8)] = el.value;
    else s[key] = key === "default_price" ? Number(el.value || 0) : el.value;
  });
  s.steels = [...app.querySelectorAll("table.steels tbody tr")].map((tr) => {
    const row = {};
    tr.querySelectorAll("[data-k]").forEach((el) => (row[el.dataset.k] = el.value));
    return row;
  });
}

route().catch((err) => toast(err.message, true));
