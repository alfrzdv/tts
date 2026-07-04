# CLAUDE.md — Suara (Voice-Clone TTS Desktop App)

> Spec untuk Claude Code. Baca sampai habis sebelum nulis kode.
> **Cara kerja lo (Claude Code):** kirim skeleton + `# TODO:` dulu, jangan langsung full implementation. Komentar pakai Bahasa Indonesia. Delivery step-by-step per fase (jangan lompat fase). Kalau ada keputusan teknis yang gw (spec) salah atau ada cara yang lebih bener — **push back, jangan asal nurut.**

---

## ⭐ STATUS SAAT INI (update: 2026-07-04) — BACA DULU

**Fase 0-3 SELESAI & jalan end-to-end. Voice-cloning udah works** (user acc "udah oke"). Fase 4-5 belum.

### progress per fase
- ✅ **Fase 0** scaffold · ✅ **Fase 1** UI shell (5 view) · ✅ **Fase 2** pipeline TTS · ✅ **Fase 3** RVC inference + model management
- ✅ **Fase 4** polish — History/Overrides/Settings kesambung DB, GPU detection real di `/api/health`, output_dir functional (pywebview folder picker)
- ⬜ **Fase 5** batch + packaging (PyInstaller) — **NEXT**

### ⚠️ DEVIASI dari spec (udah disepakati, JANGAN di-"perbaiki" balik)
1. **Python 3.11 wajib** (mesin default 3.14 — nggak ada wheel torch/dkk). Semua lewat `.venv` (dibuat pakai `py -3.11`). **Run: `.venv\Scripts\python app.py`** — BUKAN `python` polos.
2. **TTS English: `facebook/mms-tts-eng`, BUKAN Piper.** piper-phonemize nggak ada wheel win/py3.11. Sekalian bikin stack seragam (VITS/transformers buat id & en).
3. **RVC engine: torch LOKAL fairseq-free, BUKAN ONNX/rvc-python.** fairseq & fairseq2 nggak bisa di-install (no wheel win+py3.11). Solusi: synthesizer+pipeline RVC-Project di-**vendor** ke `backend/pipeline/rvc_lib/`, content encoder fairseq diganti **ContentVec via transformers** (`lengyue233/content-vec-best`, `hidden_states[12]` buat v2), F0 pakai **torchcrepe** (model `tiny`), retrieval **faiss-cpu**. Ini beda dari §7.4/notebook-ONNX awal — ONNX di-abandon.
4. **Training RVC: Applio** (bukan RVC-WebUI klasik yang mati kena fairseq di Colab). Notebook: `notebooks/rvc_training_colab.ipynb`.

### state konkret
- **Model aktif**: `target-v1` (RVC v2, 40k, f0, contentvec) di `models/rvc/target-v1/` — checkpoint `target-v1_100e_21000s.pth` + `target-v1.index`. Udah ke-register & active di DB. Ada checkpoint epoch 10-60,100,110.
- **Perf**: inference CPU ~4 dtk/klip setelah warmup (net_g/hubert/index di-cache di `rvc.py`). Warmup pertama ~60 dtk (load model + reconstruct index 357MB). GPU (torch cu121) bisa dipasang buat ngebut — RTX 3050 6GB cukup.
- **Kualitas clone**: "agak jauh" tapi user acc oke. Batas fundamental: base MMS robotik + data training minim (35 voice-note pendek). Lever utama naikин kemiripan = **data training lebih banyak/bersih → re-train Applio** (engine inference udah siap, tinggal swap model). Pitch target = 0 (cewek). Knob: `index_rate` (mepet 1.0), `protect` (turun ke 0.1-0.15 = lebih nempel). Slider pitch/index udah ada di Generate view.
- **File demo**: `outputs/DEMO-fase3-*.wav`, `outputs/sweep*/`.
- **Gotcha**: kalau generate error 405 → ada python zombie pegang port 8765, kill dulu.

### Fase 4 — kelar (2026-07-04)
- **History/Overrides/Settings** sekarang kesambung DB nyata (MOCK dibuang dari `views.js`). CRUD: `/api/history` (list + DELETE `?file=1`), `/api/overrides` (GET/POST/PATCH/DELETE), `/api/settings` (GET/POST, allowlist).
- **GPU detection** beneran: `_detect_gpu()` cache torch cuda check, `_resolved_device()` gabung setting user (auto|cuda|cpu). Mesin ini lapor `cpu` (torch CPU build).
- **Settings persist**: device, accent, verbose, output_dir ke DB. Accent ke-apply pas boot.
- **output_dir functional**: Browse pakai pywebview `JsApi.pick_folder()`; orchestrator nulis ke output_dir setting; `/api/audio` cari di output_dir aktif → default.
- Catatan: tombol edit(pencil) per-row override di-drop (delete+add udah cukup).

