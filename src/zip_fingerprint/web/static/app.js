"use strict";

// ------------------------------------------------------------------ helpers
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => Number(n).toLocaleString("vi-VN");
const hex = (n) => "0x" + Number(n).toString(16).toUpperCase().padStart(4, "0");

const TOOL_HINT = { 63: "7-Zip", 31: "WinRAR", 20: "Bandizip / WinZip" };
const HINT_COLOR = { 63: "#3b6ea8", 31: "#7a5ca8", 20: "#b5543c" };
const OS_VI = { MSDOS_WINDOWS: "MS-DOS/Windows", UNIX_LINUX: "Unix", OS_X: "macOS", WINDOWS_NTFS: "Windows NTFS", MACINTOSH: "Macintosh" };
const DECISION_VI = { predicted: "Top-1", AMBIGUOUS: "AMBIGUOUS", UNKNOWN: "UNKNOWN" };
const KNOWN_EXTRA = new Set(["0x000A", "0x7075", "0x5455", "0x7875", "0x5855"]);

function chip(x) {
  const cls = KNOWN_EXTRA.has(x.id) ? "x" + x.id.slice(2) : "xother";
  return `<span class="chip ${cls}" title="${esc(x.name)} · ${x.size} byte">${esc(x.id)} ${esc(x.name)}</span>`;
}
function madeBy(e) {
  const v = e.version_made_by;
  const hint = TOOL_HINT[v];
  const color = HINT_COLOR[v] || "#3e5266";
  const os = OS_VI[e.made_by_os_name] || e.made_by_os_name;
  return `<span class="badge" style="background:${color};color:#fff">made by ${v}</span>
    <div class="flag">${hint ? esc(hint) + " · " : ""}${esc(os)} v${(e.made_by_version / 10).toFixed(1)}</div>`;
}
function showError(out, err) { out.innerHTML = `<div class="error"><b>Lỗi:</b> ${esc(err.message || err)}</div>`; }
function loading(out, text = "Đang phân tích…") { out.innerHTML = `<div class="loading">${esc(text)}</div>`; }

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}
function toB64(buf) {
  const bytes = new Uint8Array(buf); let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
async function fileUpload(file) { return { name: file.name, data_b64: toB64(await file.arrayBuffer()) }; }
async function sampleUpload(sample) {
  const res = await fetch(`/api/samples/${encodeURIComponent(sample.id)}`);
  if (!res.ok) throw new Error("Không tải được mẫu demo.");
  return { name: sample.title, data_b64: toB64(await res.arrayBuffer()) };
}

function wireDrop(label, onFile) {
  const input = $("input", label);
  input.addEventListener("change", () => input.files[0] && onFile(input.files[0]));
  label.addEventListener("dragover", (ev) => { ev.preventDefault(); label.classList.add("over"); });
  label.addEventListener("dragleave", () => label.classList.remove("over"));
  label.addEventListener("drop", (ev) => {
    ev.preventDefault(); label.classList.remove("over");
    const f = ev.dataTransfer.files[0]; if (f) onFile(f);
  });
}

// ------------------------------------------------------------------ tabs
document.querySelectorAll(".tab").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach((b) => { b.classList.toggle("active", b === btn); b.setAttribute("aria-selected", b === btn); });
  document.querySelectorAll(".panel").forEach((p) => { p.hidden = p.id !== "tab-" + btn.dataset.tab; });
}));

