"""Flask server lokal Suara — orchestration + API.

PENTING (CLAUDE.md §1.5): request handler di sini TIDAK boleh blocking
buat inference. Model loading / TTS / RVC nanti dijalanin di background
worker (backend/worker.py), route cuma enqueue job + lapor status.
Di Fase 0 belum ada pipeline — server cuma serve frontend + health check.
"""

from __future__ import annotations

import platform

from flask import Flask, jsonify, request, send_from_directory

from . import config, db, worker

# Cache hasil deteksi GPU — import torch mahal, cuma sekali per proses.
_GPU_INFO: dict | None = None


def _detect_gpu() -> dict:
    """Deteksi CUDA sekali, cache hasilnya. Aman kalau torch belum keinstall."""
    global _GPU_INFO
    if _GPU_INFO is not None:
        return _GPU_INFO
    info = {"cuda_available": False, "gpu_name": None}
    try:
        import torch

        if torch.cuda.is_available():
            info["cuda_available"] = True
            info["gpu_name"] = torch.cuda.get_device_name(0)
    except Exception:
        pass  # torch belum ada / error → anggap CPU-only
    _GPU_INFO = info
    return info


def _resolved_device() -> str:
    """Device efektif = gabungan setting user (auto|cuda|cpu) + hardware nyata."""
    pref = db.get_setting("device", "auto") or "auto"
    gpu = _detect_gpu()
    if pref == "cpu":
        return "cpu"
    if pref == "cuda":
        return "cuda" if gpu["cuda_available"] else "cpu"  # fallback aman
    # auto
    return "cuda" if gpu["cuda_available"] else "cpu"


