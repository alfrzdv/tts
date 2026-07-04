// suara — frontend shell logic (vanilla). Fase 1: router antar view + interaksi
// dasar (nav, accent picker, sliders, mock generate log, toggle switch).
// Semua data masih mock; DB & pipeline nyata masuk fase berikutnya.

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

let RUNTIME = { device: "—" };

// ---- Router ----------------------------------------------------------------
function render(view) {
  const content = $("#content");
  const builder = window.SUARA_VIEWS[view] || window.SUARA_VIEWS.generate;
  content.innerHTML = builder();
  content.scrollTop = 0;
  wireView(view);
  if (window.lucide) window.lucide.createIcons();
}

function setActiveNav(view) {
  $$(".navitem").forEach((b) => b.classList.toggle("is-active", b.dataset.view === view));
}

// ---- Wiring interaksi per view ---------------------------------------------
function wireView(view) {
  if (view === "generate") wireGenerate();
  if (view === "settings") wireSettings();
  if (view === "models") wireModels();
  if (view === "history") wireHistory();
  if (view === "overrides") wireOverrides();
}

// ---- History (Fase 4) ------------------------------------------------------
let HIST_AUDIO = null;  // satu elemen audio buat replay inline dari tabel

async function wireHistory() {
  const body = $("#history-body");
  const refresh = async () => {
    let items = [];
    try { items = (await (await fetch("/api/history")).json()).generations || []; }
    catch (e) { /* biarin kosong */ }
    $("#history-count").textContent = items.length;
    body.innerHTML = window.renderHistoryRows(items);
    window.lucide?.createIcons();

    $$("[data-replay]").forEach((b) =>
      b.addEventListener("click", () => {
        const url = "/api/audio/" + encodeURIComponent(b.dataset.replay);
        if (!HIST_AUDIO) HIST_AUDIO = new Audio();
        HIST_AUDIO.src = url;
        HIST_AUDIO.play().catch(() => {});
      }));
    $$("[data-export]").forEach((b) =>
      b.addEventListener("click", () => {
        const name = b.dataset.export;
        downloadFile("/api/audio/" + encodeURIComponent(name), name);
      }));
    $$("[data-del-gen]").forEach((b) =>
      b.addEventListener("click", async () => {
        // ?file=1 → hapus wav-nya juga (row + file sekaligus)
        await fetch(`/api/history/${b.dataset.delGen}?file=1`, { method: "DELETE" });
        refresh();
      }));
  };
  refresh();
}

// ---- Overrides (Fase 4) ----------------------------------------------------
async function wireOverrides() {
  const body = $("#overrides-body");
  const refresh = async () => {
    let items = [];
    try { items = (await (await fetch("/api/overrides")).json()).overrides || []; }
    catch (e) { /* biarin kosong */ }
    $("#ov-count").textContent = items.length;
    body.innerHTML = window.renderOverrideRows(items);
    window.lucide?.createIcons();

    $$("[data-ov-toggle]").forEach((sw) =>
      sw.addEventListener("click", async () => {
        const on = sw.getAttribute("aria-checked") === "true";
        sw.setAttribute("aria-checked", String(!on));
        await fetch(`/api/overrides/${sw.dataset.ovToggle}`, {
          method: "PATCH", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled: !on }),
        });
      }));
    $$("[data-del-ov]").forEach((b) =>
      b.addEventListener("click", async () => {
        await fetch(`/api/overrides/${b.dataset.delOv}`, { method: "DELETE" });
        refresh();
      }));
  };

  const add = $("#ov-add");
  if (add) add.addEventListener("click", async () => {
    const msg = $("#ov-msg");
    const payload = {
      match_text: $("#ov-match").value.trim(),
      replace_with: $("#ov-repl").value.trim(),
    };
    if (!payload.match_text || !payload.replace_with) {
      msg.textContent = "✕ isi match & replace"; return;
    }
    const r = await fetch("/api/overrides", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!r.ok) { msg.textContent = "✕ " + (d.error || "gagal"); return; }
    msg.textContent = "✓ added";
    $("#ov-match").value = ""; $("#ov-repl").value = "";
    refresh();
  });

  refresh();
}

// ---- Models management (Fase 3) --------------------------------------------
async function fetchModels() {
  try { return await (await fetch("/api/models")).json(); }
  catch (e) { return { models: [], active: null }; }
}

