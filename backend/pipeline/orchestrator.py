"""Orchestrator — jalanin full pipeline berurutan + lapor progress (§7.5).

Fase 2: overrides -> segmenter -> tts per segmen -> concat -> tulis wav.
RVC (tahap 'converting') masih di-SKIP sampai Fase 3 (butuh model .pth/.index).
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from .. import config, db, overrides
from . import concat, rvc, segmenter, tts_eng, tts_indo
from . import audioutil

# Tahap pipeline — buat progress log frontend.
STAGES = ("segmenting", "tts", "concat", "converting", "done")

ProgressFn = Callable[[str, float, str], None]  # (stage, fraction, note)


def _noop(stage: str, frac: float, note: str = "") -> None:
    pass


def generate(
    text: str,
    pitch: float = 0.0,
    index_rate: float = 0.75,
    on_progress: ProgressFn | None = None,
) -> dict:
    """Jalanin pipeline, tulis wav ke outputs/, return metadata.

    Return: {audio_path, duration_sec, n_segments, rvc: bool}
    """
    cb = on_progress or _noop
    t0 = time.time()

    # 1) overrides + segmentasi -------------------------------------------
    cb("segmenting", 0.0, "apply overrides + detect lang")
    prepared = overrides.apply_overrides(text)
    segs = segmenter.segment(prepared)
    if not segs:
        raise ValueError("teks kosong setelah normalisasi")
    cb("segmenting", 1.0, f"{len(segs)} segmen")

    # 2) tts per segmen ---------------------------------------------------
    waves = []
    for i, seg in enumerate(segs):
        cb("tts", i / len(segs), f"{seg.lang}: {seg.text[:32]}")
        synth = tts_indo.synthesize if seg.lang == "id" else tts_eng.synthesize
        waves.append(synth(seg.text))
    cb("tts", 1.0, f"{len(segs)} segmen ok")

    # 3) concat -----------------------------------------------------------
    cb("concat", 0.0, "merge + normalize")
    merged = concat.concat_segments(waves)
    cb("concat", 1.0, "")

    # 4) rvc voice conversion --------------------------------------------
    # Jalanin kalau ada model aktif + engine siap; kalau nggak, SKIP (suara
    # tetap netral, bukan gagal). Ini bikin app tetap kepake sebelum model ada.
    used_rvc = False
    model = db.get_active_model()
    if model and rvc.is_available():
        onnx_path = model.get("pth_path") or ""
        try:
            cb("converting", 0.0, f"rvc · {model.get('name','')}")
            merged = rvc.convert(
                merged, onnx_path, model.get("index_path"),
                pitch=pitch, index_rate=index_rate,
            )
            used_rvc = True
            cb("converting", 1.0, "timbre applied")
        except NotImplementedError:
            cb("converting", 1.0, "skipped · rvc engine belum divalidasi")
        except Exception as e:  # noqa: BLE001
            cb("converting", 1.0, f"skipped · rvc error: {e}")
    else:
        cb("converting", 1.0, "skipped · no active model")

    # 5) tulis output -----------------------------------------------------
    # Honor setting output_dir (Settings view); fallback ke default kalau
    # kosong / folder-nya nggak valid.
    out_dir = Path(db.get_setting("output_dir") or config.OUTPUTS_DIR)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        out_dir = Path(config.OUTPUTS_DIR)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = out_dir / f"suara-{stamp}.wav"
    duration = audioutil.write_wav(out_path, merged, config.TARGET_SR)

    # simpan ke history (dipakai Fase 4). model_id cuma diisi kalau RVC kepake.
    try:
        with db.cursor() as cur:
            cur.execute(
                "INSERT INTO generations(text, audio_path, model_id, pitch, "
                "index_rate, duration_sec, status) VALUES (?,?,?,?,?,?, 'done')",
                (
                    text, str(out_path),
                    (model.get("id") if (model and used_rvc) else None),
                    pitch, index_rate, duration,
                ),
            )
    except Exception:
        pass  # history opsional, jangan gagalin generate gara-gara ini

    cb("done", 1.0, f"{duration:.1f}s · {time.time() - t0:.1f}s wall")
    return {
        "audio_path": str(out_path),
        "filename": out_path.name,
        "duration_sec": duration,
        "n_segments": len(segs),
        "rvc": used_rvc,
    }
