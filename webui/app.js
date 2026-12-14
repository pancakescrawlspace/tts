// Text-to-speech web interface. Talks to webui.py; no build step, no libraries.
"use strict";

// ---------- helpers ----------
const $ = (sel, el = document) => el.querySelector(sel);

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (k === "checked" || k === "disabled" || k === "selected" || k === "hidden") el[k] = !!v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid === undefined || kid === null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-TTS-UI": "1" },
    body: JSON.stringify(body),
  };
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok || data.error) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}

async function upload(file, name) {
  const r = await fetch(`/api/upload?name=${encodeURIComponent(name || file.name || "upload")}`, {
    method: "POST", headers: { "X-TTS-UI": "1" }, body: file,
  });
  const data = await r.json();
  if (!r.ok || data.error) throw new Error(data.error || `upload failed (HTTP ${r.status})`);
  return data.path;
}

function toast(msg, bad = false) {
  const t = h("div", { class: "toast" + (bad ? " bad" : ""), text: msg });
  $("#toasts").append(t);
  setTimeout(() => t.remove(), bad ? 9000 : 4000);
}

const fileUrl = (p) => "/files/" + p.split("/").map(encodeURIComponent).join("/");
const fmtDur = (s) => s == null ? "" : s < 60 ? `${s.toFixed(1)} s` :
  s < 3600 ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")} min` :
  `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`;
const fmtSize = (b) => b < 1e6 ? `${Math.round(b / 1e3)} kB` : `${(b / 1e6).toFixed(1)} MB`;
const fmtTime = (t) => {
  const d = new Date(t * 1000), now = new Date();
  const hm = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === now.toDateString() ? hm : `${d.toLocaleDateString([], { month: "short", day: "numeric" })} ${hm}`;
};

function field(label, control, hint) {
  return h("div", { class: "field" }, h("label", { text: label }),
    h("div", {}, control, hint ? h("div", { class: "hint", text: hint }) : null));
}

function fieldOpt(name, label, control, hint) {
  const f = field(label, control, hint);
  f.dataset.opt = name;
  return f;
}

function select(options, value, attrs = {}) {
  // options: [{value, label, disabled, group}]
  const sel = h("select", attrs);
  const groups = {};
  for (const o of options) {
    const opt = h("option", { value: o.value, text: o.label, disabled: o.disabled });
    if (o.group) {
      if (!groups[o.group]) { groups[o.group] = h("optgroup", { label: o.group }); sel.append(groups[o.group]); }
      groups[o.group].append(opt);
    } else sel.append(opt);
  }
  if (value !== undefined && options.some((o) => o.value === value && !o.disabled)) sel.value = value;
  return sel;
}

function range(min, max, stepv, value, fmt = (v) => v) {
  const input = h("input", { type: "range", min, max, step: stepv, value });
  const out = h("span", { class: "range-out", text: fmt(Number(value)) });
  input.addEventListener("input", () => { out.textContent = fmt(Number(input.value)); });
  const wrap = h("span", {}, input, out);
  wrap.input = input;
  return wrap;
}

function audio(path, preload = "none") {
  const ext = path.split(".").pop().toLowerCase();
  if (ext === "mp4") return h("video", { controls: true, preload, src: fileUrl(path) });
  return h("audio", { controls: true, preload, src: fileUrl(path) });
}

const remember = (key, obj) => localStorage.setItem("tts:" + key, JSON.stringify(obj));
const recall = (key) => { try { return JSON.parse(localStorage.getItem("tts:" + key)) || {}; } catch { return {}; } };

// ---------- state ----------
let CAT = null;
const LANGS = [["en", "English"], ["nl", "Dutch"], ["de", "German"], ["fr", "French"], ["es", "Spanish"],
  ["it", "Italian"], ["pt", "Portuguese"], ["pl", "Polish"], ["tr", "Turkish"], ["ru", "Russian"], ["cs", "Czech"],
  ["ar", "Arabic"], ["zh-cn", "Chinese"], ["hu", "Hungarian"], ["ko", "Korean"], ["ja", "Japanese"], ["hi", "Hindi"]];
const engineById = (id) => CAT.engines.find((e) => e.id === id);
const refVoice = (id) => CAT.voices.ref.find((v) => v.id === id);