async function wireModels() {
  const body = $("#models-body");
  const refresh = async () => {
    const { models } = await fetchModels();
    $("#models-count").textContent = models.length;
    body.innerHTML = window.renderModelRows(models);
    window.lucide?.createIcons();
    // wire tombol tiap baris
    $$("[data-activate]").forEach((b) =>
      b.addEventListener("click", async () => {
        await fetch(`/api/models/${b.dataset.activate}/activate`, { method: "POST" });
        refresh();
      }));
    $$("[data-del-model]").forEach((b) =>
      b.addEventListener("click", async () => {
        await fetch(`/api/models/${b.dataset.delModel}`, { method: "DELETE" });
        refresh();
      }));
  };

  const add = $("#mdl-add");
  if (add) add.addEventListener("click", async () => {
    const msg = $("#mdl-msg");
    const payload = {
      name: $("#mdl-name").value.trim(),
      model_path: $("#mdl-path").value.trim(),
      index_path: $("#mdl-index").value.trim(),
    };
    msg.textContent = "importing…";
    const r = await fetch("/api/models/import", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!r.ok) { msg.textContent = "✕ " + (d.error || "gagal"); return; }
    msg.textContent = "✓ imported";
    ["#mdl-name", "#mdl-path", "#mdl-index"].forEach((s) => ($(s).value = ""));
    refresh();
  });

  refresh();
}

// Isi kartu active-model di view Generate dari /api/models.
async function fillActiveModel() {
  const nameEl = $("#gen-model-name");
  if (!nameEl) return;
  const { active } = await fetchModels();
  if (active) {
    nameEl.textContent = active.name;
    $("#gen-model-path").textContent = active.pth_path;
    $("#gen-model-badge").className = "badge badge--ok";
    $("#gen-model-badge").innerHTML = '<span class="badge__dot"></span>active';
  } else {
    nameEl.textContent = "none";
    $("#gen-model-path").textContent = "no model · suara netral (belum di-clone)";
  }
}

// State view Generate — biar teks + tuning + output TIDAK ke-reset pas pindah
// menu lalu balik lagi (router re-render innerHTML tiap nav). Disimpan di
// memori selama app hidup.
let GEN_STATE = { text: "", pitch: 0, index: 0.75 };
let LAST_RESULT = null;

function wireGenerate() {
  const ta = $("#gen-text");
  const count = $("#gen-count");
  if (ta) {
    ta.value = GEN_STATE.text;                     // restore teks
    const upd = () => {
      count.textContent = `${ta.value.length} / 2000`;
      GEN_STATE.text = ta.value;                   // simpan tiap ketik
    };
    ta.addEventListener("input", upd);
    upd();
  }
  // sliders -> restore dari state DULU, baru bind label + simpan on change
  const pitchEl = $("#gen-pitch"), idxEl = $("#gen-idx");
  if (pitchEl) pitchEl.value = GEN_STATE.pitch;
  if (idxEl) idxEl.value = GEN_STATE.index;
  bindSlider("#gen-pitch", "#gen-pitch-val", (v) => (v > 0 ? "+" + v : v));
  bindSlider("#gen-idx", "#gen-idx-val", (v) => Number(v).toFixed(2));
  if (pitchEl) pitchEl.addEventListener("input", () => (GEN_STATE.pitch = Number(pitchEl.value)));
  if (idxEl) idxEl.addEventListener("input", () => (GEN_STATE.index = Number(idxEl.value)));

  // device echo dari runtime
  const dev = $("#gen-device");
  if (dev) dev.textContent = RUNTIME.device;

  // isi kartu active-model dari backend
  fillActiveModel();

  // fill waveform placeholder dengan bar random (dekoratif)
  const wave = $("#gen-wave");
  if (wave) {
    for (let i = 0; i < 64; i++) {
      const s = document.createElement("span");
      s.style.height = 8 + Math.random() * 40 + "px";
      wave.appendChild(s);
    }
  }

  // Restore player output terakhir (kalau ada) — biar nggak ilang pas balik.
  if (LAST_RESULT) loadOutput(LAST_RESULT);

  // Generate (nyata): POST ke backend, poll status, muat audio pas done.
  const run = $("#gen-run");
  if (run) run.addEventListener("click", runGenerate);
}

// ---- Generate nyata (backend pipeline) -------------------------------------
let POLL = null;

