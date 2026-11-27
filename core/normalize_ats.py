# -*- coding: utf-8 -*-
"""normalize_ats.py — ATS-нормализация текста (порт normalizeTextForATS).

Задача: текст CV, который парсят роботы, не должен терять термины на
препинании. Каждая замена фиксируется (report) — молчаливых нет.
"""
from __future__ import annotations

import re

REPLACEMENTS = [
    # типографика → ASCII
    (re.compile(r"[–—]"), "-"),            # em/en-dash
    (re.compile("[«»“”‘’]"), '"'),
    (re.compile(r"[​‌‍﻿]"), ""),   # zero-width
    (re.compile(r" "), " "),          # nbsp
    (re.compile(r"[→⟶]"), " to "),
    (re.compile(r"[←⟵]"), " from "),
    (re.compile(r"[•·▪]"), "|"),
    (re.compile(r"₽"), " RUB"),
    (re.compile(r"€"), " EUR "),
    (re.compile(r"£"), " GBP "),
]


def normalize(text: str) -> tuple:
    """→ (нормализованный текст, список замен [(что, на что, счёт)])."""
    report = []
    out = text or ""
    for pat, to in REPLACEMENTS:
        n = len(pat.findall(out))
        if n:
            report.append((pat.pattern, to, n))
        out = pat.sub(to, out)
    # ctrl-символы
    ctrl = len(re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", out))
    if ctrl:
        report.append((r"ctrl-chars", "", ctrl))
        out = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", out)
    return out, report


def nowrap_defis(html: str) -> str:
    """Дефисные термины (Type-Script, 1С-Битрикс) — span nowrap:
    Chromium рвёт по дефису, экстракторы теряют термин."""
    return re.sub(
        r'(?<![\w-])([\wа-яё]+-[\wа-яё]+)(?![\w-])',
        r'<span style="white-space:nowrap">\1</span>', html)