def create_app() -> Flask:
    """Bikin instance Flask. Static = folder frontend (HTML/CSS/JS vanilla)."""
    app = Flask(
        config.APP_NAME,
        static_folder=str(config.FRONTEND_DIR),
        static_url_path="",
    )

    # --- Serve UI ----------------------------------------------------------
    @app.route("/")
    def index():
        return send_from_directory(str(config.FRONTEND_DIR), "index.html")

    # --- Health / runtime info --------------------------------------------
    @app.route("/api/health")
    def health():
        """Dipakai frontend buat konfirmasi backend hidup + info runtime.

        Deteksi GPU di-cache (import torch mahal, sekali per proses).
        `device` = device efektif (setting user + hardware), `gpu` = nama kartu.
        """
        gpu = _detect_gpu()
        return jsonify(
            {
                "status": "ok",
                "app": config.APP_NAME,
                "version": config.APP_VERSION,
                "python": platform.python_version(),
                "os": f"{platform.system()} {platform.release()}",
                "device": _resolved_device(),      # cuda | cpu
                "cuda_available": gpu["cuda_available"],
                "gpu": gpu["gpu_name"],
            }
        )

    # --- Pipeline generate (non-blocking, lewat worker) -------------------
    @app.route("/api/generate", methods=["POST"])
    def generate():
        """Enqueue job generate. Balikin job_id buat di-poll frontend.
        Handler ini TIDAK blocking — kerja berat jalan di worker thread."""
        data = request.get_json(silent=True) or {}
        text = (data.get("text") or "").strip()
        if not text:
            return jsonify({"error": "teks kosong"}), 400
        params = {
            "pitch": data.get("pitch", 0.0),
            "index_rate": data.get("index_rate", 0.75),
        }
        job_id = worker.enqueue(text, params)
        return jsonify({"job_id": job_id})

    @app.route("/api/status/<job_id>")
    def status(job_id: str):
        job = worker.get(job_id)
        if job is None:
            return jsonify({"error": "job not found"}), 404
        return jsonify(job)

    def _resolve_output(filename: str) -> str | None:
        """Cari file output by-basename di output_dir aktif → default.
        Anti path-traversal (basename only). Return path absolut / None."""
        import os
        safe = os.path.basename(filename)
        for base in (
            db.get_setting("output_dir") or str(config.OUTPUTS_DIR),
            str(config.OUTPUTS_DIR),
        ):
            p = os.path.join(base, safe)
            if os.path.isfile(p):
                return p
        return None

    # SR yang didukung Opus (buat voice note WA/Telegram).
    _OPUS_SR = {8000, 12000, 16000, 24000, 48000}

    @app.route("/api/export/<path:filename>")
    def export(filename: str):
        """Convert wav hasil generate ke mp3 / ogg-opus, balikin sebagai download.

        Pakai soundfile (libsndfile) — NGGAK butuh ffmpeg. `format`:
          - mp3  → file audio biasa buat share.
          - opus/ogg → Ogg/Opus = format voice note WhatsApp & Telegram.
        """
        import os
        import numpy as np
        import soundfile as sf

        fmt = (request.args.get("format") or "mp3").lower()
        src = _resolve_output(filename)
        if not src:
            return jsonify({"error": "source audio not found"}), 404

        data, sr = sf.read(src)
        stem = os.path.splitext(os.path.basename(src))[0]
        out_dir = os.path.dirname(src)

        try:
            if fmt == "mp3":
                out_name = stem + ".mp3"
                sf.write(os.path.join(out_dir, out_name), data, sr, format="MP3")
            elif fmt in ("opus", "ogg", "voice"):
                out_name = stem + ".ogg"
                # Opus cuma nerima SR tertentu — resample kalau perlu (voice note
                # umumnya 48k). Mono udah dijamin dari pipeline.
                if sr not in _OPUS_SR:
                    from .pipeline import audioutil
                    arr = np.asarray(data, dtype="float32")
                    data = audioutil.resample_linear(arr, sr, 48000)
                    sr = 48000
                sf.write(
                    os.path.join(out_dir, out_name), data, sr,
                    format="OGG", subtype="OPUS",
                )
            else:
                return jsonify({"error": f"format '{fmt}' nggak didukung"}), 400
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": f"gagal convert: {e}"}), 500

        return send_from_directory(
            out_dir, out_name, as_attachment=True, download_name=out_name
        )

    @app.route("/api/audio/<path:filename>")
    def audio(filename: str):
        """Serve file hasil generate ke player frontend.

        Cari di output_dir aktif DULU (bisa custom via Settings), fallback ke
        OUTPUTS_DIR default — biar file lama (di default) tetap kebuka setelah
        user ganti folder output.
        """
        import os
        src = _resolve_output(filename)
        if not src:
            return jsonify({"error": "audio not found"}), 404
        return send_from_directory(os.path.dirname(src), os.path.basename(src))

    # --- Model management (Fase 3) ----------------------------------------
    @app.route("/api/models")
    def models_list():
        return jsonify({"models": db.list_models(), "active": db.get_active_model()})

    @app.route("/api/models/import", methods=["POST"])
    def models_import():
        """Daftarin model dari path lokal .onnx/.pth (+ .index).

        Import by-path (bukan upload) — model bisa gede & udah ada di disk user.
        Frontend kirim path absolut; kita validasi ada.
        """
        import os
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        model_path = (data.get("model_path") or "").strip()
        index_path = (data.get("index_path") or "").strip() or None
        if not name or not model_path:
            return jsonify({"error": "name & model_path wajib"}), 400
        if not os.path.isfile(model_path):
            return jsonify({"error": f"file model nggak ketemu: {model_path}"}), 400
        if index_path and not os.path.isfile(index_path):
            return jsonify({"error": f"file index nggak ketemu: {index_path}"}), 400
        mid = db.add_model(name, model_path, index_path)
        return jsonify({"id": mid, "models": db.list_models()})

    @app.route("/api/models/<int:model_id>/activate", methods=["POST"])
    def models_activate(model_id: int):
        db.set_active_model(model_id)
        return jsonify({"models": db.list_models(), "active": db.get_active_model()})

    @app.route("/api/models/<int:model_id>", methods=["DELETE"])
    def models_delete(model_id: int):
        db.delete_model(model_id)
        return jsonify({"models": db.list_models(), "active": db.get_active_model()})

    # --- History (Fase 4) --------------------------------------------------
    @app.route("/api/history")
    def history_list():
        return jsonify({"generations": db.list_generations()})

    @app.route("/api/history/<int:gen_id>", methods=["DELETE"])
    def history_delete(gen_id: int):
        """Hapus row history. Opsi ?file=1 buat sekalian hapus wav-nya."""
        import os
        row = db.get_generation(gen_id)
        if row and request.args.get("file") == "1":
            try:
                os.remove(row["audio_path"])
            except OSError:
                pass  # file udah nggak ada / kepakai — abaikan
        db.delete_generation(gen_id)
        return jsonify({"generations": db.list_generations()})

    # --- Pronunciation overrides (Fase 4) ---------------------------------
    @app.route("/api/overrides")
    def overrides_list():
        return jsonify({"overrides": db.list_overrides()})

    @app.route("/api/overrides", methods=["POST"])
    def overrides_add():
        data = request.get_json(silent=True) or {}
        match_text = (data.get("match_text") or "").strip()
        replace_with = (data.get("replace_with") or "").strip()
        if not match_text or not replace_with:
            return jsonify({"error": "match_text & replace_with wajib"}), 400
        oid = db.add_override(match_text, replace_with)
        return jsonify({"id": oid, "overrides": db.list_overrides()})

    @app.route("/api/overrides/<int:ov_id>", methods=["PATCH"])
    def overrides_update(ov_id: int):
        """Update sebagian: match_text / replace_with / enabled."""
        data = request.get_json(silent=True) or {}
        enabled = data.get("enabled")
        db.update_override(
            ov_id,
            match_text=(data.get("match_text") or None),
            replace_with=(data.get("replace_with") or None),
            enabled=(int(bool(enabled)) if enabled is not None else None),
        )
        return jsonify({"overrides": db.list_overrides()})

    @app.route("/api/overrides/<int:ov_id>", methods=["DELETE"])
    def overrides_delete(ov_id: int):
        db.delete_override(ov_id)
        return jsonify({"overrides": db.list_overrides()})

    # --- Settings (Fase 4) -------------------------------------------------
    @app.route("/api/settings")
    def settings_get():
        return jsonify({"settings": db.all_settings()})

    @app.route("/api/settings", methods=["POST"])
    def settings_set():
        """Simpan setting key-value. Reset cache GPU kalau device diubah biar
        device efektif langsung ke-recompute (bukan hardware detection-nya)."""
        data = request.get_json(silent=True) or {}
        allowed = {"output_dir", "device", "accent_theme", "verbose_logs"}
        for key, value in data.items():
            if key in allowed:
                db.set_setting(key, str(value))
        return jsonify({"settings": db.all_settings(), "device": _resolved_device()})

    return app


def run() -> None:
    """Jalanin server (dipanggil dari thread di app.py). threaded=True biar
    polling status nanti nggak ke-block sama request lain."""
    db.init_db()
    worker.start()
    app = create_app()
    app.run(
        host=config.HOST,
        port=config.PORT,
        threaded=True,
        debug=False,
        use_reloader=False,   # reloader bikin proses dobel di dalam pywebview
    )