function logLine(log, text, cls = "") {
  const span = document.createElement("span");
  if (cls) span.className = cls;
  span.textContent = text + "\n";
  log.appendChild(span);
  log.scrollTop = log.scrollHeight;
}

async function runGenerate() {
  const log = $("#gen-log");
  const run = $("#gen-run");
  const text = ($("#gen-text").value || "").trim();
  if (!text) {
    log.innerHTML = '<span class="warn">✕ input kosong.</span>\n';
    return;
  }
  if (POLL) clearInterval(POLL);
  log.innerHTML = "";
  run.disabled = true;
  logLine(log, "· submit ...........", "dim");

  let jobId;
  try {
    const r = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        pitch: Number($("#gen-pitch").value),
        index_rate: Number($("#gen-idx").value),
      }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "gagal enqueue");
    jobId = d.job_id;
  } catch (e) {
    logLine(log, "✕ " + e.message, "warn");
    run.disabled = false;
    return;
  }

  $("#st-text").textContent = "generating…";
  $("#st-dot").dataset.state = "pending";

  const seen = {};
  POLL = setInterval(async () => {
    let job;
    try {
      job = await (await fetch("/api/status/" + jobId)).json();
    } catch (e) {
      return;
    }
    // log tiap tahap sekali, + note-nya.
    const key = job.stage + "|" + (job.note || "");
    if (!seen[key] && job.stage !== "queued") {
      seen[key] = 1;
      const cls = job.stage === "error" ? "warn"
        : job.stage === "converting" ? "warn" : "dim";
      const note = job.note ? " · " + job.note : "";
      logLine(log, `· ${job.stage}${note}`, cls);
    }

    if (job.stage === "done") {
      clearInterval(POLL); POLL = null;
      run.disabled = false;
      logLine(log, "✓ done", "ok");
      LAST_RESULT = job.result;         // simpan buat restore pas balik ke view
      loadOutput(job.result);
      $("#st-text").textContent = "backend ok · idle";
      $("#st-dot").dataset.state = "ok";
    } else if (job.stage === "error") {
      clearInterval(POLL); POLL = null;
      run.disabled = false;
      logLine(log, "✕ " + (job.error || "error"), "warn");
      $("#st-text").textContent = "generate failed";
      $("#st-dot").dataset.state = "error";
    }
  }, 400);
}

function loadOutput(result) {
  if (!result) return;
  const card = $("#gen-player");
  card.classList.remove("disabled-veil");
  const url = "/api/audio/" + encodeURIComponent(result.filename);

  // audio element (dibuat sekali)
  let audio = card.querySelector("audio");
  if (!audio) {
    audio = document.createElement("audio");
    card.appendChild(audio);
  }
  audio.src = url;

  const playBtn = card.querySelector(".player .iconbtn");
  const timeEl = card.querySelector(".player .muted");
  const fmt = (s) => {
    s = Math.max(0, s | 0);
    return String((s / 60) | 0).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
  };
  if (timeEl) timeEl.textContent = fmt(result.duration_sec || 0);
  playBtn.onclick = () => (audio.paused ? audio.play() : audio.pause());
  playBtn.innerHTML = '<i data-lucide="play"></i>';
  audio.onplay = () => { playBtn.innerHTML = '<i data-lucide="pause"></i>'; window.lucide?.createIcons(); };
  audio.onpause = () => { playBtn.innerHTML = '<i data-lucide="play"></i>'; window.lucide?.createIcons(); };
  audio.ontimeupdate = () => { if (timeEl) timeEl.textContent = fmt(audio.currentTime); };

  // export: wav = file mentah; mp3 = share; ogg-opus = voice note wa/telegram.
  const [wavBtn, mp3Btn, oggBtn] = card.querySelectorAll(".view__actions .btn");
  if (wavBtn) wavBtn.onclick = () => downloadFile(url, result.filename);
  if (mp3Btn) { mp3Btn.disabled = false; mp3Btn.title = ""; mp3Btn.onclick = () => downloadExport(result.filename, "mp3"); }
  if (oggBtn) { oggBtn.title = "opus — voice note wa/telegram"; oggBtn.onclick = () => downloadExport(result.filename, "opus"); }

  window.lucide?.createIcons();
}

function downloadFile(url, name) {
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
}

// Convert + download via backend (mp3 / opus). Konversi jalan di server (soundfile).
function downloadExport(filename, fmt) {
  const a = document.createElement("a");
  a.href = `/api/export/${encodeURIComponent(filename)}?format=${fmt}`;
  document.body.appendChild(a); a.click(); a.remove();
}