// ------------------------------------------------------------------ 1. analyze
function byteMap(s) {
  const segs = []; const total = s.file_size || 1;
  const push = (cls, start, end, title) => { if (end > start) segs.push({ cls, start, end, title }); };
  const entries = s.entries.filter((e) => e.data_start !== null).sort((a, b) => a.lfh_offset - b.lfh_offset);
  entries.forEach((e, i) => {
    push("lfh", e.lfh_offset, e.data_start, `LFH · ${e.name}`);
    push("data", e.data_start, e.data_end, `Dữ liệu nén · ${e.name}`);
    const next = i + 1 < entries.length ? entries[i + 1].lfh_offset : s.central_directory.offset;
    push(e.data_descriptor ? "dd" : "gap", e.data_end, next, e.data_descriptor ? `Data descriptor · ${e.name}` : "Khoảng trống");
  });
  push("cd", s.central_directory.offset, s.central_directory.offset + s.central_directory.size, `Central Directory · ${s.entries.length} CDH`);
  push("eocd", s.eocd.offset, total, "EOCD");
  const bars = segs.map((g) => `<div class="seg ${g.cls}" style="flex:${Math.max(g.end - g.start, total / 400)} 1 0"
      title="${esc(g.title)} · offset ${fmt(g.start)}–${fmt(g.end)} (${fmt(g.end - g.start)} byte)"></div>`).join("");
  return `<div class="bytemap" role="img" aria-label="Bố cục byte của tệp ZIP">${bars}</div>
    <div class="legend"><span><i style="background:#3b6ea8"></i>Local File Header</span><span><i style="background:#c9d6e6"></i>Dữ liệu nén</span>
    <span><i style="background:#8a9bb0"></i>Data descriptor</span><span><i style="background:#b5543c"></i>Central Directory</span>
    <span><i style="background:#1b2a3a"></i>EOCD</span><span>Rê chuột để xem offset</span></div>`;
}

function entriesTable(s) {
  const rows = s.entries.map((e) => `<tr>
      <td><b>${esc(e.name)}</b><div class="flag">${fmt(e.uncompressed_size)} → ${fmt(e.compressed_size)} byte · method ${e.compression_method}</div></td>
      <td>${madeBy(e)}</td>
      <td>${e.lfh_extra.map(chip).join("") || '<span class="flag">không có</span>'}</td>
      <td>${e.cdh_extra.map(chip).join("") || '<span class="flag">không có</span>'}</td>
      <td class="flag">${e.utf8_flag ? "UTF-8 (bit 11)<br>" : ""}${e.data_descriptor ? "Data descriptor (bit 3)" : ""}</td>
      <td class="mono">${fmt(e.lfh_offset)}</td></tr>`).join("");
  return `<div class="tablewrap"><table><thead><tr><th>Entry</th><th>version_made_by</th><th>Extra field LFH</th>
    <th>Extra field CDH</th><th>Cờ</th><th>Offset LFH</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function verdictCard(title, v) {
  const cls = v.decision;
  const head = v.decision === "predicted" ? esc(v.label.replace("/", " · "))
    : v.decision === "AMBIGUOUS" ? `Đồng hạng: ${v.tied_labels.map(esc).join(", ")}` : "Không khớp hồ sơ nào";
  const best = v.candidates.length ? Math.max(...v.candidates.map((c) => c.confidence)) : 1;
  const cands = v.candidates.slice().sort((a, b) => b.confidence - a.confidence).slice(0, 5).map((c) => `<li>
      <b>${esc(c.target_os)} · ${esc(c.application)}</b> <span class="flag">${c.confidence.toFixed(2)} · ${esc(c.weight_tier)}</span>
      <div class="bar"><span style="width:${(100 * c.confidence / (best || 1)).toFixed(0)}%"></span></div>
      ${c.matched_rules.length ? `<div class="flag">Luật khớp: ${c.matched_rules.map(esc).join(", ")}</div>` : ""}</li>`).join("");
  return `<div class="verdict ${cls}"><div class="tag">${esc(title)}</div>
    <div class="big">${head}</div>
    <span class="status ${cls}">${DECISION_VI[cls]}</span>
    ${v.os ? `<span class="flag"> · Hệ điều hành: <b>${esc(v.os)}</b></span>` : ""}
    <ul class="cands">${cands || '<li class="flag">Không có ứng viên trong catalog.</li>'}</ul></div>`;
}

function provenanceCard(p) {
  const c1 = p.cases.case1_mixed_fingerprints, c2 = p.cases.case2_cascade_rewrite;
  const inds = p.indicators.slice(0, 8).map((i) => `<div class="ind"><b>[${esc(i.weight)}] ${esc(i.code)}</b> ${esc(i.detail)}</div>`).join("");
  return `<div class="card"><h3>Truy vết đa nguồn gốc (một tệp)</h3>
    <div class="row" style="margin-bottom:10px">
      <span class="status ${c1 ? "AMBIGUOUS" : "predicted"}">Case 1: ${c1 ? "CÓ vân tay hỗn hợp" : "không"}</span>
      <span class="status ${c2 ? "AMBIGUOUS" : "predicted"}">Case 2: ${c2 ? "nghi ghi lại toàn bộ" : "không"}</span>
      <span class="flag">${p.groups.length} nhóm vân tay</span></div>
    ${inds || '<div class="flag">Không có chỉ dấu bất thường.</div>'}
    <p class="flag">Case 2 chỉ khẳng định được khi có bản trước để so (tab 2).</p></div>`;
}

function renderAnalysis(out, r) {
  const fp = r.fingerprint;
  out.innerHTML = `
    <div class="card"><h2>${esc(r.name)}</h2>
      <dl class="kv"><dt>Kích thước</dt><dd>${fmt(r.structure.file_size)} byte · ${r.structure.entries.length} entry</dd>
      <dt>SHA-256 tệp</dt><dd class="mono">${esc(r.sha256)}</dd>
      <dt>Structural hash</dt><dd class="mono">${esc(fp.structural_hash)}</dd></dl>
      <h3 style="margin-top:18px">Bố cục byte</h3>${byteMap(r.structure)}</div>
    <div class="grid2" style="margin-bottom:20px">
      ${verdictCard("Luật bài báo (Um et al., 2021)", r.classification.paper)}
      ${verdictCard("Bài báo + profile tự đo", r.classification.observed)}</div>
    <div class="card"><h3>Các entry và trường làm dấu vân tay</h3>${entriesTable(r.structure)}</div>
    ${provenanceCard(r.provenance)}
    ${r.ooxml ? `<div class="card"><h3>Tệp này là tài liệu OOXML</h3>${ooxmlSummary(r.ooxml)}</div>` : ""}`;
}

let SAMPLES = [];
async function analyze(uploadPromise) {
  const out = $("#out-analyze"); loading(out);
  try { renderAnalysis(out, await api("/api/analyze", await uploadPromise)); } catch (e) { showError(out, e); }
}
wireDrop($("#drop-analyze"), (f) => analyze(fileUpload(f)));
$("#sample-analyze").addEventListener("change", (ev) => {
  const s = SAMPLES.find((x) => x.id === ev.target.value); if (s) analyze(sampleUpload(s));
});

// ------------------------------------------------------------------ 2. compare
const pair = { before: null, after: null };
function setSide(side, upload, label) {
  pair[side] = upload;
  const box = $(`#drop-${side}`); box.classList.add("ready");
  $("[data-file]", box).textContent = label;
  $("#run-compare").disabled = !(pair.before && pair.after);
}
wireDrop($("#drop-before"), async (f) => setSide("before", await fileUpload(f), f.name));
wireDrop($("#drop-after"), async (f) => setSide("after", await fileUpload(f), f.name));
$("#load-case2").addEventListener("click", async () => {
  const b = SAMPLES.find((s) => s.kind === "case2-before"), a = SAMPLES.find((s) => s.kind === "case2-after");
  if (!b || !a) return showError($("#out-compare"), new Error("Máy này không có mẫu Case 2 (data/modified_samples/run-sw2-gtjtd6ue/S6)."));
  setSide("before", await sampleUpload(b), b.title); setSide("after", await sampleUpload(a), a.title);
  runCompare();
});
$("#run-compare").addEventListener("click", () => runCompare());

