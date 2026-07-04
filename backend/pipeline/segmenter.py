"""Segmentasi bahasa — pecah teks campur jadi segmen per-frasa (CLAUDE.md §7.1).

Strategi:
  - Normalisasi dulu: strip emoji, buang URL, rapikan whitespace.
  - Pecah per-FRASA (di batas tanda baca . ! ? , ; : dan newline), BUKAN per
    kalimat penuh — code-switching sering di tengah kalimat.
  - Deteksi bahasa tiap frasa pakai langdetect. Cuma ada dua engine (id/en),
    jadi apa pun yang bukan 'en' -> 'id' (target dominan Indonesia).
  - Merge frasa berturut yang sama bahasanya biar segmen nggak kepotong halus.

Catatan jujur (CLAUDE.md §1.1): kata Inggris yang nyempil di tengah frasa
Indonesia (mis. "gw lagi busy") bakal ke-tag 'id' dan dibaca "asal fonetik"
sama TTS Indo. Itu WAJAR — makanya ada pronunciation override ("busy"->"bisi").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from langdetect import DetectorFactory, LangDetectException, detect

# Bikin langdetect deterministik (default-nya random seed -> hasil goyang).
DetectorFactory.seed = 0

# Regex util
_URL = re.compile(r"https?://\S+|www\.\S+")
# Buang emoji & simbol pictographic umum (biar TTS nggak baca aneh).
_EMOJI = re.compile(
    "[" "\U0001f300-\U0001faff" "\U00002600-\U000027bf" "\U0001f000-\U0001f0ff" "]+",
    flags=re.UNICODE,
)
_WS = re.compile(r"[ \t]+")
# Pecah jadi frasa: potong DI batas tanda baca, tapi pertahankan tanda bacanya.
_PHRASE_SPLIT = re.compile(r"(?<=[\.\!\?\,\;\:\n])")


@dataclass
class Segment:
    """Satu potongan teks + bahasanya."""
    text: str
    lang: str          # "id" | "en"


def normalize(text: str) -> str:
    """Bersihin teks sebelum segmentasi."""
    text = _URL.sub(" ", text)
    text = _EMOJI.sub(" ", text)
    text = _WS.sub(" ", text)
    return text.strip()


def _detect_lang(phrase: str) -> str:
    """Deteksi bahasa frasa -> 'id' | 'en'. Default 'id' kalau ragu/pendek."""
    letters = re.sub(r"[^a-zA-Z]", "", phrase)
    if len(letters) < 2:
        return "id"                      # angka/tanda baca doang -> ikut Indo
    try:
        return "en" if detect(phrase) == "en" else "id"
    except LangDetectException:
        return "id"


def segment(text: str) -> list[Segment]:
    """Pecah `text` jadi list Segment per-frasa, sudah di-merge per bahasa."""
    text = normalize(text)
    if not text:
        return []

    segments: list[Segment] = []
    for raw in _PHRASE_SPLIT.split(text):
        phrase = raw.strip()
        if not phrase:
            continue
        lang = _detect_lang(phrase)
        # Merge kalau bahasa sama dengan segmen sebelumnya.
        if segments and segments[-1].lang == lang:
            segments[-1].text = f"{segments[-1].text} {phrase}".strip()
        else:
            segments.append(Segment(text=phrase, lang=lang))
    return segments
