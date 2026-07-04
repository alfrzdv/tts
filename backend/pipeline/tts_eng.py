"""Wrapper TTS English.

KEPUTUSAN (resolusi pushback CLAUDE.md §2 Piper-vs-XTTS): pakai
**facebook/mms-tts-eng** (VITS via transformers), BUKAN Piper maupun XTTS.

Alasan:
  - Output base TTS toh di-convert ulang lewat RVC (timbre akhir dari RVC),
    jadi naturalness base kurang kritis — argumen yang sama yang bikin spec
    condong ke Piper.
  - Piper butuh `piper-phonemize` yang nggak punya wheel reliable buat
    Windows + Python 3.11 → install-nya rawan gagal.
  - MMS-eng = engine & API yang SAMA dengan MMS-ind (VitsModel). Stack
    seragam, satu jalur download, no ffmpeg/onnxruntime.
  - XTTS kelewat berat buat RTX 3050 6GB kalau barengan RVC.

Kalau nanti butuh prosodi Inggris lebih natural, Piper/XTTS bisa masuk
sebagai engine opsional — tapi buat MVP ini MMS-eng cukup.
"""

from __future__ import annotations

import numpy as np

from . import _vits

MODEL_ID = "facebook/mms-tts-eng"


def synthesize(text: str) -> np.ndarray:
    """Teks Inggris -> waveform mono float32 @ config.TARGET_SR."""
    return _vits.synth(MODEL_ID, text)