// ---------- engine + voice + options (Speak and Audiobook) ----------
function engineBlock(book, saved) {
  const root = h("div");
  const engines = CAT.engines.filter((e) => !book || e.book);
  const engSel = select(engines.map((e) => ({
    value: e.id, group: e.group, label: e.label + (e.cached ? "" : "  (not downloaded yet)"),
  })), saved.engine || (book ? "voxcpm2" : "kokoro"));
  const info = h("div");
  const voiceArea = h("div");
  const optArea = h("div");
  root.append(field("Engine", engSel), info, voiceArea, optArea);
  const voiceMemory = { ...(saved.voices || {}) };
  let getters = {};
  let syncVoice = null;      // re-applied once the options exist

  function badges(e) {
    const pub = e.publish === "yes";
    return h("div", { class: "badges" },
      h("span", { class: "badge", text: e.licence }),
      h("span", { class: "badge " + (pub ? "ok" : "warn"), text: pub ? "may be published" : "publishing: " + e.publish }),
      h("span", { class: "badge " + (e.cached ? "ok" : "warn"), text: e.cached ? "on disk" : "downloads on first use" }));
  }

  function refOptions(e) {
    return CAT.voices.ref.map((v) => {
      const blocked = !v.ok || (v.engines && !v.engines.includes(e.id));
      const why = !v.ok ? " (files missing)" : blocked ? ` (${v.engines.map((x) => engineById(x)?.label || x).join(", ")} only)` : "";
      return { value: v.id, label: `${v.name}${v.private ? " · private" : ""}${v.duration ? ` · ${v.duration.toFixed(0)} s` : ""}${why}`, disabled: blocked };
    });
  }

  function refDetails(id) {
    const v = refVoice(id);
    if (!v) return h("div");
    return h("div", { class: "stack" },
      v.private ? h("div", { class: "callout", text: "Private listening only: a real person who hasn't consented. Never share or publish anything made with this voice." }) : null,
      h("div", { class: "note", text: v.about }),
      h("details", {}, h("summary", { text: "Reference recording and transcript" }),
        v.ok ? audio(v.wav) : null, h("div", { class: "note", text: v.transcript })));
  }

  function buildVoice(e) {
    voiceArea.replaceChildren();
    getters = {};
    const kind = e.voices;
    const mem = voiceMemory[e.id];
    if (kind === "ref") {
      const opts = refOptions(e);
      const first = opts.find((o) => !o.disabled);
      const sel = select(opts, mem || (book ? "british_elder" : "me") || first?.value);
      if (sel.selectedOptions[0]?.disabled && first) sel.value = first.value;
      const det = h("div");
      const upd = () => { det.replaceChildren(refDetails(sel.value)); voiceMemory[e.id] = sel.value; };
      sel.addEventListener("change", upd); upd();
      voiceArea.append(field("Voice", h("div", {}, sel, det), "Reference voices: manage them in the Voices tab."));
      getters.ref = () => sel.value;
    } else if (kind === "xtts") {
      const kindSel = select([{ value: "speaker", label: "Built-in speaker" }, { value: "ref", label: "Clone a reference voice" }], mem?.kind || "speaker");
      const spk = select(CAT.voices.xtts.map((s) => ({ value: s, label: s })), mem?.speaker || "Ana Florence");
      const ref = select(refOptions(e), mem?.ref || "me");
      const det = h("div");
      const upd = () => {
        spk.hidden = kindSel.value !== "speaker"; ref.hidden = kindSel.value === "speaker";
        const pace = optArea.querySelector('[data-opt="tempo"]');   // a pace only for a reference
        if (pace) pace.hidden = kindSel.value === "speaker";
        det.replaceChildren(kindSel.value === "speaker" ? "" : refDetails(ref.value));
        voiceMemory[e.id] = { kind: kindSel.value, speaker: spk.value, ref: ref.value };
      };
      [kindSel, spk, ref].forEach((x) => x.addEventListener("change", upd)); upd();
      syncVoice = upd;
      voiceArea.append(field("Voice", h("div", { class: "stack" }, kindSel, spk, ref, det)));
      getters.voice_kind = () => kindSel.value;
      getters.voice = () => spk.value;
      getters.ref = () => ref.value;
    } else {
      let opts;
      if (kind === "kokoro") opts = CAT.voices.kokoro.map((v) => ({ value: v.id, label: `${v.id} · ${v.about}${v.cached ? "" : " (download)"}` }));
      else opts = (CAT.voices[kind] || []).map((v) => ({ value: v, label: v }));
      const defaults = { kokoro: "am_onyx", piper: "en_US-lessac-medium", phonon: "us_russell", voxtral: "neutral_male" };
      const sel = select(opts, mem || defaults[kind]);
      sel.addEventListener("change", () => { voiceMemory[e.id] = sel.value; });
      voiceArea.append(field("Voice", sel, kind === "phonon" ? "Phonon's open model can't clone; these are its preset voices." : null));
      getters.voice = () => sel.value;
    }
  }

  function buildOptions(e) {
    optArea.replaceChildren();
    const s = saved.options || {};
    if (e.speed) {
      const r = range(0.5, 1.5, 0.05, s.speed ?? 1, (v) => v.toFixed(2) + "×");
      optArea.append(field("Speed", r, e.id === "kokoro" ? "0.7 read 1 Clement at about 144 wpm (am_onyx)." : null));
      getters.speed = () => Number(r.input.value);
    }
    if (e.tempo) {
      const r = range(0.6, 1.2, 0.05, s.tempo ?? 1, (v) => v.toFixed(2) + "×");
      optArea.append(fieldOpt("tempo", "Reference pace", r,
        "Clones copy the reference's pace. 0.80 slows it with sox (tempo -s): about 130 wpm, right for dense texts. Below 0.70 word endings get swallowed."));
      getters.tempo = () => Number(r.input.value);
    }
    if (e.voxmode) {
      const sel = select([
        { value: "prompt", label: "prompt: recording + transcript (closest; the audiobooks use it)" },
        { value: "ref", label: "ref: recording only" },
        { value: "both", label: "both" }], s.vox_mode || "prompt");
      optArea.append(field("Cloning mode", sel));
      getters.vox_mode = () => sel.value;
    }
    const langList = e.id === "xtts" ? LANGS.filter(([c]) => CAT.xtts_langs.includes(c)) : LANGS;
    const lang = select(langList.map(([c, n]) => ({ value: c, label: n })), s.lang || "en");
    optArea.append(field("Language", lang, e.lang ? "Of the text; this engine needs it." :
      "Of the text: used by the word check (Whisper). VoxCPM2 detects it itself."));
    getters.lang = () => lang.value;
    if (e.seed) {
      const seed = h("input", { type: "number", min: 0, value: s.seed ?? 0 });
      optArea.append(field("Seed", seed, "Another seed gives another take of the same text."));
      getters.seed = () => Number(seed.value || 0);
    }
    const st = range(1, 3, 0.25, s.stretch ?? 1, (v) => v === 1 ? "off" : v.toFixed(2) + "×");
    optArea.append(field("Longer pauses", st,
      "Lengthens the pauses the voice already makes (pause_stretch.py), without touching the speech. ×2 for the slowed British elder book."));
    getters.stretch = () => Number(st.input.value);
    if (e.id === "xtts") {
      const ok = h("input", { type: "checkbox", checked: !!s.xtts_ok });
      optArea.append(field("Licence", h("label", { class: "inline" }, ok,
        "I accept the Coqui Public Model License (non-commercial use only)")));
      getters.xtts_ok = () => ok.checked;
    }
  }

  function build() {
    const e = engineById(engSel.value);
    info.replaceChildren(h("div", { class: "field" }, h("span"), h("div", {}, h("div", { class: "note", text: e.note }), badges(e))));
    syncVoice = null;
    buildVoice(e);
    buildOptions(e);
    if (syncVoice) syncVoice();
    root.dispatchEvent(new CustomEvent("enginechange", { detail: e }));
  }
  engSel.addEventListener("change", build);
  build();

  return {
    root,
    engine: () => engSel.value,
    values() {
      const out = { engine: engSel.value };
      for (const [k, g] of Object.entries(getters)) out[k] = g();
      return out;
    },
    memory() {
      const v = this.values();
      const { engine, ...options } = v;
      return { engine, voices: voiceMemory, options };
    },
  };
}

