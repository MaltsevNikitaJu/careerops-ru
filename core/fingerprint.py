# -*- coding: utf-8 -*-
"""fingerprint.py — SimHash JD-текста (порт fingerprint-core.mjs career-ops).

64 бита (16 hex) по 3-токенным шинглам нормализованного текста.
Сходство: расстояние Хэмминга ≤ THRESHOLD бит = кластер-кандидат
(у оригинала ≤5 из 64 ≈ 0.92). Пустой fingerprint не матчится никогда.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

THRESHOLD_BITS = 5
MIN_TEXT = 200  # короче — не считаем (шум)


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = t.replace("ё", "е")  # RU-нормализация (NFD ё≠е — грабля оригинала)
    return re.sub(r"[^a-zа-я0-9 ]+", " ", t)


def shingles(text: str, size: int = 3) -> list:
    words = normalize(text).split()
    if len(words) < size:
        return []
    return [" ".join(words[i:i + size]) for i in range(len(words) - size + 1)]


def simhash(text: str) -> str:
    """16-hex SimHash; пустая строка для короткого/пустого текста."""
    sh = shingles(text)
    if not sh or len(normalize(text)) < MIN_TEXT:
        return ""
    bits = [0] * 64
    for s in sh:
        h = int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:8], "big")
        for i in range(64):
            bits[i] += 1 if (h >> i) & 1 else -1
    v = 0
    for i in range(64):
        if bits[i] > 0:
            v |= (1 << i)
    return f"{v:016x}"


def hamming(a: str, b: str) -> int:
    if not a or not b:
        return 64  # пустой не матчится никогда
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def similar(a: str, b: str) -> bool:
    return hamming(a, b) <= THRESHOLD_BITS