function entCard(e, extraCls = "", note = "") {
  const extras = [...new Map([...e.lfh_extra, ...e.cdh_extra].map((x) => [x.id, x])).values()];
  return `<div class="ent ${extraCls}"><div class="nm">${esc(e.name)}</div>
    ${madeBy(e)}<div style="margin-top:4px">${extras.map(chip).join("") || '<span class="flag">không extra field</span>'}</div>${note}</div>`;
}
function renderCompare(out, r) {
  const b = r.baseline;
  const rows = new Map(b.entries.map((row) => [row.path, row]));
  const removed = new Set(b.removed), added = new Set(b.added), content = new Set(b.content_changed);
  const beforeCards = r.before.structure.entries.map((e) => entCard(e, removed.has(e.name) ? "removed" : "")).join("");
  const afterNames = new Set(r.after.structure.entries.map((e) => e.name));
  const afterByName = new Map(r.after.structure.entries.map((e) => [e.name, e]));
  // Keep the before-archive order so a deleted entry stays where it was; new entries go last.
  const ordered = r.before.structure.entries.map((e) => (removed.has(e.name) ? { gone: e } : afterByName.get(e.name)))
    .filter(Boolean).concat(r.after.structure.entries.filter((e) => added.has(e.name)));
  const afterCards = ordered.map((e) => {
      if (e.gone) return entCard(e.gone, "removed", '<div class="chg">đã bị xóa</div>');
      const row = rows.get(e.name);
      if (added.has(e.name)) return entCard(e, "added", '<div class="chg" style="color:#2e8b57">entry mới thêm</div>');
      if (content.has(e.name)) return entCard(e, "changed", '<div class="chg">nội dung thay đổi</div>');
      if (row && row.qualifying_changes.length) {
        const list = row.qualifying_changes.slice(0, 4).map((k) => {
          const ch = row.changes[k]; return `${esc(k)}: ${esc(JSON.stringify(ch.before))} → ${esc(JSON.stringify(ch.after))}`;
        }).join("<br>");
        return entCard(e, "changed", `<div class="chg">${list}</div>`);
      }
      return entCard(e);
    }).join("");
  const yes = b.case2_detected;
  const scopeVi = { all: "mọi entry còn lại bị ghi lại", partial: "một phần entry bị ghi lại", none: "không entry nào bị ghi lại", not_applicable: "không có entry chung để so" }[b.rewrite_scope] || b.rewrite_scope;
  out.innerHTML = `
    <div class="banner ${yes ? "yes" : "no"}"><div class="big">${yes ? "Phát hiện Case 2" : "Không phải Case 2"}</div>
      <div>Phạm vi ghi lại: <b>${esc(scopeVi)}</b> · ${b.survivors.length} entry còn lại, ${b.removed.length} bị xóa, ${b.added.length} thêm mới,
      ${b.content_changed.length ? `<b>${b.content_changed.length} đổi nội dung</b>` : "payload giữ nguyên"}.
      ${r.provenance.cases.case1_mixed_fingerprints ? "<br>Bản sau còn vân tay hỗn hợp (Case 1)." : ""}</div></div>
    <div class="cmp">
      <div class="archive"><div class="hd"><span>TRƯỚC</span><span>${esc(r.before.name)}</span></div><div class="bd">${beforeCards}</div></div>
      <div class="mid">→</div>
      <div class="archive after"><div class="hd"><span>SAU</span><span>${esc(r.after.name)}</span></div><div class="bd">${afterCards}</div></div>
    </div>
    <p class="flag" style="margin-top:14px">${b.limitations.map(esc).join(" ")}</p>`;
  if (!afterNames.size) out.insertAdjacentHTML("beforeend", '<p class="flag">Bản sau không còn entry nào.</p>');
}
async function runCompare() {
  const out = $("#out-compare"); loading(out, "Đang so sánh header…");
  try { renderCompare(out, await api("/api/compare", { before: pair.before, after: pair.after })); } catch (e) { showError(out, e); }
}