### add-on setelah Fase 4 (2026-07-04)
- **Override elongation-aware**: kata yang huruf-nya di-panjangin tetap kena override + panjangnya di-transfer ke hasil. `gooning→guuning` bikin `goooooniiiiing`→`guuuuuniiiiing`. Struktur run beda (mis. `gw→gua`) = exact match biasa. (`overrides.py`)
- **State Generate persist**: teks + slider pitch/index + player output nggak ke-reset lagi pas pindah menu (`GEN_STATE`/`LAST_RESULT` di `app.js`).
- **Export MP3 + voice note (.ogg opus) TANPA ffmpeg**: pakai soundfile/libsndfile. `.ogg` opus = format voice message WA/Telegram. Endpoint `/api/export/<file>?format=mp3|opus`. 3 tombol export di player Generate. (blocker ffmpeg lama = kelar)

---

## 0. TL;DR — apa yang dibangun

Desktop app (Windows) yang nge-generate audio ucapan dari teks, pakai **suara hasil cloning** dari sample voice message temen gw (udah ada consent). User ngetik teks (campur Indonesia + Inggris + slang), pencet Generate, keluar audio pakai suara target. Kayak Google Translate TTS, tapi suaranya spesifik.

**Ini BUKAN real-time voice changer.** Ini file-based TTS. Sekali generate → satu file audio.

### Pipeline inti (2 tahap, jalan otomatis di background)
```
teks → [segmentasi bahasa] → [TTS per segmen] → gabung → [RVC voice conversion] → audio final
        (langdetect)          (MMS-ind / Piper-en)  (concat)   (timbre = suara target)
```

User cuma liat 1 tombol "Generate". Dua tahap di atas transparan.

---

## 1. Keputusan teknis & PUSHBACK yang harus lo pahami dulu

Sebelum ngoding, ini asumsi & trade-off yang udah diputusin. Kalau lo (Claude Code) lihat ada yang keliru pas implementasi, **stop dan bilang**, jangan diem-diem ganti.

1. **Bahasa Indonesia + code-switching itu titik lemah semua TTS open-source.** Nggak ada model yang native ngerti Indo-Inglish-slang. Pendekatan yang dipilih: **segmentasi bahasa per frasa**, generate tiap segmen dengan engine yang cocok, lalu gabung. Ini kompromi, bukan solusi sempurna. Ekspektasi: beberapa kata bakal kebaca "asal fonetik". Itu WAJAR dan bukan bug.

2. **Slang (`gw`, `lo`, `anjir`, `wkwk`) nggak akan pernah kebaca "bener".** Nggak ada dictionary-nya. App harus nyediain **override pengucapan** (user bisa mapping "busy" → "bisi", "wkwk" → "haha") — ini fitur wajib, bukan nice-to-have. Tanpa ini app-nya frustrating dipake.

3. **RVC butuh model hasil training (.pth + .index).** Spec ini **TIDAK** mencakup pipeline training RVC. Training dilakukan terpisah (Colab/lokal) dan file model-nya di-import ke app. App ini fokus **inference doang**. Kalau nanti mau training dimasukin ke app, itu fase terpisah — jangan diborong sekarang.

4. **GPU sangat disarankan.** CPU-only bisa jalan tapi lambat (bisa 10-30x lebih lama). App harus detect ada CUDA atau nggak, dan kasih tau user estimasi. Jangan bikin app yang "hang" tanpa kabar pas CPU inference lama.

5. **Stack pywebview + Flask itu bagus buat UI + orchestration, TAPI inference audio harus jalan di thread/subprocess terpisah.** Jangan taruh model loading atau inference di dalam request handler Flask yang blocking — UI bakal freeze. Pakai background worker + polling status (atau SSE). Ini penting, jangan skip.

6. **Model TTS/RVC berat (ratusan MB - beberapa GB).** Jangan bundle ke PyInstaller exe. Model di-download/di-taruh di folder terpisah (`models/`), app nunjuk ke situ. Exe-nya tetep ramping.

