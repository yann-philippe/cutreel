"use strict";

/* ------------------------------------------------------------ utilitaires */
const $ = (s, r = document) => r.querySelector(s);

function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  let value;
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "class") e.className = v;
    else if (k === "value") value = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const c of kids.flat()) {
    if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
  if (value !== undefined) e.value = value;
  return e;
}

function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    let m = r.statusText;
    try { const j = await r.json(); m = j.error || m; } catch (_) { /* pas de JSON */ }
    const e = new Error(m);
    e.status = r.status;
    throw e;
  }
  if (r.status === 204) return null;
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r;
}
const sendJSON = (method) => (p, body) =>
  api(p, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const post = sendJSON("POST");
const patch = sendJSON("PATCH");

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add("hidden"), 5000);
}

function setBar(bar, frac, text) {
  bar.firstElementChild.style.width = Math.round(frac * 100) + "%";
  bar.lastElementChild.textContent = text || "";
}

const fmtNum = (v, item) => {
  const x = Number(v);
  const dec = item.step && item.step < 0.1 ? 2 : (item.step && item.step < 1 ? 1 : 0);
  return x.toFixed(dec) + (item.unit || "");
};

/* ------------------------------------------------------------ options */
const LABELS = {
  format: [["9:16", "9:16 (Reels, TikTok)"], ["1:1", "1:1 (carré)"], ["4:5", "4:5 (portrait)"], ["16:9", "16:9 (paysage)"]],
  fps: [[24, "24"], [30, "30"], [60, "60"]],
  fit: [["cover", "Remplir (recadre)"], ["contain", "Ajuster (fond flou)"]],
  entry: [["pop", "Pop"], ["zoom", "Zoom arrière"], ["slide", "Glissé"], ["fade", "Fondu"], ["flash", "Flash"], ["cut", "Cut sec"]],
  entry_dir: [["bottom", "depuis le bas"], ["top", "depuis le haut"], ["left", "depuis la gauche"], ["right", "depuis la droite"]],
  reveal: [["iris", "Iris depuis le sujet"], ["fade", "Fondu"], ["up", "Balayage vers le haut"], ["down", "Balayage vers le bas"], ["left", "Balayage vers la gauche"], ["right", "Balayage vers la droite"], ["cut", "Cut sec"]],
  ramp_mode: [["none", "Aucune"], ["accel", "Accélération globale"], ["decel", "Décélération globale"]],
  ramp_curve: [["expo", "Progressive (expo)"], ["linear", "Linéaire"]],
};

const GROUPS = [
  { t: "Sortie", items: [
    { k: "format", l: "Format", type: "select", o: "format" },
    { k: "fps", l: "Images/s", type: "select", o: "fps", num: true },
    { k: "fit", l: "Cadrage", type: "select", o: "fit" },
  ] },
  { t: "Rythme", items: [
    { k: "cut_dur", l: "Sujet affiché", type: "range", min: 0.1, max: 3, step: 0.05, unit: " s" },
    { k: "reveal_dur", l: "Révélation fond", type: "range", min: 0, max: 3, step: 0.05, unit: " s" },
    { k: "hold_dur", l: "Pause photo", type: "range", min: 0, max: 3, step: 0.05, unit: " s" },
    { k: "intro_dur", l: "Photo départ", type: "range", min: 0, max: 5, step: 0.1, unit: " s" },
    { k: "end_hold", l: "Photo finale", type: "range", min: 0, max: 10, step: 0.1, unit: " s" },
    { k: "loop", l: "Boucle sur photo 1", type: "check" },
  ] },
  { t: "Vitesse globale", items: [
    { k: "ramp_mode", l: "Rampe", type: "select", o: "ramp_mode" },
    { k: "ramp_factor", l: "Facteur", type: "range", min: 1, max: 8, step: 0.1, unit: "x" },
    { k: "ramp_curve", l: "Courbe", type: "select", o: "ramp_curve" },
    { k: "target_duration", l: "Durée (0=libre)", type: "number", min: 0, max: 600, step: 0.5, unit: "s" },
  ], extra: "target" },
  { t: "Effets", items: [
    { k: "entry", l: "Entrée sujet", type: "select", o: "entry" },
    { k: "entry_dir", l: "Direction glissé", type: "select", o: "entry_dir" },
    { k: "reveal", l: "Révélation fond", type: "select", o: "reveal" },
  ] },
  { t: "Contour du détourage", items: [
    { k: "grow", l: "Contour", type: "range", min: -10, max: 10, step: 0.5, unit: " px" },
    { k: "feather", l: "Adoucissement", type: "range", min: 0, max: 10, step: 0.5, unit: " px" },
    { k: "shadow", l: "Ombre portée", type: "range", min: 0, max: 1, step: 0.05 },
  ] },
  { t: "Détourage IA", custom: "modelbox" },
  { t: "Audio", custom: "audiobox" },
];

