"""Layer SQLite Suara — schema + helper query tipis.

Sengaja nggak pakai ORM (CLAUDE.md §10: jangan over-engineer DB).
Cukup sqlite3 stdlib + helper kecil. Skema mengikuti CLAUDE.md §5.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from . import config

# Skema DDL — idempotent (CREATE IF NOT EXISTS). Kolom tambahan
# di-handle lewat migrasi ringan di init_db() kalau perlu nanti.
SCHEMA = """
-- generasi audio yang udah dibuat
CREATE TABLE IF NOT EXISTS generations (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    model_id INTEGER,
    pitch REAL DEFAULT 0,
    index_rate REAL DEFAULT 0.75,
    duration_sec REAL,
    status TEXT DEFAULT 'done',      -- done | error (buat batch/error nanti)
    error_msg TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- mapping pengucapan custom (busy -> bisi, wkwk -> haha, dst)
CREATE TABLE IF NOT EXISTS pronunciation_overrides (
    id INTEGER PRIMARY KEY,
    match_text TEXT NOT NULL UNIQUE,   -- di-match case-insensitive di app layer
    replace_with TEXT NOT NULL,
    enabled INTEGER DEFAULT 1
);

-- model suara yang ke-import
CREATE TABLE IF NOT EXISTS voice_models (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    pth_path TEXT NOT NULL,
    index_path TEXT,
    is_active INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

-- settings key-value
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

# Nilai default settings pas DB pertama kali dibikin.
_DEFAULT_SETTINGS = {
    "output_dir": str(config.OUTPUTS_DIR),
    "device": "auto",            # auto | cuda | cpu
    "accent_theme": "mono",      # mono | green | amber | cyan (CLAUDE.md §6)
}


def connect() -> sqlite3.Connection:
    """Buka koneksi ke DB. Row factory = dict-like biar enak di-serialize JSON."""
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def cursor() -> Iterator[sqlite3.Cursor]:
    """Context manager transaksi: commit kalau sukses, rollback kalau error."""
    conn = connect()
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Bikin schema + isi settings default. Aman dipanggil tiap startup."""
    config.ensure_dirs()
    with cursor() as cur:
        cur.executescript(SCHEMA)
        for key, value in _DEFAULT_SETTINGS.items():
            # INSERT OR IGNORE: jangan timpa setting yang udah diubah user.
            cur.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                (key, value),
            )


# --- Helper settings (dipakai lintas modul) --------------------------------
def get_setting(key: str, default: str | None = None) -> str | None:
    with cursor() as cur:
        row = cur.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with cursor() as cur:
        cur.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


# --- Helper voice_models (Fase 3) ------------------------------------------
def list_models() -> list[dict]:
    with cursor() as cur:
        rows = cur.execute(
            "SELECT id, name, pth_path, index_path, is_active, created_at "
            "FROM voice_models ORDER BY is_active DESC, created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def add_model(name: str, pth_path: str, index_path: str | None) -> int:
    """Daftarin model baru. Kalau ini model pertama, langsung set active."""
    with cursor() as cur:
        has_any = cur.execute("SELECT COUNT(*) c FROM voice_models").fetchone()["c"]
        active = 0 if has_any else 1
        cur.execute(
            "INSERT INTO voice_models(name, pth_path, index_path, is_active) "
            "VALUES (?,?,?,?)",
            (name, pth_path, index_path, active),
        )
        return int(cur.lastrowid)


def set_active_model(model_id: int) -> None:
    with cursor() as cur:
        cur.execute("UPDATE voice_models SET is_active = 0")
        cur.execute("UPDATE voice_models SET is_active = 1 WHERE id = ?", (model_id,))


def delete_model(model_id: int) -> None:
    with cursor() as cur:
        cur.execute("DELETE FROM voice_models WHERE id = ?", (model_id,))


def get_active_model() -> dict | None:
    with cursor() as cur:
        row = cur.execute(
            "SELECT * FROM voice_models WHERE is_active = 1 LIMIT 1"
        ).fetchone()
    return dict(row) if row else None


# --- Helper generations / history (Fase 4) ---------------------------------
def list_generations(limit: int = 200) -> list[dict]:
    """Riwayat generate terbaru dulu. Join nama model biar enak ditampilin."""
    with cursor() as cur:
        rows = cur.execute(
            "SELECT g.id, g.text, g.audio_path, g.model_id, g.pitch, "
            "g.index_rate, g.duration_sec, g.status, g.error_msg, g.created_at, "
            "m.name AS model_name "
            "FROM generations g LEFT JOIN voice_models m ON m.id = g.model_id "
            "ORDER BY g.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_generation(gen_id: int) -> dict | None:
    with cursor() as cur:
        row = cur.execute(
            "SELECT * FROM generations WHERE id = ?", (gen_id,)
        ).fetchone()
    return dict(row) if row else None


def delete_generation(gen_id: int) -> None:
    with cursor() as cur:
        cur.execute("DELETE FROM generations WHERE id = ?", (gen_id,))


# --- Helper pronunciation_overrides UI (Fase 4) ----------------------------
def list_overrides() -> list[dict]:
    with cursor() as cur:
        rows = cur.execute(
            "SELECT id, match_text, replace_with, enabled "
            "FROM pronunciation_overrides ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def add_override(match_text: str, replace_with: str) -> int:
    """Tambah mapping baru. UNIQUE di match_text — kalau bentrok, di-update."""
    with cursor() as cur:
        cur.execute(
            "INSERT INTO pronunciation_overrides(match_text, replace_with) "
            "VALUES (?, ?) ON CONFLICT(match_text) DO UPDATE SET "
            "replace_with = excluded.replace_with, enabled = 1",
            (match_text, replace_with),
        )
        row = cur.execute(
            "SELECT id FROM pronunciation_overrides WHERE match_text = ?",
            (match_text,),
        ).fetchone()
        return int(row["id"])


def update_override(
    ov_id: int,
    match_text: str | None = None,
    replace_with: str | None = None,
    enabled: int | None = None,
) -> None:
    """Update sebagian kolom override (yang None di-skip)."""
    sets, vals = [], []
    if match_text is not None:
        sets.append("match_text = ?"); vals.append(match_text)
    if replace_with is not None:
        sets.append("replace_with = ?"); vals.append(replace_with)
    if enabled is not None:
        sets.append("enabled = ?"); vals.append(int(enabled))
    if not sets:
        return
    vals.append(ov_id)
    with cursor() as cur:
        cur.execute(
            f"UPDATE pronunciation_overrides SET {', '.join(sets)} WHERE id = ?",
            vals,
        )


def delete_override(ov_id: int) -> None:
    with cursor() as cur:
        cur.execute("DELETE FROM pronunciation_overrides WHERE id = ?", (ov_id,))


# --- Helper settings dump (Fase 4) -----------------------------------------
def all_settings() -> dict[str, str]:
    with cursor() as cur:
        rows = cur.execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}
