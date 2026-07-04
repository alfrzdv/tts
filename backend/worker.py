"""Background job runner — inference jalan di thread terpisah (CLAUDE.md §1.5).

Request handler Flask cuma enqueue + baca status; kerja berat (load model,
TTS) di worker thread. Frontend polling GET /api/status/<job_id>.

Implementasi sederhana: satu worker thread + antrian. Cukup buat single-user
desktop app; jangan over-engineer (queue distributed dll) — belum perlu.
"""

from __future__ import annotations

import queue
import threading
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from .pipeline import orchestrator


@dataclass
class Job:
    """State satu job generate yang bisa di-poll frontend."""
    id: str
    text: str
    params: dict[str, Any] = field(default_factory=dict)
    stage: str = "queued"          # queued|segmenting|tts|concat|converting|done|error
    progress: float = 0.0          # 0..1 dalam tahap berjalan
    note: str = ""
    result: dict | None = None     # metadata dari orchestrator pas selesai
    error: str | None = None

    def public(self) -> dict:
        return asdict(self)


_JOBS: dict[str, Job] = {}
_LOCK = threading.Lock()
_Q: "queue.Queue[str]" = queue.Queue()
_STARTED = False


def _set(job: Job, **kw) -> None:
    with _LOCK:
        for k, v in kw.items():
            setattr(job, k, v)


def _run(job: Job) -> None:
    """Jalanin orchestrator buat satu job, update state tiap tahap."""
    def progress(stage: str, frac: float, note: str = "") -> None:
        _set(job, stage=stage, progress=frac, note=note)

    try:
        result = orchestrator.generate(
            job.text,
            pitch=float(job.params.get("pitch", 0.0)),
            index_rate=float(job.params.get("index_rate", 0.75)),
            on_progress=progress,
        )
        _set(job, stage="done", progress=1.0, result=result)
    except Exception as e:  # noqa: BLE001 — laporkan apa pun ke UI
        _set(job, stage="error", error=str(e))


def _loop() -> None:
    while True:
        job_id = _Q.get()
        job = _JOBS.get(job_id)
        if job is not None:
            _run(job)
        _Q.task_done()


def start() -> None:
    """Nyalain worker thread sekali (dipanggil pas server up)."""
    global _STARTED
    if _STARTED:
        return
    threading.Thread(target=_loop, daemon=True, name="suara-worker").start()
    _STARTED = True


def enqueue(text: str, params: dict[str, Any] | None = None) -> str:
    """Bikin job baru, masukin antrian, return job_id."""
    job = Job(id=uuid.uuid4().hex[:12], text=text, params=params or {})
    with _LOCK:
        _JOBS[job.id] = job
    _Q.put(job.id)
    return job.id


def get(job_id: str) -> dict | None:
    with _LOCK:
        job = _JOBS.get(job_id)
        return job.public() if job else None