/* ------------------------------------------------------------ état */
let S = null;
let rev = 0;
const ctl = {};

function applyState(st, { list = true, settings = true } = {}) {
  S = st;
  rev++;
  if (list) renderList();
  if (settings) syncSettings();
  renderTimeline();
  renderModelBox();
  updateAspect();
  showFrame();
}

async function refresh() {
  applyState(await api("/api/state"));
  renderAudio();
}

function updateAspect() {
  const [a, b] = S.settings.format.split(":");
  $("#stage").style.aspectRatio = `${a} / ${b}`;
  $("#stage").classList.toggle("has", S.photos.length > 0);
}

/* ------------------------------------------------------------ réglages */
const pending = {};
const flushSettings = debounce(async () => {
  const d = { ...pending };
  for (const k in pending) delete pending[k];
  try { applyState(await patch("/api/settings", d), { list: false, settings: false }); }
  catch (e) { toast(e.message); }
}, 220);

function setSetting(k, v) {
  S.settings[k] = v;
  pending[k] = v;
  updateAspect();
  flushSettings();
}

function buildSettings() {
  const root = $("#settings");
  for (const g of GROUPS) {
    const box = h("div", { class: "group" }, h("h3", {}, g.t));
    if (g.custom) {
      box.append(h("div", { id: g.custom }));
    } else {
      for (const it of g.items) box.append(control(it));
      if (g.extra === "target") {
        box.append(h("button", { id: "btn-fit-audio", onclick: fitToAudio }, "Caler sur la durée de l'audio"));
      }
    }
    root.append(box);
  }
}

function control(it) {
  const id = "s_" + it.k;
  if (it.type === "check") {
    const cb = h("input", { id, type: "checkbox" });
    cb.addEventListener("change", () => setSetting(it.k, cb.checked));
    ctl[it.k] = { input: cb, item: it };
    return h("label", { class: "row sel" }, h("span", {}, it.l), cb);
  }
  if (it.type === "select") {
    const sel = h("select", {
      id,
      onchange: () => setSetting(it.k, it.num ? Number(sel.value) : sel.value),
    }, LABELS[it.o].map(([v, l]) => h("option", { value: v }, l)));
    ctl[it.k] = { input: sel, item: it };
    return h("label", { class: "row sel" }, h("span", {}, it.l), sel);
  }
  const out = h("output", {});
  const input = h("input", { id, type: it.type, min: it.min, max: it.max, step: it.step });
  input.addEventListener("input", () => {
    if (it.type === "range") out.textContent = fmtNum(input.value, it);
    if (input.value !== "") setSetting(it.k, Number(input.value));
  });
  ctl[it.k] = { input, out, item: it };
  if (it.type === "number") {
    return h("label", { class: "row sel" }, h("span", {}, it.l), h("span", { style: "display:flex;gap:6px;align-items:center" }, input, h("span", { class: "hint" }, it.unit)));
  }
  return h("label", { class: "row" }, h("span", {}, it.l), input, out);
}

function syncSettings() {
  for (const [k, c] of Object.entries(ctl)) {
    if (c.item.type === "check") { c.input.checked = !!S.settings[k]; continue; }
    c.input.value = S.settings[k];
    if (c.out) c.out.textContent = fmtNum(S.settings[k], c.item);
  }
}

function fitToAudio() {
  const a = S.audio;
  if (!a || !a.duration) { toast("Importe d'abord un fichier audio."); return; }
  const v = Math.max(1, Math.round((a.duration - a.start) * 10) / 10);
  setSetting("target_duration", v);
  ctl.target_duration.input.value = v;
}