async function submitJob(params, button) {
  if (button) button.disabled = true;
  try {
    const job = await api("/api/jobs", params);
    toast(`Queued: ${job.title}`);
    openJobs.add(job.id);
    await refreshJobs();
    return job;
  } catch (e) {
    toast(e.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

async function showCommands(params, target) {
  try {
    const r = await api("/api/jobs", { ...params, dry: true });
    target.replaceChildren(h("pre", { class: "cmds", text: r.commands.map((c) => `# ${c.label}\n${c.cmd}`).join("\n\n") }));
  } catch (e) {
    target.replaceChildren(h("div", { class: "error", text: e.message }));
  }
}

// ---------- Speak ----------
function buildSpeak() {
  const saved = recall("speak");
  const text = h("textarea", { class: "big", placeholder: "Type or paste the text to speak. A blank line starts a new paragraph (1 s pause).", value: saved.text || "" });
  const count = h("div", { class: "hint" });
  const upd = () => {
    const w = (text.value.match(/\S+/g) || []).length;
    count.textContent = w ? `${w} words: about ${fmtDur(w / 140 * 60)} of speech at 140 wpm` : "";
  };
  text.addEventListener("input", upd); upd();
  const eng = engineBlock(false, saved);
  const cmds = h("div");
  const go = h("button", { class: "btn primary", text: "Speak" });
  const params = () => ({ kind: "speak", text: text.value, ...eng.values() });
  go.addEventListener("click", async () => {
    remember("speak", { text: text.value, ...eng.memory() });
    await submitJob(params(), go);
  });
  const save = () => remember("speak", { text: text.value, ...eng.memory() });
  $("#tab-speak").onchange = save;   // forms are rebuilt when a voice is added: keep what's typed
  $("#tab-speak").oninput = save;
  $("#tab-speak").replaceChildren(
    h("h2", { text: "Speak a text" }),
    text, count,
    h("h3", { text: "Voice" }), eng.root,
    h("div", { class: "actions" }, go,
      h("button", { class: "btn", text: "Show commands", onclick: () => showCommands(params(), cmds) })),
    cmds);
}

// ---------- Audiobook ----------
function buildBook() {
  const saved = recall("book");
  const so = saved.book || {};
  // text
  const srcKind = select([{ value: "file", label: "A text in out/" }, { value: "paste", label: "Paste a text" }], so.srcKind || "file");
  const textSel = select(CAT.texts.map((t) => ({
    value: t.path,
    label: `${t.path} · ${t.sections} sections · ${t.words.toLocaleString()} words${t.speech ? " · speech file" : t.marked ? " · quotations marked" : ""}`,
  })), so.text_path || "out/pilot/1clement.txt");
  const paste = h("textarea", { class: "big", placeholder: "Title line\n\nChapter 1.\nThe text of chapter 1…\n\nChapter 2.\n…", value: so.text || "" });
  const preview = h("div");
  const previewBtn = h("button", { class: "btn small", text: "Preview" });
  previewBtn.addEventListener("click", async () => {
    try {
      const r = await api(`/api/text?path=${encodeURIComponent(textSel.value)}`);
      preview.replaceChildren(h("pre", { class: "log preview", text: r.text.slice(0, 3000) + (r.text.length > 3000 ? "\n…" : "") }));
    } catch (e) { toast(e.message, true); }
  });
  const textArea = h("div");
  const srcUpd = () => {
    textArea.replaceChildren(srcKind.value === "file" ? h("div", { class: "stack" }, h("div", { class: "row" }, textSel, previewBtn), preview) : paste);
    methodUpd();
  };
  const first = h("input", { type: "number", min: 0, value: so.first ?? 3 });

  // engine + method
  const eng = engineBlock(true, saved);
  const method = select([
    { value: "chunked", label: "Chunked: each line of a section, cut at 300 characters (as 1 Clement)" },
    { value: "speech", label: "Speech text: a line per model call, exact pauses by kind of break (as Irenaeus)" }],
    so.method || "chunked");
  const speechOpts = h("div", { class: "subform" });
  const limit = h("input", { type: "number", min: 80, max: 1000, value: so.limit ?? 300 });
  const minLen = h("input", { type: "number", min: 5, max: 200, value: so.min ?? 40 });
  const colon = select([{ value: "keep", label: "keep" }, { value: "semicolon", label: "semicolon" }, { value: "stop", label: "full stop" }], so.clause_colon || "keep");
  const rules = select([{ value: "", label: "none" }, ...CAT.rules.map((r) => ({ value: r, label: r }))], so.rules || "");
  const gapInputs = {};
  const gapRow = h("div", { class: "row" });
  for (const [k, v] of Object.entries(CAT.gaps)) {
    gapInputs[k] = h("input", { type: "number", min: 0, max: 5, step: 0.05, value: so.gaps?.[k] ?? v, style: "width:70px" });
    gapRow.append(h("label", { class: "inline small" }, k, gapInputs[k]));
  }
  speechOpts.append(
    field("Line limit", limit, "Characters per model call; longer lines are cut at the strongest break."),
    field("Shortest piece", minLen, "No cut leaves a piece shorter than this."),
    field("Clause colons", colon, "A colon that doesn't introduce a quotation: keep it, or read it as a semicolon or full stop."),
    field("Book rules", rules, "Book-specific text changes (TSV) applied first."),
    field("Silence (s)", gapRow, "After each kind of line end. Change these and run again: only the assembly is redone, lines come from the cache."));
  const methodField = field("Method", h("div", { class: "stack" }, method, speechOpts));
  function methodUpd() {
    const t = CAT.texts.find((x) => x.path === textSel.value);
    const isSpeech = srcKind.value === "file" && t?.speech;
    const vox = eng.engine() === "voxcpm2";
    methodField.hidden = !vox;
    method.disabled = isSpeech;
    if (isSpeech) method.value = "speech";
    speechOpts.hidden = !(vox && method.value === "speech") || isSpeech;
  }
  method.addEventListener("change", methodUpd);
  textSel.addEventListener("change", () => { preview.replaceChildren(); methodUpd(); });
  srcKind.addEventListener("change", srcUpd);
  eng.root.addEventListener("enginechange", methodUpd);

  // output
  const title = h("input", { type: "text", value: so.title || "", placeholder: "from the file name" });
  const artist = h("input", { type: "text", value: so.artist || "" });
  const album = h("input", { type: "text", value: so.album || "" });
  const comment = h("input", { type: "text", value: so.comment || "", placeholder: "e.g. Narrated by a synthetic voice, made with VoxCPM2 (Apache 2.0)." });
  const fmt = {};
  const fmtRow = h("div", { class: "row" });
  for (const [f, label] of [["m4b", "M4B (audiobook, chapters)"], ["mp3", "MP3 (chapters)"], ["mp4", "MP4 (one picture + audio)"]]) {
    fmt[f] = h("input", { type: "checkbox", checked: (so.formats || ["m4b"]).includes(f) });
    fmtRow.append(h("label", { class: "inline" }, fmt[f], label));
  }
  const cover = coverPicker();
  const checkWords = h("input", { type: "checkbox", checked: so.check_words ?? false });
  const checkPauses = h("input", { type: "checkbox", checked: so.check_pauses ?? false });
  const privateNote = h("div");
  const privUpd = () => {
    const v = eng.values();
    const ref = v.ref && refVoice(v.ref);
    privateNote.replaceChildren(ref?.private ? h("div", { class: "callout", text: "This voice is for private listening only: keep the audiobook and any MP4 to yourself." }) : "");
  };
  eng.root.addEventListener("change", privUpd);
  eng.root.addEventListener("enginechange", privUpd);

  const params = () => {
    const v = eng.values();
    const formats = Object.keys(fmt).filter((f) => fmt[f].checked);
    const p = {
      kind: "audiobook", ...v, first: Number(first.value || 0), method: method.value,
      limit: Number(limit.value), min: Number(minLen.value), clause_colon: colon.value, rules: rules.value,
      gaps: Object.fromEntries(Object.entries(gapInputs).map(([k, i]) => [k, Number(i.value)])),
      title: title.value, artist: artist.value, album: album.value, comment: comment.value,
      formats, cover: cover.path(), check_words: checkWords.checked, check_pauses: checkPauses.checked,
    };
    if (srcKind.value === "file") p.text_path = textSel.value; else p.text = paste.value;
    return p;
  };
  const cmds = h("div");
  const go = h("button", { class: "btn primary", text: "Make the audiobook" });
  go.addEventListener("click", async () => {
    const p = params();
    remember("book", { ...eng.memory(), book: { ...p, srcKind: srcKind.value } });
    await submitJob(p, go);
  });

  const save = () => remember("book", { ...eng.memory(), book: { ...params(), srcKind: srcKind.value } });
  $("#tab-book").onchange = save;
  $("#tab-book").oninput = save;
  $("#tab-book").replaceChildren(
    h("h2", { text: "Audiobook" }),
    h("p", { class: "note", text: "A reading text: sections separated by blank lines; a section starting with a line \"Chapter N.\" becomes chapter N, the first one without becomes \"Title\". Sections already rendered are skipped, so a stopped job resumes where it stopped." }),
    h("h3", { text: "Text" }),
    field("Source", h("div", { class: "stack" }, srcKind, textArea)),
    field("Sections", first, "Render only the first N sections, to try settings out (0 = the whole book)."),
    h("h3", { text: "Voice" }), eng.root, methodField, privateNote,
    h("h3", { text: "Output" }),
    field("Title", title), field("Author / artist", artist), field("Album", album), field("Comment", comment),
    field("Formats", fmtRow), field("Picture (MP4)", cover.root),
    h("h3", { text: "Checks (after rendering)" }),
    field("Words & voice", h("label", { class: "inline" }, checkWords, "pilot_check.py: WER from Parakeet + Whisper, clone similarity, loudness"),
      "Loads two recognisers; adds a few minutes."),
    field("Pauses", h("label", { class: "inline" }, checkPauses, "pause_check.py: where the pauses fall, by kind of punctuation")),
    h("div", { class: "actions" }, go,
      h("button", { class: "btn", text: "Show commands", onclick: () => showCommands(params(), cmds) })),
    cmds);
  srcUpd();
  privUpd();
}

function coverPicker() {
  let path = null;
  const input = h("input", { type: "file", accept: "image/*" });
  const state = h("span", { class: "hint" });
  input.addEventListener("change", async () => {
    if (!input.files[0]) return;
    state.textContent = "uploading…";
    try { path = await upload(input.files[0]); state.textContent = "ready"; }
    catch (e) { state.textContent = ""; toast(e.message, true); }
  });
  return { root: h("div", {}, input, " ", state, h("div", { class: "hint", text: "16:9 fits exactly (1280×720); other shapes get black bars." })), path: () => path };
}

// ---------- export form (job cards and library) ----------
function exportForm(source, isPrivate, onDone) {
  const fmt = {};
  const row = h("div", { class: "row" });
  for (const f of ["mp3", "m4b", "mp4"]) {
    fmt[f] = h("input", { type: "checkbox", checked: f === "mp3" });
    row.append(h("label", { class: "inline" }, fmt[f], f.toUpperCase()));
  }
  const cover = coverPicker();
  const title = h("input", { type: "text", placeholder: "title tag (optional)" });
  const artist = h("input", { type: "text", placeholder: "artist tag (optional)" });
  const comment = h("input", { type: "text", placeholder: "comment, e.g. a synthetic-voice note" });
  const go = h("button", { class: "btn primary small", text: "Export" });
  go.addEventListener("click", async () => {
    const formats = Object.keys(fmt).filter((f) => fmt[f].checked);
    const job = await submitJob({ kind: "export", source, formats, cover: cover.path(), title: title.value, artist: artist.value, comment: comment.value, private: isPrivate }, go);
    if (job && onDone) onDone();
  });
  return h("div", { class: "subform" },
    isPrivate ? h("div", { class: "callout", text: "Private voice: the exported file is for your own listening only." }) : null,
    row, h("div", { class: "stack" }, title, artist, comment), h("div", { class: "small", style: "margin-top:6px" }, "Picture for MP4: ", cover.root),
    h("div", { class: "actions" }, go));
}

// ---------- jobs panel ----------
const openJobs = new Set();
const jobDetail = {};
let jobsTimer = null;
let lastJobs = [];

function statusText(j) {
  return { queued: "queued", running: "running", done: "done", failed: "failed", cancelled: "cancelled", interrupted: "interrupted" }[j.status] || j.status;
}

async function refreshJobs() {
  let jobs;
  try { jobs = await api("/api/jobs"); } catch { return; }
  lastJobs = jobs;
  const running = jobs.find((j) => j.status === "running" && j.kind !== "live");
  const queued = jobs.filter((j) => j.status === "queued").length;
  $("#queue-status").textContent = running
    ? `Running: ${running.title.slice(0, 40)} · step ${running.step + 1}/${running.nsteps}${queued ? ` · ${queued} queued` : ""}`
    : queued ? `${queued} queued` : "Idle";
  const activeOnly = $("#jobs-active-only").checked;
  const list = $("#jobs");
  const shown = jobs.filter((j) => !activeOnly || ["queued", "running"].includes(j.status));
  const existing = new Map([...list.children].map((el) => [el.dataset.id, el]));
  const frag = [];
  for (const j of shown.slice(0, 80)) {
    let card = existing.get(j.id);
    if (!card) card = jobCard(j.id);
    updateCard(card, j);
    frag.push(card);
  }
  list.replaceChildren(...frag);
  if (!shown.length) list.append(h("p", { class: "note", text: "No jobs yet." }));
  for (const j of shown) {
    if (openJobs.has(j.id)) {
      const d = jobDetail[j.id];
      if (!d || d.status !== j.status || ["running", "queued"].includes(j.status)) await loadDetail(j.id);
    }
  }
  clearTimeout(jobsTimer);
  jobsTimer = setTimeout(refreshJobs, jobs.some((j) => ["running", "queued"].includes(j.status)) ? 2000 : 6000);
}

function jobCard(id) {
  const card = h("div", { class: "job", "data-id": id });
  const head = h("div", { class: "job-head" }, h("span", { class: "dot" }), h("span", { class: "job-title" }), h("span", { class: "job-meta" }));
  const prog = h("div", { class: "progress", hidden: true }, h("div"));
  const stepl = h("div", { class: "steplabel", hidden: true });
  const body = h("div", { class: "job-body", hidden: true });
  head.addEventListener("click", async () => {
    if (openJobs.has(id)) { openJobs.delete(id); body.hidden = true; }
    else { openJobs.add(id); body.hidden = false; await loadDetail(id); }
  });
  card.append(head, prog, stepl, body);
  return card;
}

function updateCard(card, j) {
  card.querySelector(".dot").className = "dot " + j.status;
  const t = card.querySelector(".job-title");
  t.replaceChildren(j.private ? h("span", { class: "badge private", text: "private" }) : "", j.private ? " " : "", j.title);
  t.title = j.title;
  card.querySelector(".job-meta").textContent = `${j.kind} · ${statusText(j)} · ${fmtTime(j.created)}`;
  const prog = card.querySelector(".progress"), stepl = card.querySelector(".steplabel");
  const running = j.status === "running" && j.kind !== "live";
  prog.hidden = stepl.hidden = !running;
  if (running) {
    const p = j.progress;
    prog.classList.toggle("indeterminate", !p);
    prog.firstChild.style.width = p ? `${(p[0] / p[1]) * 100}%` : "30%";
    stepl.textContent = `Step ${j.step + 1}/${j.nsteps}: ${j.step_label}${p ? ` · ${p[0]}/${p[1]}` : ""}`;
  }
  card.querySelector(".job-body").hidden = !openJobs.has(j.id);
}

async function loadDetail(id) {
  let d;
  try { d = await api(`/api/jobs/${id}`); } catch { return; }
  jobDetail[id] = d;
  const card = $(`#jobs .job[data-id="${id}"]`);
  if (!card) return;
  const body = card.querySelector(".job-body");
  // keep players that are playing, and open <details>, across refreshes
  const playing = [...body.querySelectorAll("audio,video")].some((a) => !a.paused);
  const openDetails = new Set([...body.querySelectorAll("details[open]")].map((x) => x.dataset.key));
  const sub = body.querySelector(".subform");
  if (playing || sub) { // don't disturb a player or a form; refresh only the log
    const log = body.querySelector("pre.log");
    if (log) setLog(log, d.log);
    return;
  }
  body.replaceChildren(...renderDetail(d, openDetails));
}

function setLog(pre, lines) {
  const atEnd = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 20;
  pre.textContent = lines.join("\n");
  if (atEnd) pre.scrollTop = pre.scrollHeight;
}

function renderDetail(d, openDetails) {
  const out = [];
  if (d.private) out.push(h("div", { class: "callout", text: "Made with a private voice: for your own listening only." }));
  if (d.error) out.push(h("div", { class: "error", text: d.error }));
  if (d.extra?.voice) out.push(h("div", { class: "note", text: `${engineById(d.extra.engine)?.label || d.extra.engine} · ${d.extra.voice}${d.extra.method ? ` · ${d.extra.method}` : ""}` }));
  for (const o of d.outputs) {
    const isAudio = /\.(wav|mp3|m4b|m4a|mp4)$/i.test(o.name);
    const row = h("div", { class: "output" },
      h("div", { class: "name" }, h("a", { href: fileUrl(o.path), target: "_blank", text: o.name }),
        h("span", { class: "hint" }, `  ${o.duration ? fmtDur(o.duration) + " · " : ""}${fmtSize(o.size)}`)),
      isAudio ? audio(o.path, "metadata") : null);
    if (d.kind === "design" && /take_seed\d+\.wav$/.test(o.name)) {
      const keep = h("button", { class: "btn small", text: "Keep as a voice…" });
      keep.addEventListener("click", () => keep.replaceWith(keepVoiceForm(d, o)));
      row.append(h("div", { class: "actions", style: "margin-top:4px" }, keep));
    }
    out.push(row);
  }
  if (!d.outputs.length && d.status === "done" && d.kind === "check") out.push(h("div", { class: "note", text: "The check's report is in the log below." }));
  // actions
  const acts = h("div", { class: "actions" });
  if (["queued", "running"].includes(d.status)) {
    acts.append(h("button", { class: "btn danger small", text: d.kind === "live" ? "Stop the session" : "Cancel", onclick: async () => {
      try { await api(`/api/jobs/${d.id}/cancel`, {}); refreshJobs(); } catch (e) { toast(e.message, true); }
    } }));
  } else if (d.kind !== "live") {
    acts.append(h("button", { class: "btn small", text: d.status === "done" ? "Run again" : "Resume", title: "Sections already rendered are kept", onclick: async () => {
      try { await api(`/api/jobs/${d.id}/rerun`, {}); refreshJobs(); } catch (e) { toast(e.message, true); }
    } }));
  }
  if (d.status === "done" && d.extra?.check) {
    acts.append(h("button", { class: "btn small", text: "Check words & voice", onclick: () => submitJob({ kind: "check", job: d.id }) }));
  }
  const exportable = d.outputs.find((o) => /(speech|joined|live)\.wav$/.test(o.name));
  if (d.status === "done" && exportable) {
    const b = h("button", { class: "btn small", text: "Export…" });
    b.addEventListener("click", () => b.replaceWith(exportForm(exportable.path, d.private)));
    acts.append(b);
  }
  out.push(acts);
  if (d.sections.length > 1) {
    out.push(h("details", { "data-key": "sections", open: openDetails.has("sections") },
      h("summary", { text: `Sections (${d.sections.length})` }),
      h("div", { class: "sections" }, d.sections.map((s) => h("div", { class: "section-row" },
        h("span", { text: s.name }), h("span", { class: "hint", text: fmtDur(s.duration) }), audio(s.path))))));
  }
  out.push(h("details", { "data-key": "cmds", open: openDetails.has("cmds") },
    h("summary", { text: `Commands (${d.commands.length}) · folder ${d.dir}` }),
    h("pre", { class: "cmds", text: d.commands.map((c) => `# ${c.label}\n${c.cmd}`).join("\n\n") })));
  const log = h("pre", { class: "log" });
  setLog(log, d.log);
  out.push(h("details", { "data-key": "log", open: openDetails.has("log") || d.status === "running" || d.status === "failed" || d.kind === "check" },
    h("summary", { text: "Log" }), log));
  requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });
  return out;
}

function keepVoiceForm(d, o) {
  const seed = o.name.match(/seed(\d+)/)[1];
  const name = h("input", { type: "text", placeholder: "name, e.g. British elder 2" });
  const lang = select(LANGS.map(([c, n]) => ({ value: c, label: n })), "en");
  const go = h("button", { class: "btn primary small", text: "Add to the voices" });
  go.addEventListener("click", async () => {
    go.disabled = true;
    try {
      const t = await api(`/api/text?path=${encodeURIComponent(d.extra.transcript)}`);
      const r = await api("/api/voices", {
        name: name.value || `Designed voice, seed ${seed}`, source: o.path, transcript: t.text, lang: lang.value,
        about: `designed by VoxCPM2 (seed ${seed}): "${d.extra.description}"; may be published`, private: false,
      });
      toast(`Added voice ${r.id}`);
      await reloadCatalog();
      go.closest(".subform").replaceWith(h("div", { class: "note", text: `Added as voice "${r.id}".` }));
    } catch (e) { toast(e.message, true); go.disabled = false; }
  });
  return h("div", { class: "subform" }, h("div", { class: "stack" }, name, lang), h("div", { class: "actions" }, go));
}

// ---------- Voices ----------
function buildVoices() {
  const list = h("div");
  for (const v of CAT.voices.ref) {
    const tempo = select([0.7, 0.75, 0.8, 0.85, 0.9, 1.1].map((t) => ({ value: String(t), label: `${t.toFixed(2)}×` })), "0.8", { style: "width:90px" });
    const slow = h("button", { class: "btn small", text: "Make a slowed copy" });
    slow.addEventListener("click", async () => {
      slow.disabled = true;
      try { const r = await api("/api/voices/slow", { voice: v.id, tempo: Number(tempo.value) }); toast(`Added voice ${r.id}`); await reloadCatalog(); }
      catch (e) { toast(e.message, true); slow.disabled = false; }
    });
    list.append(h("div", { class: "card" },
      h("div", { class: "card-head" }, h("span", { class: "card-title", text: v.name }), h("span", { class: "mono hint", text: v.id })),
      h("div", { class: "badges" },
        v.private ? h("span", { class: "badge private", text: "private listening only" }) : h("span", { class: "badge ok", text: "yours to use" }),
        v.lang ? h("span", { class: "badge", text: v.lang }) : null,
        v.duration ? h("span", { class: "badge", text: `${v.duration.toFixed(1)} s` }) : null,
        v.engines ? h("span", { class: "badge warn", text: `${v.engines.map((e) => engineById(e)?.label || e).join(", ")} only` }) : null,
        v.ok ? null : h("span", { class: "badge bad", text: "files missing" })),
      h("div", { class: "note", text: v.about }),
      v.ok ? audio(v.wav) : null,
      h("details", {}, h("summary", { text: "Transcript" }), h("div", { class: "note", text: v.transcript })),
      v.ok ? h("div", { class: "row", style: "margin-top:6px" }, h("span", { class: "hint", text: "Pace:" }), tempo, slow,
        h("span", { class: "hint", text: "sox tempo -s; the transcript stays the same" })) : null));
  }

  // add a voice
  const modes = { upload: "Upload a recording", record: "Record here", design: "Design with VoxCPM2" };
  const sub = h("div", { class: "subtabs" });
  const area = h("div");
  let mode = "upload";
  const draw = () => {
    sub.replaceChildren(...Object.entries(modes).map(([k, label]) => h("button", { "aria-selected": String(k === mode), text: label, onclick: () => { mode = k; draw(); } })));
    area.replaceChildren(mode === "design" ? designForm() : addForm(mode === "record"));
  };
  draw();

  $("#tab-voices").replaceChildren(
    h("h2", { text: "Reference voices" }),
    h("p", { class: "note" }, "For the cloning engines (VoxCPM2, OmniVoice, Audio8, Drama 3, XTTS-v2). Listed in ", h("code", { text: "reference_voices.toml" }),
      ". Preset voices (Kokoro, Piper, Phonon, Voxtral) are chosen in the Speak tab."),
    list,
    h("h3", { text: "Add a voice" }), sub, area,
    h("div", { class: "callout info" }, "The Live tab's VoxCPM2 voices are a separate allow-list, ", h("code", { text: "clone_voices.toml" }),
      ": real-time text may come from other programs, so only the voices in that file can be spoken there. Edit it to add one."));
}

function addForm(recording) {
  const name = h("input", { type: "text", placeholder: "e.g. Me (English reading)" });
  const lang = select(LANGS.map(([c, n]) => ({ value: c, label: n })), "en");
  const transcript = h("textarea", { placeholder: "The exact words of the recording" });
  const priv = h("input", { type: "checkbox" });
  const about = h("input", { type: "text", placeholder: "where it comes from (optional)" });
  const fileIn = h("input", { type: "file", accept: "audio/*" });
  let blob = null, blobName = null;
  const recArea = h("div");
  if (recording) {
    transcript.value = CAT.design.text;
    let rec = null, chunks = [], t0 = 0, timer = null;
    const btn = h("button", { class: "btn", text: "● Record" });
    const status = h("span", { class: "hint" });
    const playback = h("div");
    btn.addEventListener("click", async () => {
      if (rec && rec.state === "recording") { rec.stop(); return; }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
        rec = new MediaRecorder(stream);
        chunks = [];
        rec.ondataavailable = (e) => chunks.push(e.data);
        rec.onstop = () => {
          stream.getTracks().forEach((t) => t.stop());
          clearInterval(timer);
          blob = new Blob(chunks, { type: rec.mimeType });
          blobName = "recording." + (rec.mimeType.includes("mp4") ? "m4a" : rec.mimeType.includes("ogg") ? "ogg" : "webm");
          btn.textContent = "● Record again";
          status.textContent = `${((Date.now() - t0) / 1000).toFixed(1)} s recorded`;
          playback.replaceChildren(h("audio", { controls: true, src: URL.createObjectURL(blob) }));
        };
        rec.start();
        t0 = Date.now();
        btn.textContent = "■ Stop";
        timer = setInterval(() => { status.replaceChildren(h("span", { class: "rec-dot" }), ` ${((Date.now() - t0) / 1000).toFixed(0)} s`); }, 250);
      } catch (e) { toast(`Microphone: ${e.message}`, true); }
    });
    recArea.append(field("Recording", h("div", {}, h("div", { class: "row" }, btn, status), playback),
      "Read the transcript below aloud, calmly, in a quiet room: 10–30 s is plenty. Edit the transcript if you change the text."));
  } else {
    recArea.append(field("Recording", fileIn, "WAV, MP3, M4A…: 10–30 s of clean speech, no music or background noise."));
  }
  const go = h("button", { class: "btn primary", text: "Add the voice" });
  go.addEventListener("click", async () => {
    const file = recording ? blob : fileIn.files[0];
    if (!file) return toast(recording ? "Record something first" : "Choose a recording", true);
    go.disabled = true;
    try {
      const path = await upload(file, recording ? blobName : file.name);
      const r = await api("/api/voices", { name: name.value, source: path, transcript: transcript.value, lang: lang.value, about: about.value, private: priv.checked });
      toast(`Added voice ${r.id} (${r.duration.toFixed(1)} s)`);
      await reloadCatalog();
    } catch (e) { toast(e.message, true); }
    go.disabled = false;
  });
  return h("div", {}, recArea,
    field("Transcript", transcript, "Exactly what is said: VoxCPM2's prompt mode and Drama 3 use it."),
    field("Name", name), field("Language", lang), field("About", about),
    field("Consent", h("label", { class: "inline" }, priv, "This is a real person who hasn't consented"),
      "Marks the voice private (listening only) and restricts it to VoxCPM2."),
    h("div", { class: "actions" }, go));
}