---

## 2. Tech stack

| Layer | Pilihan | Catatan |
|---|---|---|
| UI shell | pywebview | window native, no browser chrome |
| Backend | Flask | orchestration + API lokal, jangan buat inference blocking |
| Frontend | HTML/CSS/JS vanilla | **UI pakai Monolith design system** (lihat §6) |
| DB | SQLite | history, settings, pronunciation overrides |
| TTS Indo | `facebook/mms-tts-ind` (transformers) | segmen Bahasa Indonesia |
| TTS Eng | Piper (atau XTTS-v2 en) | segmen Bahasa Inggris — **lo evaluasi mana yang lebih ringan & natural, kasih rekomendasi** |
| Language detect | `langdetect` atau `fasttext-langdetect` | per-frasa, bukan per-kalimat penuh |
| Voice conversion | RVC (inference only) | butuh `.pth` + `.index` dari training terpisah |
| Audio processing | `ffmpeg`, `soundfile`, `numpy`, `pydub` | concat, resample, trim, export |
| Packaging | PyInstaller | exe ramping, model di luar bundle |

> **PUSHBACK POINT:** Piper vs XTTS buat English — Piper jauh lebih ringan & cepat tapi suaranya lebih "TTS klasik"; XTTS lebih natural tapi berat + butuh GPU. Karena outputnya toh bakal di-convert lagi lewat RVC (yang nentuin timbre akhir), **naturalness base TTS jadi kurang kritis** — timbre-nya diganti RVC. Jadi gw condong ke **Piper** biar ringan. Tapi lo cek dulu: apakah kualitas prosodi Piper cukup buat di-feed ke RVC tanpa artifact aneh. Kalau nggak, baru naik ke XTTS. Kasih gw rekomendasi lo sebelum lanjut fase 3.

---

## 3. Arsitektur folder

```
suara/
├── app.py                  # entrypoint pywebview + Flask
├── backend/
│   ├── __init__.py
│   ├── server.py           # Flask routes / API lokal
│   ├── db.py               # SQLite schema + query helpers
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── segmenter.py     # deteksi bahasa + split teks jadi segmen
│   │   ├── tts_indo.py      # wrapper MMS-tts-ind
│   │   ├── tts_eng.py       # wrapper Piper/XTTS
│   │   ├── concat.py        # gabung segmen audio + handle micro-gap
│   │   ├── rvc.py           # RVC inference wrapper
│   │   └── orchestrator.py  # jalanin full pipeline, lapor progress
│   ├── worker.py           # background job runner (thread/queue)
│   └── overrides.py        # pronunciation override lookup + apply
├── frontend/
│   ├── index.html
│   ├── styles/             # Monolith tokens + app css
│   ├── js/
│   └── assets/
├── models/                 # TAROK model di sini (gitignore-d)
│   ├── rvc/                # .pth + .index
│   ├── mms-ind/
│   └── piper/
├── outputs/                # audio hasil generate (default)
├── data/
│   └── suara.db            # SQLite
├── requirements.txt
├── build.spec              # PyInstaller
└── README.md
```

---

## 4. Fitur (scoped, per prioritas)

### P0 — Core (harus ada di MVP)
- **Input teks** multi-line, character counter, tombol Generate.
- **Pipeline generate** (segmentasi → TTS → concat → RVC) jalan di background worker, UI nggak freeze.
- **Progress indicator** yang nunjukin tahap: `segmenting → tts → converting → done`. Bukan spinner buta.
- **Audio player** built-in habis generate: play/pause/scrub + waveform sederhana.
- **Export** ke `.wav` dan `.mp3` (pilih folder).
- **Pronunciation overrides**: tabel mapping teks→ejaan-fonetik yang di-apply sebelum TTS. Editable di UI. (Lihat §1.2 — ini wajib.)

### P1 — Penting
- **History/library** (SQLite): teks + path audio + timestamp + param. Bisa replay, re-export, hapus.
- **Voice tuning**: slider pitch (semitone), index rate / similarity RVC.
- **Model management**: liat model aktif, import `.pth`+`.index`, switch model.
- **GPU/CPU detection + toggle**, tampilkan estimasi waktu.

### P2 — Nice to have (JANGAN dikerjain sebelum P0/P1 kelar)
- **Batch mode**: paste banyak baris → generate banyak file sekaligus.
- Settings: output folder default, tema aksen Monolith (green/amber/cyan).
- Waveform editor / trim manual sebelum export.

