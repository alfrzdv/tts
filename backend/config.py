"""Konfigurasi path & konstanta global Suara.

Semua path diturunkan dari root project biar konsisten baik pas dev
maupun pas nanti dibungkus PyInstaller (di mana __file__ bisa beda).
Model TTS/RVC TIDAK dibundle ke exe — mereka hidup di folder `models/`
yang ditunjuk dari sini (lihat CLAUDE.md §1.6).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _project_root() -> Path:
    """Cari root project.

    - Mode dev: root = folder dua tingkat di atas file ini (backend/config.py).
    - Mode frozen (PyInstaller): pakai folder tempat exe berada, biar
      folder `models/`, `outputs/`, `data/` tetap di sebelah exe.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


ROOT = _project_root()

# --- Folder utama -----------------------------------------------------------
MODELS_DIR = ROOT / "models"

# Arahkan cache HuggingFace ke dalam models/ biar rapi + ke-gitignore
# (model MMS-tts nggak dibundle ke exe, CLAUDE.md §1.6). Diset SEBELUM
# transformers di-import di mana pun.
os.environ.setdefault("HF_HOME", str(MODELS_DIR / "hf-cache"))
RVC_DIR = MODELS_DIR / "rvc"            # .pth + .index + sample training
MMS_DIR = MODELS_DIR / "mms-ind"       # TTS Indonesia
PIPER_DIR = MODELS_DIR / "piper"       # TTS English
OUTPUTS_DIR = ROOT / "outputs"         # hasil generate default
DATA_DIR = ROOT / "data"               # SQLite dll
FRONTEND_DIR = ROOT / "frontend"

DB_PATH = DATA_DIR / "suara.db"

# --- Audio ------------------------------------------------------------------
# Target sample rate seragam sebelum concat (lihat CLAUDE.md §7.2).
# 24000 dipilih: MMS-tts-ind native 16k, Piper 22.05k, RVC umumnya 40k/48k.
# 24k = kompromi enak buat concat sebelum di-resample lagi ke input RVC.
# TODO(fase 2): validasi angka ini pas TTS beneran jalan.
TARGET_SR = 24000

# --- App metadata -----------------------------------------------------------
APP_NAME = "suara"
APP_VERSION = "0.0.1"          # fase 0 — scaffold
HOST = "127.0.0.1"
PORT = 8765                     # port lokal Flask (loopback only)


def ensure_dirs() -> None:
    """Bikin folder runtime yang wajib ada. Aman dipanggil berkali-kali."""
    for d in (MODELS_DIR, RVC_DIR, MMS_DIR, PIPER_DIR, OUTPUTS_DIR, DATA_DIR):
        os.makedirs(d, exist_ok=True)