function designForm() {
  const desc = h("textarea", { placeholder: CAT.design.description, value: CAT.design.description });
  const text = h("textarea", { value: CAT.design.text });
  const seeds = h("input", { type: "text", value: "0,1,2" });
  const go = h("button", { class: "btn primary", text: "Design" });
  go.addEventListener("click", () => submitJob({ kind: "design", description: desc.value, text: text.value, seeds: seeds.value }, go));
  return h("div", {},
    h("p", { class: "note", text: "VoxCPM2 invents a voice from a description; no recording of a person goes in, so the voice may be published. Each seed is a different voice (a \"take\"): listen to the takes in the job, then keep the one you like as a reference voice." }),
    field("Description", desc), field("Text to read", text, "Becomes the voice's transcript; 10–20 s of speech is right."),
    field("Seeds", seeds, "One take per seed, e.g. 0,1,2."),
    h("div", { class: "actions" }, go));
}

// ---------- Live ----------
let liveTimer = null;
function buildLive() {
  const saved = recall("live");
  const engine = select([{ value: "phonon", label: "Phonon 31M: preset voices, starts in 0.2 s" }, { value: "voxcpm2", label: "VoxCPM2: cloned voices from clone_voices.toml" }], saved.engine || "phonon");
  const voice = h("select");
  const fillVoices = (sel, eng, value) => {
    const opts = eng === "phonon" ? CAT.live.phonon.map((v) => ({ value: v, label: v }))
      : CAT.live.voxcpm2.map((v) => ({ value: v.id, label: `${v.id}${v.private ? " · private listening only" : ""}` }));
    sel.replaceChildren(...opts.map((o) => h("option", { value: o.value, text: o.label })));
    if (value && opts.some((o) => o.value === value)) sel.value = value;
  };
  fillVoices(voice, engine.value, saved.voice);
  engine.addEventListener("change", () => fillVoices(voice, engine.value));
  const pause = h("input", { type: "number", min: 0, max: 3, step: 0.05, placeholder: "default", value: saved.pause ?? "" });
  const flush = h("input", { type: "number", min: 0.2, max: 10, step: 0.1, value: saved.flush ?? 1 });
  const play = h("input", { type: "checkbox", checked: saved.play ?? true });
  const save = h("input", { type: "checkbox", checked: saved.save ?? true });
  const startBtn = h("button", { class: "btn primary", text: "Start" });
  const setup = h("div", {},
    field("Engine", engine), field("Voice", voice),
    field("Pause after a sentence", pause, "Seconds; default 0 for Phonon, 0.2 for VoxCPM2."),
    field("Speak a fragment after", flush, "Seconds without new text, when a sentence has no full stop yet."),
    field("Output", h("div", {}, h("label", { class: "inline" }, play, "play on this Mac's speakers"), h("label", { class: "inline" }, save, "save a recording (live.wav)"))),
    h("div", { class: "actions" }, startBtn));
  startBtn.addEventListener("click", async () => {
    const p = { engine: engine.value, voice: voice.value, pause: pause.value, flush: Number(flush.value), play: play.checked, save: save.checked };
    remember("live", p);
    startBtn.disabled = true;
    try { await api("/api/live/start", p); refreshLive(); refreshJobs(); } catch (e) { toast(e.message, true); }
    startBtn.disabled = false;
  });

  const say = h("textarea", { placeholder: "Type text and press ⌘↩ (or Speak). Each line is a sentence; it is spoken as soon as it's complete." });
  const sayBtn = h("button", { class: "btn primary", text: "Speak" });
  const send = async () => {
    if (!say.value.trim()) return;
    try { await api("/api/live/say", { text: say.value }); say.value = ""; } catch (e) { toast(e.message, true); }
  };
  sayBtn.addEventListener("click", send);
  say.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); send(); } });
  const cmd = async (body) => { try { await api("/api/live/command", body); refreshLive(); } catch (e) { toast(e.message, true); } };
  const switchSel = h("select");
  const session = h("div", {},
    say,
    h("div", { class: "actions" }, sayBtn,
      h("button", { class: "btn", text: "Stop speaking", title: "Drops queued text and audio (<stop>)", onclick: () => cmd({ command: "stop" }) }),
      h("span", { class: "hint", text: "Voice:" }), switchSel,
      h("button", { class: "btn small", text: "Switch", onclick: () => cmd({ command: "voice", voice: switchSel.value }) }),
      h("button", { class: "btn", text: "End session", title: "Speaks what's queued, then ends (and saves the recording)", onclick: () => cmd({ command: "end" }) }),
      h("button", { class: "btn danger small", text: "Kill", onclick: () => cmd({ command: "kill" }) })));
  const status = h("div", { class: "note" });
  const warn = h("div");
  const log = h("pre", { class: "log", style: "max-height:340px" });

  $("#tab-live").replaceChildren(
    h("h2", { text: "Live: text in, speech out" }),
    h("p", { class: "note" }, "Runs ", h("code", { text: "tools/rt_tts.py --stdin" }), ": the model is loaded once and kept warm, text is cut into sentences and spoken while the next one is made. Commands ",
      h("code", { text: "<stop>" }), " and ", h("code", { text: "<voice NAME>" }), " work on a line of their own."),
    warn, setup, session, status, log);

  const draw = (s) => {
    setup.hidden = s.active;
    session.hidden = !s.active;
    if (s.active && switchSel.dataset.engine !== s.engine) { fillVoices(switchSel, s.engine, s.voice); switchSel.dataset.engine = s.engine; }
    status.textContent = s.active ? (s.failed ? "Failed to load." : s.ready ? `Ready: ${s.engine}, voice ${s.voice}` : "Loading the model and warming it up…")
      : s.job ? "The session has ended; its recording is in the Jobs list." : "";
    const busy = (s.busy || []).filter((j) => j.kind !== "live");
    warn.replaceChildren(busy.length && !s.active ? h("div", { class: "callout info", text: `A job is running (${busy[0].title}): both together need more memory and the live voice may stutter.` }) : "");
    log.hidden = !s.log.length;
    setLog(log, s.log);
  };
  async function refreshLive() {
    clearTimeout(liveTimer);
    let s;
    try { s = await api("/api/live"); } catch { return; }
    draw(s);
    if (!$("#tab-live").hidden || s.active) liveTimer = setTimeout(refreshLive, s.active ? 800 : 3000);
  }
  buildLive.refresh = refreshLive;
  refreshLive();
}