// ------------------------------------------------------------------ 3. bmac
const BMAC = ["E", "E", "E", "R"];
const SLOT_NAMES = [["B", "Birth · tạo"], ["M", "Modified · sửa"], ["A", "Accessed · truy cập"], ["C", "Changed · đổi metadata"]];
function drawBmac() {
  $("#bmac-grid").innerHTML = SLOT_NAMES.map(([lt, nm], i) => `<div class="slot"><div class="lt">${lt}</div><div class="nm">${nm}</div>
    <div class="opts">${["E", "R", "H"].map((o) => `<button class="opt ${o}" data-i="${i}" data-o="${o}" aria-pressed="${BMAC[i] === o}" aria-label="${lt} = ${o}">${o}</button>`).join("")}</div></div>`).join("");
  document.querySelectorAll(".opt").forEach((b) => b.addEventListener("click", () => { BMAC[+b.dataset.i] = b.dataset.o; drawBmac(); }));
}
drawBmac();
function timeline(pattern) {
  const pos = { E: [], H: [], R: [] }; [...pattern].forEach((src, i) => pos[src].push("BMAC"[i]));
  const place = (src, start) => pos[src].map((lt, k) => `<div class="dot ${src}" style="left:calc(${start}% + ${k * 46}px)">${lt}</div>`).join("");
  return `<div class="timeline"><span class="lab" style="left:12px;color:#3b6ea8">Thời gian lưu trong ZIP (E) / header DOS (H)</span>
    <span class="lab" style="right:12px;color:#a86a12">Thời điểm giải nén (R)</span>${place("E", 4)}${place("H", 24)}${place("R", 60)}</div>`;
}
$("#run-bmac").addEventListener("click", async () => {
  const out = $("#out-bmac"); loading(out, "Đang tra Bảng 8…");
  const q = new URLSearchParams({ pattern: BMAC.join(""), entry_type: $("#bmac-entry").value, extra: $("#bmac-extra").value });
  try {
    const r = await api("/api/bmac?" + q.toString());
    const reversal = BMAC[0] === "R" && BMAC[1] !== "R";
    out.innerHTML = `<div class="card"><h2>Mẫu ${esc(r.pattern)}</h2>${timeline(r.pattern)}
      ${reversal ? '<p class="flag" style="color:#b5543c">B muộn hơn M: đảo ngược thời gian. Tự nó không chứng minh có can thiệp.</p>' : ""}
      <h3>Công cụ giải nén khớp Bảng 8</h3>
      ${r.candidates.length ? `<ul class="cands">${r.candidates.map((c) => `<li><b>${esc(c)}</b></li>`).join("")}</ul>`
        : '<p class="flag">Không có công cụ nào trong Bảng 8 cho ra mẫu này.</p>'}
      ${r.candidates.length > 1 ? '<p class="flag">Nhiều công cụ cùng khớp: BMAC một mình không tách được chúng.</p>' : ""}</div>`;
  } catch (e) { showError(out, e); }
});

