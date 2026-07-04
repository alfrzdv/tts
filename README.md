# suara

desktop app (windows) buat generate audio ucapan dari teks pakai **suara hasil
voice-cloning** dari sample voice target (consent ada). ketik teks (campur
indonesia + inggris + slang) → generate → keluar file audio pakai suara target.

ini **bukan** real-time voice changer. file-based tts: sekali generate → satu file.

## pipeline

```
teks → [segmentasi bahasa] → [tts per segmen] → gabung → [rvc voice conversion] → audio final
        (langdetect)          (mms-ind / piper)  (concat)  (timbre = suara target)
```

user cuma liat 1 tombol Generate; empat tahap di atas transparan di background.

## status

| fase | isi | status |
|---|---|---|
| 0 | scaffold: folder, pywebview window, flask, sqlite | ✅ jalan |
| 1 | ui shell semua view (monolith), nav | ✅ jalan |
| 2 | pipeline tts (segmenter + tts indo/eng + concat) | ✅ jalan |
| 3 | rvc inference + model management | ✅ jalan (fairseq-free, lokal) |
| 4 | polish: history, overrides, tuning, gpu detect | ⬜ |
| 5 | batch + packaging (pyinstaller) | ⬜ |

## setup (dev)

> **python 3.11 wajib.** mesin ini default python 3.14 — torch/transformers/rvc
> belum punya wheel buat 3.14. semua pakai venv 3.11.

```bash
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python app.py
```

window monolith kebuka, statusbar `backend ok · idle`, boot log ijo = scaffold sehat.

## model & data

model tts/rvc **tidak** dibundle ke exe. taruh manual di `models/`:

```
models/
├── rvc/                       # .pth + .index hasil training (import ke app)
│   └── training_samples/      # sample suara mentah target (gitignored)
├── mms-ind/                   # tts indonesia
└── piper/                     # tts english
```

> **rvc training di luar scope app ini** (CLAUDE.md §1.3). training dilakukan
> terpisah (colab/lokal) dari `training_samples/`, hasil `.pth`+`.index`
> di-import ke app. app ini **inference only**.

## etika (jangan dihapus)

model suara ini clone dari orang real. consent udah ada dari yang bersangkutan
**buat keperluan ini**. aturan main:

- file model (`.pth`/`.index`) & sample training **tidak** disebar ke luar kesepakatan.
- output audio bukan buat impersonation yang merugikan/menipu pihak lain.
- kalau yang bersangkutan tarik consent, model & data terkait dihapus.