/* ------------------------------------------------------------ modèle IA */
function renderModelBox() {
  const box = $("#modelbox");
  if (!box || !S) return;
  const m = S.models;
  const cur = S.settings.model;
  const opts = m.files.map((f) => [f, f]);
  if (cur !== "grabcut" && !m.files.includes(cur)) opts.push([cur, cur + " (absent)"]);
  opts.push(["grabcut", "Secours : GrabCut (qualité basique)"]);
  const sel = h("select", {
    onchange: () => { setSetting("model", sel.value); renderModelBox(); },
  }, opts.map(([v, l]) => h("option", { value: v }, l)));
  sel.value = cur;
  box.replaceChildren(h("label", { class: "row sel" }, h("span", {}, "Modèle"), sel));

  const entry = m.catalog.find((c) => c.file === cur);
  const dl = m.download;
  if (entry && !m.files.includes(cur)) {
    if (dl.state === "running" && dl.file === cur) {
      const pct = dl.total ? Math.round((dl.done / dl.total) * 100) : 0;
      box.append(h("div", { class: "hint" }, `Téléchargement ${pct}% (${Math.round(dl.done / 1048576)} Mo)`));
      setTimeout(pollModel, 800);
    } else {
      box.append(h("div", { class: "warn" }, "Modèle non installé."));
      if (dl.state === "error" && dl.file === cur) box.append(h("div", { class: "warn" }, "Échec : " + dl.error));
      box.append(h("button", { onclick: () => startModelDownload(entry.id) }, `Télécharger ${entry.label}`));
    }
  }
  box.append(h("div", { class: "hint" }, "Autre modèle (BEN2, BiRefNet...) : copie son fichier .onnx dans le dossier models/ puis recharge la page."));
}

async function startModelDownload(id) {
  try { S = await post("/api/models/download", { id }); renderModelBox(); }
  catch (e) { toast(e.message); }
}

async function pollModel() {
  try {
    const st = await api("/api/state");
    const was = S.models.download.state;
    S.models = st.models;
    renderModelBox();
    if (was === "running" && st.models.download.state === "done") toast("Modèle prêt.");
  } catch (_) { /* serveur occupé */ }
}

/* ------------------------------------------------------------ audio */
function renderAudio() {
  const box = $("#audiobox");
  if (!box || !S) return;
  const a = S.audio;
  box.replaceChildren();
  if (!a) {
    box.append(h("label", { class: "btn" }, "Choisir un fichier audio",
      h("input", { type: "file", accept: "audio/*,.mp3,.wav,.m4a,.aac,.ogg,.flac", hidden: true, onchange: uploadAudio })));
    return;
  }
  box.append(h("div", { class: "hint" }, `${a.name} - ${a.duration ? a.duration.toFixed(1) + " s" : "durée inconnue"}`));
  const row = (label, key, min, max, step) => {
    const inp = h("input", { type: "number", min, max, step, value: a[key] });
    inp.addEventListener("change", () => patchAudio({ [key]: Number(inp.value) }));
    return h("label", { class: "row sel" }, h("span", {}, label), inp);
  };
  box.append(
    row("Début extrait (s)", "start", 0, 3600, 0.5),
    row("Fondu entrée (s)", "fade_in", 0, 30, 0.1),
    row("Fondu sortie (s)", "fade_out", 0, 30, 0.1),
    row("Volume (0-2)", "volume", 0, 2, 0.05),
    h("button", { onclick: async () => { applyState(await api("/api/audio", { method: "DELETE" }), { list: false }); renderAudio(); } }, "Retirer l'audio"),
  );
}

async function patchAudio(d) {
  try { applyState(await patch("/api/audio", d), { list: false, settings: false }); }
  catch (e) { toast(e.message); }
}

async function uploadAudio(ev) {
  const f = ev.target.files[0];
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  try {
    applyState(await api("/api/audio", { method: "POST", body: fd }), { list: false });
    renderAudio();
  } catch (e) { toast(e.message); }
}

/* ------------------------------------------------------------ photos */
let dragId = null;

function renderList() {
  const ol = $("#list");
  ol.replaceChildren();
  S.photos.forEach((p, i) => ol.append(card(p, i)));
}

