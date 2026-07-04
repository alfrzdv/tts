"""Suara — entrypoint. Nyalain Flask di thread background, buka window pywebview.

Arsitektur (CLAUDE.md §1.5):
  - Flask jalan di thread daemon (server lokal loopback).
  - pywebview buka native window yang nunjuk ke http://127.0.0.1:PORT.
  - Inference nanti jalan di worker thread SENDIRI (bukan di sini, bukan di
    request handler) — biar UI nggak pernah freeze.

Fase 0: window kebuka nampilin shell Monolith kosong + health check hijau.
"""

from __future__ import annotations

import threading
import time
import urllib.request

import webview

from backend import config, server


class JsApi:
    """Jembatan JS→Python buat dialog native yang nggak bisa via browser.

    Diekspos ke frontend sebagai `window.pywebview.api`. Sengaja tipis —
    cuma folder picker buat Settings (output_dir). Sisanya lewat HTTP Flask.
    """

    _window = None  # di-set di main() setelah window dibuat

    def pick_folder(self) -> str | None:
        """Buka dialog pilih folder. Return path terpilih atau None kalau batal."""
        if self._window is None:
            return None
        result = self._window.create_file_dialog(webview.FOLDER_DIALOG)
        # pywebview balikin tuple/list path (atau None kalau di-cancel)
        if result:
            return result[0]
        return None


def _start_flask() -> None:
    """Jalanin Flask di thread daemon."""
    server.run()


def _wait_until_up(timeout: float = 15.0) -> bool:
    """Tunggu server siap sebelum buka window (hindari layar putih/error)."""
    url = f"http://{config.HOST}:{config.PORT}/api/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


def main() -> None:
    # Flask di thread daemon biar mati bareng window pas app ditutup.
    t = threading.Thread(target=_start_flask, daemon=True)
    t.start()

    if not _wait_until_up():
        raise RuntimeError("Flask nggak nyala dalam batas waktu — cek log server.")

    api = JsApi()
    window = webview.create_window(
        title="suara",
        url=f"http://{config.HOST}:{config.PORT}/",
        width=1180,
        height=760,
        min_size=(940, 620),
        background_color="#0a0d13",   # --bg-app Monolith, hindari flash putih
        frameless=False,
        js_api=api,
    )
    api._window = window   # kasih handle window ke API buat dialog native
    webview.start()


if __name__ == "__main__":
    main()
