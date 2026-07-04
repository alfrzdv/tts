"""Loader VITS bersama (facebook/mms-tts-*) via transformers.

Dipakai tts_indo (mms-tts-ind) & tts_eng (mms-tts-eng). Satu engine, dua
model — stack seragam, nggak perlu piper-phonemize (nggak ada wheel Windows
py3.11 yang reliable) maupun ffmpeg/onnxruntime.

Model di-load LAZY + di-cache global (CLAUDE.md §7.4: jangan re-load tiap
generate). Output di-resample ke config.TARGET_SR.
"""

from __future__ import annotations

import numpy as np

from .. import config
from . import audioutil

# Cache: model_id -> (model, tokenizer, native_sr). Diisi pas pertama dipakai.
_CACHE: dict[str, tuple] = {}
_DEVICE = "cpu"   # TODO(fase 3): "cuda" kalau tersedia (buat RVC yang berat)


def _load(model_id: str):
    """Load + cache VitsModel + tokenizer. Import torch/transformers di dalam
    biar startup app nggak nunggu import berat kalau belum generate."""
    if model_id in _CACHE:
        return _CACHE[model_id]

    import torch
    from transformers import AutoTokenizer, VitsModel

    model = VitsModel.from_pretrained(model_id).to(_DEVICE).eval()
    tok = AutoTokenizer.from_pretrained(model_id)
    sr = int(model.config.sampling_rate)
    _CACHE[model_id] = (model, tok, sr)
    return _CACHE[model_id]


def synth(model_id: str, text: str) -> np.ndarray:
    """Text -> waveform mono float32 @ config.TARGET_SR pakai model VITS `model_id`."""
    import torch

    text = (text or "").strip()
    if not text:
        return np.zeros(0, dtype=np.float32)

    model, tok, native_sr = _load(model_id)
    inputs = tok(text, return_tensors="pt").to(_DEVICE)
    with torch.no_grad():
        wave = model(**inputs).waveform[0].detach().cpu().numpy().astype(np.float32)

    return audioutil.resample_linear(wave, native_sr, config.TARGET_SR)