// ------------------------------------------------------------------ 4. ooxml
function ooxmlSummary(r) {
  if (!r.is_opc_package) return '<p>Không phải gói OPC (thiếu <code>[Content_Types].xml</code>), nên không phân loại OOXML.</p>';
  const t = r.tampering;
  const cands = r.candidates.slice().sort((a, b) => b.score - a.score).map((c) => `<li><b>${esc(c.software)}</b>
    <span class="flag">điểm ${c.score.toFixed(2)} · ${esc(c.rule_source)}</span><div class="bar"><span style="width:${(c.score * 100).toFixed(0)}%"></span></div>
    ${c.mismatched_signals.length ? `<div class="flag">Lệch: ${c.mismatched_signals.slice(0, 4).map(esc).join(", ")}</div>` : ""}</li>`).join("");
  return `<div class="grid2">
    <div class="verdict ${r.predicted_software ? "predicted" : "UNKNOWN"}"><div class="tag">Phần mềm tạo (${esc(r.document_type || "")})</div>
      <div class="big">${esc(r.predicted_software || "Không xác định")}</div><span class="status ${r.predicted_software ? "predicted" : "UNKNOWN"}">${esc(r.status)}</span>
      <ul class="cands">${cands}</ul><p class="flag">${esc(r.score_note)}</p></div>
    <div class="verdict ${t.tampering_suspected ? "UNKNOWN" : "predicted"}"><div class="tag">Dấu hiệu bị sửa</div>
      <div class="big">${t.tampering_suspected ? "Nghi bị sửa sau khi tạo" : "Không thấy dấu hiệu"}</div>
      ${t.warnings.map((w) => `<div class="ind"><b>${esc(w.code)}</b> ${esc(w.message)}</div>`).join("")}
      ${t.notes.map((n) => `<div class="ind flag"><b>${esc(n.code)}</b> ${esc(n.message)}</div>`).join("")}
      <p class="flag">${esc(t.limitation_note)}</p></div></div>`;
}
wireDrop($("#drop-ooxml"), async (f) => {
  const out = $("#out-ooxml"); loading(out);
  try { const r = await api("/api/ooxml", await fileUpload(f)); out.innerHTML = `<div class="card"><h2>${esc(f.name)}</h2>${ooxmlSummary(r)}</div>`; }
  catch (e) { showError(out, e); }
});

// ------------------------------------------------------------------ samples
(async () => {
  try {
    SAMPLES = (await api("/api/samples")).samples;
    const sel = $("#sample-analyze");
    SAMPLES.forEach((s) => sel.insertAdjacentHTML("beforeend", `<option value="${esc(s.id)}">${esc(s.title)}</option>`));
    if (!SAMPLES.length) sel.insertAdjacentHTML("beforeend", "<option disabled>Không có mẫu trên máy này</option>");
  } catch (e) { /* samples are optional */ }
})();
