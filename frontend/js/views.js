// suara — view builders (vanilla). Fase 4: history/overrides/settings kesambung
// DB nyata (fetch di app.js). Models udah nyata sejak fase 3.
// Wiring interaksi (nav, generate, accent) ada di app.js.

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ============================================================================
// GENERATE
// ============================================================================
function viewGenerate() {
  return `
  <section class="view">
    <div class="view-head-row">
      <div>
        <span class="mono-kicker">generate</span>
        <h1 class="view__title">voice-clone tts</h1>
      </div>
      <span class="badge badge--warn"><span class="badge__dot"></span>pipeline offline · fase 2+</span>
    </div>

    <div class="stack">
      <div class="field">
        <div class="row-between">
          <label class="field__label" for="gen-text">input</label>
          <span class="counter" id="gen-count">0 / 2000</span>
        </div>
        <textarea class="textarea" id="gen-text" maxlength="2000"
          placeholder="ketik teks (boleh campur indonesia + inggris + slang)…"></textarea>
      </div>

      <div class="grid-2">
        <div class="card">
          <span class="card__kicker mono-kicker">voice tuning</span>
          <div class="stack" style="gap:var(--space-5)">
            <div class="field">
              <label class="field__label">pitch (semitone)</label>
              <div class="slider-row">
                <input type="range" id="gen-pitch" min="-12" max="12" step="1" value="0" />
                <span class="slider-val" id="gen-pitch-val">0</span>
              </div>
            </div>
            <div class="field">
              <label class="field__label">index rate · similarity</label>
              <div class="slider-row">
                <input type="range" id="gen-idx" min="0" max="1" step="0.05" value="0.75" />
                <span class="slider-val" id="gen-idx-val">0.75</span>
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <span class="card__kicker mono-kicker">active model</span>
          <div class="stack" style="gap:var(--space-4)">
            <div class="row-between">
              <b style="color:var(--text-strong)" id="gen-model-name">—</b>
              <span class="badge" id="gen-model-badge"><span class="badge__dot"></span>none</span>
            </div>
            <div class="muted" style="font-size:var(--text-2xs)" id="gen-model-path">no model · suara netral (belum di-clone)</div>
            <div class="muted" style="font-size:var(--text-2xs)">device: <span id="gen-device">—</span></div>
          </div>
        </div>
      </div>

      <div class="row-between">
        <button class="btn btn--primary btn--lg" id="gen-run">
          <i data-lucide="play"></i><span>Generate</span>
        </button>
        <span class="muted" style="font-size:var(--text-xs)">est. akan muncul pas pipeline aktif</span>
      </div>

      <!-- progress log (terminal-style) -->
      <div class="field">
        <label class="field__label">pipeline</label>
        <div class="term" id="gen-log"><span class="dim">idle. tekan Generate buat mulai (mock di fase 1).</span>
</div>
      </div>

      <!-- player + export (disabled placeholder Fase 1) -->
      <div class="card disabled-veil" id="gen-player">
        <span class="card__kicker mono-kicker">output</span>
        <div class="player" style="margin-top:var(--space-4)">
          <button class="iconbtn"><i data-lucide="play"></i></button>
          <div class="waveform" id="gen-wave"></div>
          <span class="muted" style="font-size:var(--text-xs)">00:00</span>
        </div>
        <div class="view__actions" style="margin-top:var(--space-5)">
          <button class="btn btn--sm"><i data-lucide="download"></i><span>Export .wav</span></button>
          <button class="btn btn--sm"><i data-lucide="download"></i><span>Export .mp3</span></button>
          <button class="btn btn--sm"><i data-lucide="mic"></i><span>Voice note .ogg</span></button>
        </div>
        <p class="hint" style="margin-top:var(--space-3)">voice note (.ogg opus) = format voice message wa/telegram.</p>
      </div>
    </div>
  </section>`;
}

// ============================================================================
// HISTORY
// ============================================================================
function viewHistory() {
  // Data nyata di-fetch wireHistory() ke #history-body.
  return `
  <section class="view">
    <div class="view-head-row">
      <div><span class="mono-kicker">history · <span id="history-count">…</span></span><h1 class="view__title">library</h1></div>
    </div>
    <div class="tbl">
      <div class="tbl__head" style="grid-template-columns:150px 70px 1fr 110px">
        <span>timestamp</span><span>dur</span><span>text</span><span></span>
      </div>
      <div class="tbl__body" id="history-body">
        <div class="tbl__empty">loading…</div>
      </div>
    </div>
    <p class="hint">replay = muat ke player · export = download wav · hapus row (+ file).</p>
  </section>`;
}

