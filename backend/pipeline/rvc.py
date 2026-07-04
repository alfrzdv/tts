"""RVC inference wrapper — tahap terakhir: ganti timbre jadi suara target.

INFERENCE ONLY (CLAUDE.md §1.3). Model dilatih di Colab (Applio), app cuma
jalanin `.pth` + `.index` hasilnya.

ENGINE: RVC v2 di-jalanin LOKAL pakai torch (bukan fairseq/onnx). Fairseq
diganti ContentVec via transformers (lihat rvc_lib/hubert.py) — karena fairseq
nggak bisa di-install di Windows/py3.11. Sisanya (synthesizer, pipeline, faiss)
vendored dari RVC-Project di rvc_lib/. F0 pakai torchcrepe (pip-clean).

Semua komponen berat (net_g, hubert, pipeline) di-load SEKALI & di-cache
(CLAUDE.md §7.4). Model aktif diganti → cache net_g/index di-refresh.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import config
from . import audioutil

# Cache global -------------------------------------------------------------
_HUBERT = None          # HubertWrapper (ContentVec) — dipakai semua model
_PIPE = None            # Pipeline (per tgt_sr)
_NET_CACHE: dict = {}   # pth_path -> (net_g, tgt_sr, version, if_f0)
_INDEX_CACHE: dict = {} # index_path -> (faiss_index, big_npy)  [reconstruct sekali]


def _load_index(index_path: str):
    """Baca faiss index + reconstruct semua vektor SEKALI, cache per path.
    Index bisa ratusan MB → jangan diulang tiap generate."""
    if not index_path:
        return None, None
    if index_path in _INDEX_CACHE:
        return _INDEX_CACHE[index_path]
    import faiss
    try:
        idx = faiss.read_index(index_path)
        big_npy = idx.reconstruct_n(0, idx.ntotal)
        _INDEX_CACHE[index_path] = (idx, big_npy)
    except Exception:
        _INDEX_CACHE[index_path] = (None, None)
    return _INDEX_CACHE[index_path]


@dataclass
class _Cfg:
    """Config minimal yang dibutuhin Pipeline RVC (CPU, non-half)."""
    x_pad: int = 1
    x_query: int = 6
    x_center: int = 38
    x_max: int = 41
    is_half: bool = False
    device: str = "cpu"


def _resolve(p: str):
    """Path absolut dibiarin; path relatif diresolve ke root project."""
    from pathlib import Path
    path = Path(p)
    return path if path.is_absolute() else (config.ROOT / path)


def _device() -> str:
    try:
        import torch
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def is_available() -> bool:
    """Engine siap? (torch + transformers + faiss + modul vendored ada)."""
    try:
        import faiss  # noqa: F401
        import torch  # noqa: F401
        from transformers import HubertModel  # noqa: F401
        from .rvc_lib.infer_pack.models import SynthesizerTrnMs768NSFsid  # noqa: F401
        return True
    except Exception:
        return False


def _get_hubert():
    global _HUBERT
    if _HUBERT is None:
        from .rvc_lib.hubert import HubertWrapper
        _HUBERT = HubertWrapper().to(_device()).eval()
    return _HUBERT


def _get_pipeline(tgt_sr: int):
    global _PIPE
    # Pipeline nyimpen tgt_sr; kalau ganti model beda sr, bikin ulang.
    if _PIPE is None or _PIPE.tgt_sr != tgt_sr:
        from .rvc_lib.pipeline import Pipeline
        cfg = _Cfg(device=_device())
        _PIPE = Pipeline(tgt_sr, cfg)
        _PIPE.tgt_sr = tgt_sr
    return _PIPE


def _load_net(pth_path: str):
    """Load synthesizer + weight dari .pth, cache per path."""
    if pth_path in _NET_CACHE:
        return _NET_CACHE[pth_path]
    import torch
    from .rvc_lib.infer_pack.models import (
        SynthesizerTrnMs256NSFsid,
        SynthesizerTrnMs256NSFsid_nono,
        SynthesizerTrnMs768NSFsid,
        SynthesizerTrnMs768NSFsid_nono,
    )

    cpt = torch.load(pth_path, map_location="cpu", weights_only=False)
    tgt_sr = cpt["config"][-1]
    if_f0 = cpt.get("f0", 1)
    version = cpt.get("version", "v1")

    # Pilih arsitektur sesuai versi + ada-tidaknya f0.
    if version == "v1":
        Synth = SynthesizerTrnMs256NSFsid if if_f0 == 1 else SynthesizerTrnMs256NSFsid_nono
    else:
        Synth = SynthesizerTrnMs768NSFsid if if_f0 == 1 else SynthesizerTrnMs768NSFsid_nono

    net_g = Synth(*cpt["config"], is_half=False)
    del net_g.enc_q                       # encoder posterior nggak dipakai inference
    net_g.load_state_dict(cpt["weight"], strict=False)
    net_g = net_g.float().to(_device()).eval()

    _NET_CACHE[pth_path] = (net_g, int(tgt_sr), version, int(if_f0))
    return _NET_CACHE[pth_path]


def convert(
    wave: np.ndarray,
    pth_path: str,
    index_path: str | None = None,
    pitch: float = 0.0,
    index_rate: float = 0.75,
) -> np.ndarray:
    """Konversi timbre `wave` (@ config.TARGET_SR) jadi suara target.

    Return waveform float32 @ config.TARGET_SR.
    """
    if str(pth_path).lower().endswith(".onnx"):
        raise RuntimeError("engine ini pakai .pth (bukan .onnx). Import file .pth.")

    import librosa

    # Resolve path relatif terhadap root project (biar tahan beda CWD).
    pth_path = str(_resolve(pth_path))
    index_path = str(_resolve(index_path)) if index_path else ""

    net_g, tgt_sr, version, if_f0 = _load_net(pth_path)
    hubert = _get_hubert()
    pipe = _get_pipeline(tgt_sr)

    # RVC pipeline minta audio mono @16k (input hubert). wave kita @TARGET_SR.
    audio16k = librosa.resample(
        wave.astype(np.float32), orig_sr=config.TARGET_SR, target_sr=16000
    )

    faiss_index, big_npy = _load_index(index_path)

    times = [0.0, 0.0, 0.0]
    audio_out = pipe.pipeline(
        model=hubert,
        net_g=net_g,
        sid=0,
        audio=audio16k,
        input_audio_path="suara",       # dummy (cache key harvest, nggak kepake)
        times=times,
        f0_up_key=int(round(pitch)),
        f0_method="crepe",              # pip-clean, no rmvpe.pt (lihat modul)
        file_index=index_path or "",
        index_rate=float(index_rate),
        if_f0=if_f0,
        filter_radius=3,
        tgt_sr=tgt_sr,
        resample_sr=0,                  # 0 = jangan resample di dalam pipeline
        rms_mix_rate=0.25,
        version=version,
        protect=0.33,
        index=faiss_index,              # pre-loaded & cached
        big_npy=big_npy,
    )
    # pipeline balikin int16 @ tgt_sr → normalisasi float32 @ TARGET_SR.
    audio_out = audio_out.astype(np.float32) / 32768.0
    if tgt_sr != config.TARGET_SR:
        audio_out = audioutil.resample_linear(audio_out, tgt_sr, config.TARGET_SR)
    return audio_out
