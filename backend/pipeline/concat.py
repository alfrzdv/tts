"""Gabung segmen audio jadi satu waveform utuh (CLAUDE.md §7.3).

Asumsi: semua segmen udah di config.TARGET_SR (dijamin _vits.synth).
  - normalize loudness tiap segmen (Indo vs Eng bisa beda volume).
  - sisipkan micro-gap ~110ms antar segmen biar nggak nabrak, tapi jangan
    kegedean biar nggak patah-patah.
"""

from __future__ import annotations

import numpy as np

from .. import config
from . import audioutil


def concat_segments(waves: list[np.ndarray], gap_ms: int = 110) -> np.ndarray:
    """Sambung list waveform (@ TARGET_SR) + jeda `gap_ms` di antaranya."""
    parts = [w for w in waves if w is not None and w.size > 0]
    if not parts:
        return np.zeros(0, dtype=np.float32)

    gap = np.zeros(int(config.TARGET_SR * gap_ms / 1000), dtype=np.float32)
    out: list[np.ndarray] = []
    for i, w in enumerate(parts):
        out.append(audioutil.rms_normalize(w))
        if i < len(parts) - 1:
            out.append(gap)
    return np.concatenate(out).astype(np.float32)
