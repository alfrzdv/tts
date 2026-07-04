"""Helper audio kecil — resample, normalize, tulis wav. Numpy-only (no ffmpeg).

Sengaja ringan: Fase 2 cuma butuh WAV. Export mp3 (butuh ffmpeg) ditunda
ke fase polish. RVC (Fase 3) handle resample final ke input model-nya sendiri.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf


def resample_linear(wave: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Resample mono float32 pakai interpolasi linear.

    Bukan kualitas studio, tapi cukup: output toh masuk RVC lagi. Dipakai
    biar semua segmen seragam di TARGET_SR sebelum concat (CLAUDE.md §7.2).
    """
    if sr_in == sr_out or wave.size == 0:
        return wave.astype(np.float32, copy=False)
    n_out = int(round(wave.shape[0] * sr_out / sr_in))
    x_old = np.linspace(0.0, 1.0, num=wave.shape[0], endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
    return np.interp(x_new, x_old, wave).astype(np.float32)


def rms_normalize(wave: np.ndarray, target_rms: float = 0.1) -> np.ndarray:
    """Setarakan loudness segmen (Indo vs Eng bisa beda volume, §7.3).

    Normalisasi ke RMS target, lalu clamp peak biar nggak clip.
    """
    if wave.size == 0:
        return wave
    rms = float(np.sqrt(np.mean(wave.astype(np.float64) ** 2)))
    if rms < 1e-6:
        return wave
    out = wave * (target_rms / rms)
    peak = float(np.max(np.abs(out)))
    if peak > 0.99:
        out = out * (0.99 / peak)
    return out.astype(np.float32)


def write_wav(path: str | Path, wave: np.ndarray, sr: int) -> float:
    """Tulis wav mono float32. Return durasi detik."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), wave, sr, subtype="PCM_16")
    return float(wave.shape[0] / sr) if sr else 0.0