// Render baris history dari data API (dipanggil wireHistory di app.js).
function renderHistoryRows(items) {
  if (!items.length)
    return '<div class="tbl__empty">belum ada generate. mulai di view generate.</div>';
  return items.map((h) => {
    const dur = (h.duration_sec != null) ? h.duration_sec.toFixed(1) + "s" : "—";
    const fname = (h.audio_path || "").split(/[\\/]/).pop();
    return `
    <div class="tbl__row" style="grid-template-columns:150px 70px 1fr 110px">
      <span class="mono-num">${esc((h.created_at || "").replace("T", " "))}</span>
      <span>${esc(dur)}</span>
      <span class="snippet" title="${esc(h.text)}">${esc(h.text)}</span>
      <span class="cell-actions">
        <button class="iconbtn" data-replay="${esc(fname)}" data-dur="${h.duration_sec || 0}" title="replay"><i data-lucide="rotate-cw"></i></button>
        <button class="iconbtn" data-export="${esc(fname)}" title="export"><i data-lucide="download"></i></button>
        <button class="iconbtn" data-del-gen="${h.id}" title="delete"><i data-lucide="trash-2"></i></button>
      </span>
    </div>`;
  }).join("");
}
window.renderHistoryRows = renderHistoryRows;

// ============================================================================
// OVERRIDES
// ============================================================================
function viewOverrides() {
  // Data nyata di-fetch wireOverrides() ke #overrides-body.
  return `
  <section class="view">
    <div class="view-head-row">
      <div><span class="mono-kicker">overrides · <span id="ov-count">…</span></span><h1 class="view__title">pronunciation</h1></div>
    </div>

    <div class="card" style="margin-bottom:var(--space-6)">
      <span class="card__kicker mono-kicker">add override</span>
      <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:var(--space-4);margin-top:var(--space-4)">
        <input class="input" id="ov-match" placeholder="match text  (mis. busy)" />
        <input class="input" id="ov-repl" placeholder="replace with (mis. bisi)" />
        <button class="btn" id="ov-add"><i data-lucide="plus"></i><span>Add Override</span></button>
      </div>
      <span class="muted" id="ov-msg" style="font-size:var(--text-xs)"></span>
    </div>

    <div class="tbl">
      <div class="tbl__head" style="grid-template-columns:1fr 1fr 80px 64px">
        <span>match</span><span>replace with</span><span>enabled</span><span></span>
      </div>
      <div class="tbl__body" id="overrides-body">
        <div class="tbl__empty">loading…</div>
      </div>
    </div>
    <p class="hint">slang & code-switching di-replace SEBELUM tts (CLAUDE.md §1.2).</p>
  </section>`;
}

// Render baris override dari data API (dipanggil wireOverrides di app.js).
function renderOverrideRows(items) {
  if (!items.length)
    return '<div class="tbl__empty">belum ada mapping. tambah di atas (mis. busy → bisi).</div>';
  return items.map((o) => `
    <div class="tbl__row" style="grid-template-columns:1fr 1fr 80px 64px">
      <span class="mono-num">${esc(o.match_text)}</span>
      <span>${esc(o.replace_with)}</span>
      <span>
        <span class="switch" role="switch" aria-checked="${!!o.enabled}" data-ov-toggle="${o.id}">
          <span class="switch__track"><span class="switch__thumb"></span></span>
        </span>
      </span>
      <span class="cell-actions">
        <button class="iconbtn" data-del-ov="${o.id}" title="delete"><i data-lucide="trash-2"></i></button>
      </span>
    </div>`).join("");
}
window.renderOverrideRows = renderOverrideRows;

// ============================================================================
// MODELS
// ============================================================================
function viewModels() {
  // Data nyata di-fetch oleh wireModels() ke #models-body.
  return `
  <section class="view">
    <div class="view-head-row">
      <div><span class="mono-kicker">models · <span id="models-count">…</span></span><h1 class="view__title">voice models</h1></div>
    </div>

    <div class="card" style="margin-bottom:var(--space-6)">
      <span class="card__kicker mono-kicker">import model</span>
      <p class="card__desc">daftarkan model hasil training (colab). isi path lokal file .onnx (rekomendasi) atau .pth, + .index. model gede → import by-path, bukan upload.</p>
      <div class="stack" style="gap:var(--space-4)">
        <div class="field"><label class="field__label">name</label>
          <input class="input" id="mdl-name" placeholder="target-v1" /></div>
        <div class="field"><label class="field__label">model file (.onnx / .pth)</label>
          <input class="input" id="mdl-path" placeholder="C:\\...\\models\\rvc\\target-v1.onnx" /></div>
        <div class="field"><label class="field__label">index file (.index) — opsional</label>
          <input class="input" id="mdl-index" placeholder="C:\\...\\models\\rvc\\added_target-v1.index" /></div>
        <div class="row-between">
          <span class="muted" id="mdl-msg" style="font-size:var(--text-xs)"></span>
          <button class="btn" id="mdl-add"><i data-lucide="plus"></i><span>Add Model</span></button>
        </div>
      </div>
    </div>

    <div class="tbl">
      <div class="tbl__head" style="grid-template-columns:150px 1fr 90px 130px">
        <span>name</span><span>path</span><span>status</span><span></span>
      </div>
      <div class="tbl__body" id="models-body">
        <div class="tbl__empty">loading…</div>
      </div>
    </div>
    <p class="hint">rvc training di luar app (CLAUDE.md §1.3) — lihat notebooks/rvc_training_colab.ipynb. engine inference = onnx.</p>
  </section>`;
}