function bindSlider(sel, valSel, fmt) {
  const el = $(sel), out = $(valSel);
  if (!el || !out) return;
  const upd = () => (out.textContent = fmt(el.value));
  el.addEventListener("input", upd);
  upd();
}

async function saveSetting(key, value) {
  try {
    await fetch("/api/settings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ [key]: value }),
    });
  } catch (e) { /* offline — abaikan */ }
}

async function wireSettings() {
  // muat state tersimpan dari DB
  let s = {};
  try { s = (await (await fetch("/api/settings")).json()).settings || {}; }
  catch (e) { /* pakai default UI */ }

  // accent picker — ubah data-accent di <html> live + persist (CLAUDE.md §6).
  const current = s.accent_theme || document.documentElement.getAttribute("data-accent") || "mono";
  document.documentElement.setAttribute("data-accent", current);
  $$("[data-accent-pick]").forEach((chip) => {
    chip.classList.toggle("is-active", chip.dataset.accentPick === current);
    chip.addEventListener("click", () => {
      const id = chip.dataset.accentPick;
      document.documentElement.setAttribute("data-accent", id);
      $$("[data-accent-pick]").forEach((c) => c.classList.remove("is-active"));
      chip.classList.add("is-active");
      saveSetting("accent_theme", id);
    });
  });

  // device select — reflect + persist, lalu ping() ulang biar device efektif update.
  const dev = $("#set-device");
  if (dev) {
    dev.value = s.device || "auto";
    dev.addEventListener("change", async () => {
      await saveSetting("device", dev.value);
      ping();  // refresh device efektif di statusbar/runtime
    });
  }

  // verbose logs toggle — persist boolean.
  const vb = $("#set-verbose");
  if (vb) {
    const on = String(s.verbose_logs) === "1" || s.verbose_logs === "true";
    vb.setAttribute("aria-checked", String(on));
    vb.addEventListener("click", () => {
      const now = vb.getAttribute("aria-checked") === "true";
      vb.setAttribute("aria-checked", String(!now));
      saveSetting("verbose_logs", !now ? "1" : "0");
    });
  }

  // output folder — tampilkan + Browse via pywebview (kalau tersedia).
  const outEl = $("#set-output-dir");
  if (outEl && s.output_dir) outEl.value = s.output_dir;
  const browse = $("#set-output-browse");
  if (browse) browse.addEventListener("click", async () => {
    const api = window.pywebview && window.pywebview.api;
    if (!api || !api.pick_folder) return;  // di luar pywebview (browser) → no-op
    const picked = await api.pick_folder();
    if (picked) {
      outEl.value = picked;
      saveSetting("output_dir", picked);
    }
  });
}

// ---- Nav ------------------------------------------------------------------
$$(".navitem").forEach((btn) => {
  btn.addEventListener("click", () => {
    const view = btn.dataset.view;
    setActiveNav(view);
    render(view);
  });
});

// ---- Health check ----------------------------------------------------------
async function ping() {
  const dot = $("#st-dot"), stText = $("#st-text");
  try {
    const d = await (await fetch("/api/health")).json();
    RUNTIME.device = d.device;
    dot.dataset.state = "ok";
    stText.textContent = "backend ok · idle";
    $("#st-runtime").textContent = `${d.os} · py ${d.python}`;
    $("#rt-python").textContent = d.python;
    // tampilkan device + nama gpu kalau ada (mis. "cuda · RTX 3050")
    const devLabel = d.gpu ? `${d.device} · ${d.gpu}` : d.device;
    $("#rt-device").textContent = devLabel;
    $("#ver").textContent = "v" + d.version;
    const gd = $("#gen-device");
    if (gd) gd.textContent = devLabel;
  } catch (e) {
    dot.dataset.state = "error";
    stText.textContent = "backend unreachable";
  }
}

// Terapkan accent tersimpan se-app pas boot (biar nggak harus buka settings).
async function applyStoredAccent() {
  try {
    const s = (await (await fetch("/api/settings")).json()).settings || {};
    if (s.accent_theme) document.documentElement.setAttribute("data-accent", s.accent_theme);
  } catch (e) { /* default mono */ }
}

// ---- Boot ------------------------------------------------------------------
window.addEventListener("DOMContentLoaded", () => {
  applyStoredAccent();
  render("generate");
  ping();
});