function card(p, i) {
  const num = (key) => h("input", {
    type: "number", min: 0, step: 0.05, placeholder: String(S.settings[key]), value: p[key] ?? "",
    onchange: (e) => patchPhoto(p.id, { [key]: e.target.value === "" ? null : Number(e.target.value) }),
  });
  const selOv = (key, o) => h("select", {
    value: p[key] ?? "",
    onchange: (e) => patchPhoto(p.id, { [key]: e.target.value === "" ? null : e.target.value }),
  }, [h("option", { value: "" }, "(global)"), ...LABELS[o].map(([v, l]) => h("option", { value: v }, l))]);

  const meta = h("div", {},
    h("div", { class: "name", title: p.name }, `${i + 1}. ${p.name}`),
    h("div", {}, h("span", { class: "badge " + (p.has_mask ? "ok" : "ko") }, p.has_mask ? "détourée" : "pas de masque"),
      i === 0 ? h("span", { class: "badge ok" }, "départ") : null),
  );
  if (i > 0) {
    const cell = (l, e) => h("label", { class: "ovc" }, h("span", {}, l), e);
    meta.append(
      h("div", { class: "ov3" }, cell("sujet (s)", num("cut_dur")), cell("fond (s)", num("reveal_dur")), cell("pause (s)", num("hold_dur"))),
      h("div", { class: "ov2" }, cell("entrée", selOv("entry", "entry")), cell("révélation", selOv("reveal", "reveal"))),
    );
  }
  const li = h("li", { draggable: true, "data-id": p.id },
    h("img", { class: "th", src: `/api/photos/${p.id}/thumb`, alt: "" }),
    meta,
    h("div", { class: "btns" },
      h("button", { onclick: () => openEditor(p.id) }, "Masque"),
      h("button", { onclick: () => segmentOne(p.id) }, "Détourer"),
      h("button", { class: "ghost", onclick: () => removePhoto(p.id) }, "Supprimer"),
    ),
  );
  li.addEventListener("dragstart", (e) => { dragId = p.id; li.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", p.id); });
  li.addEventListener("dragend", () => { dragId = null; li.classList.remove("dragging"); });
  li.addEventListener("dragover", (e) => { if (dragId) { e.preventDefault(); li.classList.add("dropat"); } });
  li.addEventListener("dragleave", () => li.classList.remove("dropat"));
  li.addEventListener("drop", async (e) => {
    li.classList.remove("dropat");
    if (!dragId || dragId === p.id) return;
    e.preventDefault();
    e.stopPropagation();
    const order = S.photos.map((x) => x.id).filter((x) => x !== dragId);
    order.splice(order.indexOf(p.id), 0, dragId);
    dragId = null;
    applyState(await post("/api/photos/reorder", { order }));
  });
  return li;
}

async function patchPhoto(id, d) {
  try { applyState(await patch(`/api/photos/${id}`, d), { list: false, settings: false }); }
  catch (e) { toast(e.message); }
}

async function removePhoto(id) {
  applyState(await api(`/api/photos/${id}`, { method: "DELETE" }));
}

const IMG_RE = /\.(jpe?g|png|webp|tiff?|bmp)$/i;

async function uploadPhotos(files) {
  const fd = new FormData();
  let n = 0;
  for (const f of files) {
    if ((f.type && f.type.startsWith("image/")) || IMG_RE.test(f.name)) { fd.append("files", f); n++; }
  }
  if (!n) { toast("Aucune image reconnue (JPEG, PNG, WebP, TIFF)."); return; }
  const bar = $("#segprog");
  bar.classList.remove("hidden");
  setBar(bar, 0.05, `Import de ${n} photo(s)...`);
  try {
    const r = await api("/api/photos", { method: "POST", body: fd });
    applyState(r.state);
    if (r.errors.length) toast(r.errors.join("\n"));
  } catch (e) { toast(e.message); }
  bar.classList.add("hidden");
  await segmentAll();
}

async function waitModel() {
  const entry = S.models.catalog.find((c) => c.file === S.settings.model);
  if (!entry) throw new Error("Modèle introuvable : choisis GrabCut ou copie le .onnx dans le dossier models/.");
  const bar = $("#segprog");
  bar.classList.remove("hidden");
  let started = false;
  for (;;) {
    const st = await api("/api/state");
    S.models = st.models;
    const d = st.models.download;
    if (st.models.files.includes(entry.file)) { renderModelBox(); return; }
    if (d.state === "running") {
      const f = d.total ? d.done / d.total : 0.02;
      setBar(bar, f, `Téléchargement du modèle IA ${Math.round(f * 100)}% (une seule fois)`);
    } else if (d.state === "error" && started) {
      renderModelBox();
      throw new Error("Téléchargement du modèle impossible : " + d.error);
    } else {
      await post("/api/models/download", { id: entry.id });
      started = true;
    }
    await new Promise((r) => setTimeout(r, 700));
  }
}

async function segRetry(id) {
  for (;;) {
    try { return await post(`/api/photos/${id}/segment`); }
    catch (e) {
      if (e.message !== "model_missing") throw e;
      await waitModel();
    }
  }
}

let segRunning = false;
async function segmentAll(force = false) {
  if (segRunning) return;
  const todo = S.photos.filter((p) => force || !p.has_mask);
  if (!todo.length) return;
  segRunning = true;
  const bar = $("#segprog");
  bar.classList.remove("hidden");
  try {
    for (let i = 0; i < todo.length; i++) {
      setBar(bar, i / todo.length, `Détourage ${i + 1}/${todo.length}`);
      const r = await segRetry(todo[i].id);
      applyState(r.state, { settings: false });
    }
  } catch (e) { toast(e.message); }
  bar.classList.add("hidden");
  segRunning = false;
}

async function segmentOne(id) {
  const bar = $("#segprog");
  bar.classList.remove("hidden");
  setBar(bar, 0.5, "Détourage...");
  try { applyState((await segRetry(id)).state, { settings: false }); }
  catch (e) { toast(e.message); }
  bar.classList.add("hidden");
}

/* ------------------------------------------------------------ aperçu */
const scrub = $("#scrub");
let frameBusy = false;
let frameWanted = false;

function showFrame() {
  const img = $("#frame");
  const vid = $("#video");
  vid.hidden = true;
  vid.pause();
  img.hidden = false;
  $("#tlabel").textContent = `${(+scrub.value).toFixed(2)} / ${S.timeline.total.toFixed(2)} s`;
  if (!S.photos.length) { img.removeAttribute("src"); return; }
  if (frameBusy) { frameWanted = true; return; }
  frameBusy = true;
  frameWanted = false;
  img.onload = img.onerror = () => { frameBusy = false; if (frameWanted) showFrame(); };
  img.src = `/api/frame?t=${scrub.value}&v=${rev}`;
}

function seek(t) {
  scrub.value = t;
  showFrame();
}

function renderTimeline() {
  const T = S.timeline;
  const bar = $("#tlbar");
  bar.replaceChildren();
  for (const sg of T.segs) {
    bar.append(h("i", {
      class: "seg " + sg.kind, style: `flex:${sg.dur}`,
      title: `${sg.kind} - photo ${sg.k + 1} - ${sg.dur.toFixed(2)} s`,
      onclick: () => seek(sg.t0 + sg.dur * 0.5),
    }));
  }
  scrub.max = Math.max(0.01, T.total).toFixed(2);
  if (parseFloat(scrub.value) > T.total) scrub.value = T.total;
}

/* ------------------------------------------------------------ rendu */
let jobId = null;

async function runRender(mode) {
  $("#btn-preview").disabled = $("#btn-export").disabled = true;
  $("#btn-cancel").classList.remove("hidden");
  $("#result").replaceChildren();
  const bar = $("#jobprog");
  bar.classList.remove("hidden");
  setBar(bar, 0, "Démarrage...");
  try {
    jobId = (await post("/api/render", { mode })).job;
  } catch (e) {
    toast(e.message);
    endJob();
    return;
  }
  const poll = async () => {
    let j;
    try { j = await api(`/api/jobs/${jobId}`); } catch (e) { toast(e.message); endJob(); return; }
    setBar(bar, j.progress, `${mode === "preview" ? "Aperçu" : "Export"} ${Math.round(j.progress * 100)}%`);
    if (j.state === "queued" || j.state === "running") { setTimeout(poll, 350); return; }
    endJob();
    if (j.state === "error") { toast("Erreur de rendu : " + j.message); return; }
    if (j.state === "cancelled") { toast("Rendu annulé."); return; }
    if (mode === "preview") {
      const vid = $("#video");
      $("#frame").hidden = true;
      vid.hidden = false;
      vid.src = `/api/output/${j.result}?v=${Date.now()}`;
      vid.play().catch(() => {});
    } else {
      $("#result").append(
        "Terminé : ",
        h("a", { href: `/api/output/${j.result}`, download: j.result }, "télécharger " + j.result),
        h("div", { class: "hint" }, "Copie aussi dans DATA/output/" + j.result),
      );
    }
  };
  poll();
}

function endJob() {
  $("#btn-preview").disabled = $("#btn-export").disabled = false;
  $("#btn-cancel").classList.add("hidden");
  $("#jobprog").classList.add("hidden");
  jobId = null;
}

/* ------------------------------------------------------------ éditeur de masque */
const ED = { id: null, w: 0, h: 0, z: 1, tx: 0, ty: 0, undo: [], drawing: false, panning: false, last: null, space: false };
const edView = () => $("#ed-view");
const edTool = () => document.querySelector("input[name=tool]:checked").value;

function loadImage(src) {
  return new Promise((res, rej) => {
    const im = new Image();
    im.onload = () => res(im);
    im.onerror = () => rej(new Error("image illisible"));
    im.src = src;
  });
}

function edApplyTransform() {
  $("#ed-stage").style.transform = `translate(${ED.tx}px, ${ED.ty}px) scale(${ED.z})`;
}

async function openEditor(id) {
  const ph = S.photos.find((p) => p.id === id);
  if (!ph) return;
  ED.id = id;
  ED.undo = [];
  $("#ed-title").textContent = ph.name;
  $("#editor").classList.remove("hidden");
  const img = await loadImage(`/api/photos/${id}/image?v=${Date.now()}`);
  const sc = Math.min(1, 1400 / Math.max(img.naturalWidth, img.naturalHeight));
  ED.w = Math.round(img.naturalWidth * sc);
  ED.h = Math.round(img.naturalHeight * sc);
  for (const c of [$("#ed-img"), $("#ed-mask")]) { c.width = ED.w; c.height = ED.h; }
  $("#ed-stage").style.width = ED.w + "px";
  $("#ed-stage").style.height = ED.h + "px";
  $("#ed-img").getContext("2d").drawImage(img, 0, 0, ED.w, ED.h);
  await edLoadMask(ph.has_mask);
  const vr = edView().getBoundingClientRect();
  ED.z = Math.min(vr.width / ED.w, vr.height / ED.h) * 0.97;
  ED.tx = (vr.width - ED.w * ED.z) / 2;
  ED.ty = (vr.height - ED.h * ED.z) / 2;
  edApplyTransform();
}

async function edLoadMask(hasMask) {
  const mc = $("#ed-mask").getContext("2d");
  mc.fillStyle = "#000";
  mc.fillRect(0, 0, ED.w, ED.h);
  if (!hasMask) return;
  try {
    const m = await loadImage(`/api/photos/${ED.id}/mask?v=${Date.now()}`);
    mc.drawImage(m, 0, 0, ED.w, ED.h);
  } catch (_) { /* masque absent */ }
}

function edPush() {
  ED.undo.push($("#ed-mask").getContext("2d").getImageData(0, 0, ED.w, ED.h));
  if (ED.undo.length > 20) ED.undo.shift();
}

function edUndo() {
  const s = ED.undo.pop();
  if (s) $("#ed-mask").getContext("2d").putImageData(s, 0, 0);
}

function edPoint(e) {
  const r = $("#ed-mask").getBoundingClientRect();
  return [((e.clientX - r.left) / r.width) * ED.w, ((e.clientY - r.top) / r.height) * ED.h];
}

function edStroke(a, b) {
  const c = $("#ed-mask").getContext("2d");
  c.strokeStyle = edTool() === "add" ? "#fff" : "#000";
  c.lineWidth = Number($("#ed-size").value);
  c.lineCap = "round";
  c.lineJoin = "round";
  c.beginPath();
  c.moveTo(a[0], a[1]);
  c.lineTo(b[0], b[1]);
  c.stroke();
}

function edCursor(e) {
  const cur = $("#ed-cursor");
  const d = Number($("#ed-size").value) * ED.z;
  cur.style.display = "block";
  cur.style.width = cur.style.height = d + "px";
  cur.style.left = e.clientX + "px";
  cur.style.top = e.clientY + "px";
  cur.classList.toggle("erase", edTool() === "erase");
}

function closeEditor() {
  $("#editor").classList.add("hidden");
  $("#ed-cursor").style.display = "none";
  ED.id = null;
}

function initEditor() {
  const v = edView();
  v.addEventListener("pointerdown", (e) => {
    if (e.button === 1 || e.altKey || ED.space) {
      ED.panning = true; ED.last = [e.clientX, e.clientY]; v.setPointerCapture(e.pointerId); return;
    }
    if (e.button !== 0) return;
    edPush();
    ED.drawing = true;
    v.setPointerCapture(e.pointerId);
    const p = edPoint(e);
    ED.last = p;
    edStroke(p, p);
  });
  v.addEventListener("pointermove", (e) => {
    edCursor(e);
    if (ED.panning) {
      ED.tx += e.clientX - ED.last[0]; ED.ty += e.clientY - ED.last[1];
      ED.last = [e.clientX, e.clientY];
      edApplyTransform();
    } else if (ED.drawing) {
      const p = edPoint(e);
      edStroke(ED.last, p);
      ED.last = p;
    }
  });
  const up = () => { ED.drawing = false; ED.panning = false; };
  v.addEventListener("pointerup", up);
  v.addEventListener("pointercancel", up);
  v.addEventListener("pointerleave", () => { $("#ed-cursor").style.display = "none"; });
  v.addEventListener("wheel", (e) => {
    e.preventDefault();
    const f = e.deltaY < 0 ? 1.15 : 1 / 1.15;
    const nz = Math.min(20, Math.max(0.05, ED.z * f));
    const r = v.getBoundingClientRect();
    const px = e.clientX - r.left;
    const py = e.clientY - r.top;
    ED.tx = px - (px - ED.tx) * (nz / ED.z);
    ED.ty = py - (py - ED.ty) * (nz / ED.z);
    ED.z = nz;
    edApplyTransform();
    edCursor(e);
  }, { passive: false });

  document.addEventListener("keydown", (e) => {
    if ($("#editor").classList.contains("hidden")) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); edUndo(); }
    else if (e.key.toLowerCase() === "x" && !e.ctrlKey && !e.metaKey) {
      const r = document.querySelector(`input[name=tool]:not(:checked)`);
      if (r) r.checked = true;
    } else if (e.code === "Space") { ED.space = true; e.preventDefault(); }
    else if (e.key === "Escape") closeEditor();
  });
  document.addEventListener("keyup", (e) => { if (e.code === "Space") ED.space = false; });

  $("#ed-undo").onclick = edUndo;
  $("#ed-cancel").onclick = closeEditor;
  $("#ed-all").onclick = () => { edPush(); const c = $("#ed-mask").getContext("2d"); c.fillStyle = "#fff"; c.fillRect(0, 0, ED.w, ED.h); };
  $("#ed-none").onclick = () => { edPush(); const c = $("#ed-mask").getContext("2d"); c.fillStyle = "#000"; c.fillRect(0, 0, ED.w, ED.h); };
  $("#ed-ai").onclick = async () => {
    edPush();
    $("#ed-ai").disabled = true;
    try {
      const r = await segRetry(ED.id);
      applyState(r.state, { settings: false });
      await edLoadMask(true);
    } catch (e) { toast(e.message); }
    $("#segprog").classList.add("hidden");
    $("#ed-ai").disabled = false;
  };
  $("#ed-save").onclick = () => {
    $("#ed-mask").toBlob(async (blob) => {
      try {
        applyState(await api(`/api/photos/${ED.id}/mask`, { method: "POST", headers: { "Content-Type": "image/png" }, body: blob }), { settings: false });
        closeEditor();
      } catch (e) { toast(e.message); }
    }, "image/png");
  };
}