> **Scope discipline:** kerjain P0 sampai jalan end-to-end DULU. Jangan mulai P1 sebelum P0 bisa generate 1 audio utuh dari teks. Jangan sentuh P2 sebelum P1 kelar.

---

## 5. Skema database (SQLite)

Skeleton — lo lengkapin, tapi jangan over-engineer.

```sql
-- generasi audio yang udah dibuat
CREATE TABLE generations (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    model_id INTEGER,
    pitch REAL DEFAULT 0,
    index_rate REAL DEFAULT 0.75,
    duration_sec REAL,
    created_at TEXT DEFAULT (datetime('now'))
    -- TODO: tambah kolom kalau perlu (status, error_msg buat batch)
);

-- mapping pengucapan custom (busy -> bisi, wkwk -> haha, dst)
CREATE TABLE pronunciation_overrides (
    id INTEGER PRIMARY KEY,
    match_text TEXT NOT NULL UNIQUE,   -- kata/frasa yang di-match (case-insensitive)
    replace_with TEXT NOT NULL,        -- ganti jadi ejaan fonetik ini
    enabled INTEGER DEFAULT 1
);

-- model suara yang ke-import
CREATE TABLE voice_models (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    pth_path TEXT NOT NULL,
    index_path TEXT,
    is_active INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

-- settings key-value
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
```

---

## 6. UI — Monolith design system

UI **wajib** pakai Monolith. Karakternya: dark cold near-black (hue ~225), **all-monospace**, sharp corners, hairline border (bukan shadow), aksen = putih. Copy terse & lowercase kayak log output. No emoji.

### Aturan yang harus dipatuhi
- **Font:** Martian Mono (display/heading/angka besar) + JetBrains Mono (body/UI). Load dari Google Fonts.
- **Warna:** near-black surface ramp (`#06080b` void → `#141923` card), teks putih→redup, border hairline 1px. Aksen putih. Semantic (ok/warn/danger) cuma buat dot & text kecil, jangan block warna gede.
- **Casing:** UPPERCASE buat label/kicker/section head (`INPUT`, `MODELS · 1`, `RUNTIME`). Title Case buat tombol (`Generate`, `Export`, `Add Override`). lowercase buat body & log line.
- **Ikon:** Lucide (CDN `https://unpkg.com/lucide@latest`), thin stroke, monochrome. No emoji sama sekali.
- **Motion:** crisp & pendek (60–280ms). Signature: block cursor blink, progress sweep indeterminate. Hormati `prefers-reduced-motion`.
- **Corner:** sharp — radius `md 5px` default, `xl 12px` buat window.
- **Copy style:** status over adjectives. `generate complete · 4.2s`, BUKAN "Berhasil membuat audio!". Struktur baris pakai `· → ✓ ✕`.

### Layout desktop (chrome tokenized)
- Titlebar atas 38px (nama app + window controls).
- Statusbar bawah 26px (status pipeline: `idle` / `gpu: cuda` / `generating · tts 2/3`).
- Sidebar kiri 240px: nav antar view (Generate / History / Overrides / Models / Settings).
- Content area scroll sendiri.

### View utama
1. **Generate** — text input gede + counter, tombol Generate, progress log (gaya terminal), player + waveform, tombol export.
2. **History** — tabel generation (timestamp · durasi · potongan teks · action replay/export/hapus).
3. **Overrides** — tabel mapping pengucapan, tambah/edit/hapus, toggle enable.
4. **Models** — list voice model, import, set-active.
5. **Settings** — output folder, GPU toggle, tema aksen, path model.

> Reference desktop UI ada di skill Monolith (`ui_kits/desktop/` — Monolith Console). Tiru metrik chrome & pola terminal-nya. Signature component `Terminal` cocok banget buat progress log pipeline.

---

## 7. Detail pipeline (yang paling gampang salah)

### 7.1 Segmenter (`segmenter.py`)
- Input: teks mentah. Output: list segmen `[{text, lang}]`.
- **Jangan** deteksi bahasa per-kalimat penuh — code-switching sering di tengah kalimat (`gw lagi busy banget hari ini`). Deteksi per-frasa/kata-group.
- Apply pronunciation overrides **sebelum** segmentasi (biar "busy"→"bisi" ke-route ke TTS Indo).
- `# TODO:` handle edge case — angka, tanda baca, emoji (strip), URL.