// ---------- Library ----------
async function buildLibrary() {
  const box = $("#tab-library");
  const filter = h("input", { type: "text", placeholder: "Filter by name or folder" });
  const list = h("div");
  box.replaceChildren(h("h2", { text: "Library: audio in out/" }),
    h("div", { class: "row" }, filter, h("button", { class: "btn", text: "Refresh", onclick: () => buildLibrary() })), list);
  let items;
  try { items = await api("/api/library"); } catch (e) { list.textContent = e.message; return; }
  const draw = () => {
    const q = filter.value.toLowerCase();
    const shown = items.filter((i) => !q || i.path.toLowerCase().includes(q) || (i.job || "").toLowerCase().includes(q));
    const byDir = {};
    for (const i of shown) (byDir[i.dir] ||= []).push(i);
    list.replaceChildren();
    for (const [dir, files] of Object.entries(byDir)) {
      const job = files[0].job;
      list.append(h("div", { class: "lib-dir" }, dir, job ? h("span", { class: "hint", text: `  ${job}` }) : ""));
      for (const f of files) {
        const slot = h("div");
        const play = h("button", { class: "btn small", text: "Play" });
        play.addEventListener("click", () => { const a = audio(f.path, "auto"); slot.replaceChildren(a); a.play(); play.remove(); });
        const acts = h("div", { class: "row" }, play);
        if (/\.wav$/i.test(f.name)) {
          const ex = h("button", { class: "btn small", text: "Export…" });
          ex.addEventListener("click", () => { slot.replaceChildren(exportForm(f.path, f.private, () => slot.replaceChildren())); });
          acts.append(ex);
        }
        list.append(h("div", { class: "lib-row" },
          h("div", {}, h("div", {}, f.private ? h("span", { class: "badge private", text: "private" }) : "", f.private ? " " : "",
            h("a", { href: fileUrl(f.path), target: "_blank", text: f.name })),
            h("div", { class: "meta", text: [f.duration ? fmtDur(f.duration) : "", fmtSize(f.size), fmtTime(f.mtime)].filter(Boolean).join(" · ") }), slot),
          acts));
      }
    }
    if (!shown.length) list.append(h("p", { class: "note", text: "Nothing found." }));
  };
  filter.addEventListener("input", draw);
  draw();
}