/* ------------------------------------------------------------ init */
async function init() {
  buildSettings();
  initEditor();

  $("#file-photos").addEventListener("change", (e) => { uploadPhotos(e.target.files); e.target.value = ""; });
  $("#btn-segall").onclick = () => segmentAll(true);
  scrub.addEventListener("input", showFrame);
  $("#btn-preview").onclick = () => runRender("preview");
  $("#btn-export").onclick = () => runRender("final");
  $("#btn-cancel").onclick = () => { if (jobId) post(`/api/jobs/${jobId}/cancel`); };
  $("#btn-new").onclick = async () => {
    if (!confirm("Effacer le projet en cours (photos, masques, audio) ?")) return;
    applyState(await post("/api/project/reset"));
    renderAudio();
    $("#result").replaceChildren();
  };

  const drop = $("#drop");
  document.addEventListener("dragover", (e) => { if (!dragId) { e.preventDefault(); drop.classList.add("over"); } });
  document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) drop.classList.remove("over"); });
  document.addEventListener("drop", (e) => {
    drop.classList.remove("over");
    if (dragId) return;
    e.preventDefault();
    if (e.dataTransfer && e.dataTransfer.files.length) uploadPhotos(e.dataTransfer.files);
  });

  await refresh();
  $("#ver").textContent = "v" + S.app_version;
}

init().catch((e) => toast("Erreur d'initialisation : " + e.message));