### 7.2 TTS per segmen
- Segmen `id` → MMS-tts-ind. Segmen `en` → Piper.
- **Samain sample rate** semua output segmen sebelum concat (resample ke 1 target, misal 22050 atau 24000). Beda sample rate = concat berantakan.

### 7.3 Concat (`concat.py`)
- Gabung segmen jadi 1 audio. **Handle micro-gap** antar segmen — kasih jeda natural kecil (~80-150ms) biar nggak nabrak, tapi jangan kegedean biar nggak patah-patah.
- `# TODO:` normalize loudness antar segmen (segmen Indo & Eng bisa beda volume).

### 7.4 RVC inference (`rvc.py`)
- Input: audio hasil concat + model aktif (.pth/.index) + param (pitch, index_rate).
- Output: audio final dengan timbre target.
- **Load model sekali, cache** — jangan re-load tiap generate (lambat). Tapi hati-hati VRAM kalau ganti model.
- `# TODO:` fallback ke CPU kalau CUDA nggak ada, dengan warning ke user.

### 7.5 Orchestrator + worker
- Orchestrator jalanin 7.1→7.4 berurutan, lapor progress tiap tahap ke worker.
- Worker expose status yang bisa di-poll frontend (`GET /status/<job_id>`) atau SSE.
- **Frontend polling, backend nggak blocking.** Ini inti biar UI nggak freeze.

---

## 8. Urutan kerja (fase — kirim per fase, tunggu review)

**Fase 0 — Scaffold.** Struktur folder, `app.py` (pywebview buka window kosong ber-Monolith), Flask hidup, SQLite ke-init dengan skema §5. Belum ada pipeline. → Kirim, tunggu gw cek.

**Fase 1 — UI shell.** Semua view (§6) ke-render dengan Monolith, navigasi jalan, tapi masih dummy/mock data. Belum ada inference. → Kirim.

**Fase 2 — Pipeline TTS (tanpa RVC).** Segmenter + TTS Indo + TTS Eng + concat. Bisa generate audio suara netral (belum di-clone) dari teks campur. Ini buat validasi kualitas base TTS + segmentasi DULU sebelum invest RVC. → Kirim + **kasih gw sample audio hasilnya biar gw nilai**.

**Fase 3 — RVC.** Tambah RVC inference di ujung pipeline. Model management (import .pth/.index). Full pipeline jalan end-to-end. → Kirim + sample.

**Fase 4 — Polish.** History, overrides UI, voice tuning, GPU detection, progress log rapih. → Kirim.

**Fase 5 — Batch + packaging.** Batch mode (kalau masih perlu), PyInstaller build.spec, exe ramping. → Kirim.

> Jangan lompat fase. Tiap fase harus jalan sebelum lanjut. Kalau ketemu blocker teknis di tengah fase, stop & lapor — jangan improvisasi diem-diem.

---

## 9. Hal yang gw (Claude Code) HARUS lakuin

- Komentar kode Bahasa Indonesia.
- Skeleton + `# TODO:` dulu tiap file baru, jangan langsung full.
- Push back kalau ada keputusan spec yang keliru atau ada cara lebih baik (§1, §2 Piper-vs-XTTS, dst).
- Kasih rekomendasi di titik keputusan (Piper vs XTTS di fase 2, sample rate target, dll) — jangan asal pilih diem-diem.
- Tiap fase: kasih instruksi cara jalanin + apa yang harus gw cek.

## 10. Hal yang JANGAN dilakuin

- Jangan borong semua fase sekaligus.
- Jangan bundle model ke exe.
- Jangan taruh inference di request handler blocking.
- Jangan over-engineer DB / abstraksi yang belum perlu.
- Jangan janji kualitas "sempurna" buat slang/code-switching — set ekspektasi jujur.

---

## 11. Catatan etis (jangan dihapus dari repo)

Model suara ini clone dari orang real. Consent udah ada dari yang bersangkutan **buat keperluan ini**. Aturan main yang tertanam di project:
- Model file (`.pth`/`.index`) & sample training **tidak** disebar ke luar kesepakatan.
- Output audio bukan buat impersonation yang merugikan/menipu pihak lain.
- Kalau yang bersangkutan mau tarik consent, model & data terkait dihapus.

Taruh ringkasan ini juga di `README.md`.