// Render baris tabel model dari data API (dipanggil wireModels di app.js).
function renderModelRows(models) {
  if (!models.length)
    return '<div class="tbl__empty">belum ada model. import hasil training di atas.</div>';
  return models.map((m) => `
    <div class="tbl__row" style="grid-template-columns:150px 1fr 90px 130px">
      <span class="mono-num">${esc(m.name)}</span>
      <span class="snippet muted" title="${esc(m.pth_path)}">${esc(m.pth_path)}</span>
      <span>${m.is_active
        ? '<span class="badge badge--ok"><span class="badge__dot"></span>active</span>'
        : '<span class="badge"><span class="badge__dot"></span>idle</span>'}</span>
      <span class="cell-actions">
        ${m.is_active ? "" : `<button class="btn btn--sm" data-activate="${m.id}">Set Active</button>`}
        <button class="iconbtn" data-del-model="${m.id}" title="delete"><i data-lucide="trash-2"></i></button>
      </span>
    </div>`).join("");
}
window.renderModelRows = renderModelRows;

// ============================================================================
// SETTINGS
// ============================================================================
function viewSettings() {
  const accents = [
    ["mono", "#f4f7fa"], ["green", "#4ee79a"], ["amber", "#f0bd4f"], ["cyan", "#46d6e6"],
  ];
  const chips = accents.map(([id, sw]) =>
    `<button class="accent-chip" data-accent-pick="${id}">
       <span class="accent-chip__sw" style="background:${sw}"></span>${id}
     </button>`).join("");
  return `
  <section class="view">
    <div class="view-head-row">
      <div><span class="mono-kicker">settings</span><h1 class="view__title">preferences</h1></div>
    </div>

    <div class="stack">
      <div class="card">
        <span class="card__kicker mono-kicker">appearance</span>
        <h3 class="card__title">accent signal</h3>
        <p class="card__desc">monolith monochrome by default. pilih tint sinyal opsional — ganti aksen se-app.</p>
        <div class="accents" id="accent-picker">${chips}</div>
      </div>

      <div class="card">
        <span class="card__kicker mono-kicker">runtime</span>
        <h3 class="card__title">device</h3>
        <div class="set-row">
          <div class="set-row__txt"><b>compute device</b><span id="set-device-hint">auto pilih cuda kalau ada, else cpu</span></div>
          <select class="select" id="set-device" style="width:160px">
            <option value="auto">auto</option>
            <option value="cuda">cuda</option>
            <option value="cpu">cpu</option>
          </select>
        </div>
        <div class="set-row">
          <div class="set-row__txt"><b>show verbose logs</b><span>tampilkan detail per-tahap pipeline</span></div>
          <span class="switch" role="switch" aria-checked="false" id="set-verbose">
            <span class="switch__track"><span class="switch__thumb"></span></span>
          </span>
        </div>
      </div>

      <div class="card">
        <span class="card__kicker mono-kicker">paths</span>
        <h3 class="card__title">folders</h3>
        <div class="field" style="margin-bottom:var(--space-5)">
          <label class="field__label">output folder</label>
          <div style="display:grid;grid-template-columns:1fr auto;gap:var(--space-4)">
            <input class="input" id="set-output-dir" value="outputs/" readonly />
            <button class="btn" id="set-output-browse"><i data-lucide="folder"></i><span>Browse</span></button>
          </div>
        </div>
        <div class="field">
          <label class="field__label">models folder</label>
          <input class="input" value="models/" readonly />
        </div>
      </div>
    </div>
    <p class="hint">device & accent di-persist ke sqlite. accent picker jalan live.</p>
  </section>`;
}

// Registry view — dipakai router di app.js.
window.SUARA_VIEWS = {
  generate: viewGenerate,
  history: viewHistory,
  overrides: viewOverrides,
  models: viewModels,
  settings: viewSettings,
};
