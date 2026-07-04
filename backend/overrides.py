"""Pronunciation overrides — mapping teks -> ejaan fonetik (CLAUDE.md §1.2).

Di-apply SEBELUM segmentasi biar hasil replace ("busy"->"bisi") ke-route ke
TTS yang bener. Whole-word, case-insensitive, frasa terpanjang diproses dulu.

ELONGATION-AWARE (fitur baru): kalau user nulis kata yang sama tapi hurufnya
di-panjangin ("goooooniiiing"), override tetap kena DAN panjang huruf-nya
di-transfer ke hasil. Contoh: override "gooning"->"guuning", input
"goooooniiiiing" -> "guuuuuniiiiing".

Cara kerja: bandingin struktur "run" (deret huruf sama berturut-turut) antara
match & replace. Kalau jumlah run-nya sama (bisa di-align 1:1), kita bikin
regex yang nge-match tiap run dengan pengulangan >= aslinya, terus pas replace
panjang tiap run diambil dari input beneran. Kalau strukturnya beda (mis.
"gw"->"gua"), fallback ke exact match literal (perilaku lama).
"""

from __future__ import annotations

import re

from . import db


def _runs(s: str) -> list[list]:
    """Pecah string jadi deret [char, count] — huruf sama berturut digabung.

    Case-insensitive pas nge-grup ('Oo' dianggap 1 run), tapi char asli
    (yang pertama) disimpan. Contoh: 'gooning' -> [[g,1],[o,2],[n,1],[i,1],[n,1],[g,1]].
    """
    out: list[list] = []
    for ch in s:
        if out and out[-1][0].lower() == ch.lower():
            out[-1][1] += 1
        else:
            out.append([ch, 1])
    return out


def _compile(match_text: str, replace_with: str):
    """Return (compiled_regex, replacement) buat satu override.

    replacement bisa berupa string literal (kasus exact) atau fungsi
    (kasus elongation-aware, yang transfer panjang run dari input).
    """
    runs_m = _runs(match_text)
    runs_r = _runs(replace_with)

    # Elongation-aware cuma kalau struktur run bisa di-align 1:1
    # (jumlah run match == jumlah run replace). Kalau nggak, exact match aja.
    elongatable = len(runs_m) == len(runs_r) and len(runs_m) >= 1

    if elongatable:
        # Tiap run match jadi 1 capturing group: `c{n,}` = minimal n, boleh lebih
        # (n = panjang asli, biar huruf yang di-panjangin ke-tangkep).
        body = "".join(
            "(" + re.escape(ch) + "{" + str(n) + ",})" for ch, n in runs_m
        )
        pattern = re.compile(r"(?<!\w)" + body + r"(?!\w)", flags=re.IGNORECASE)

        def repl(m: re.Match) -> str:
            # Panjang tiap run replace = panjang run yang ke-match di input.
            # (run replace[i] align ke run match[i] align ke group[i+1]).
            parts = []
            for i, (ch, _n) in enumerate(runs_r):
                length = len(m.group(i + 1))
                parts.append(ch * length)
            return "".join(parts)

        return pattern, repl

    # Fallback: exact whole-word, case-insensitive (perilaku lama).
    pattern = re.compile(
        r"(?<!\w)" + re.escape(match_text) + r"(?!\w)",
        flags=re.IGNORECASE,
    )
    return pattern, replace_with


def _load_enabled() -> list[tuple[str, str]]:
    """Ambil (match_text, replace_with) yang enabled, urut dari terpanjang."""
    with db.cursor() as cur:
        rows = cur.execute(
            "SELECT match_text, replace_with FROM pronunciation_overrides "
            "WHERE enabled = 1"
        ).fetchall()
    pairs = [(r["match_text"], r["replace_with"]) for r in rows]
    # Terpanjang duluan: 'wkwk wk' ke-handle sebelum 'wk'.
    pairs.sort(key=lambda p: len(p[0]), reverse=True)
    return pairs


def apply_overrides(text: str) -> str:
    """Terapkan semua override enabled ke `text` (case-insensitive, whole-word,
    elongation-aware)."""
    for match_text, replace_with in _load_enabled():
        if not match_text.strip():
            continue
        pattern, repl = _compile(match_text, replace_with)
        text = pattern.sub(repl, text)
    return text