// ---------- tabs and start ----------
function showTab(name) {
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", String(b.dataset.tab === name));
  for (const t of document.querySelectorAll(".tab")) t.hidden = t.id !== `tab-${name}`;
  localStorage.setItem("tts:tab", name);
  if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
  if (name === "library") buildLibrary();
  if (name === "live" && buildLive.refresh) buildLive.refresh();
}

async function reloadCatalog() {
  CAT = await api("/api/catalog");
  buildSpeak(); buildBook(); buildVoices();
}

async function start() {
  try { CAT = await api("/api/catalog"); }
  catch (e) { document.body.prepend(h("div", { class: "callout", text: `Can't reach webui.py: ${e.message}` })); return; }
  buildSpeak(); buildBook(); buildVoices(); buildLive();
  if (CAT.nice > 0) document.querySelector(".layout").before(h("div", { class: "callout", style: "margin:12px 18px 0" },
    `webui.py runs at lower priority (nice ${CAT.nice}), so jobs run several times slower. zsh lowers background jobs ("./webui.py &"): start it in the foreground, or run "setopt no_bg_nice" first.`));
  for (const b of document.querySelectorAll(".tabs button")) b.addEventListener("click", () => showTab(b.dataset.tab));
  $("#jobs-active-only").addEventListener("change", refreshJobs);
  const tabs = ["speak", "book", "voices", "live", "library"];
  const fromHash = location.hash.slice(1);
  showTab(tabs.includes(fromHash) ? fromHash : localStorage.getItem("tts:tab") || "speak");
  window.addEventListener("hashchange", () => { const t = location.hash.slice(1); if (tabs.includes(t)) showTab(t); });
  refreshJobs();
}
start();
