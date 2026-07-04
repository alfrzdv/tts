"""Wrapper TTS Indonesia — facebook/mms-tts-ind (VITS via transformers)."""

from __future__ import annotations

import numpy as np

from . import _vits

MODEL_ID = "facebook/mms-tts-ind"


def synthesize(text: str) -> np.ndarray:
    """Teks Indonesia -> waveform mono float32 @ config.TARGET_SR."""
    return _vits.synth(MODEL_ID, text)
