# -*- coding: utf-8 -*-
"""rank_gate.py — «одна компания, один ранг»: не откликаемся в одну
компанию на разноранговые позиции (джун + сеньор одновременно —
рекрутерам не нравится, директива Никиты 05.12).

Правило: ранг кандидата ИЗВЕСТЕН (маркер в титуле) И у компании уже
есть отклики с ДРУГИМ известным рангом → конфликт. Ранг неизвестен или
совпадает → идём (иначе перегородим весь поток: большинство титулов
без маркера ранга).

Источник правды — индекс (jobs с applied_at != '': компания и титул
карточки; трекер от gate_runner компанию не пишет). Индекс — read-only
SQLite; нет файла/таблицы → правила нет (чистый клон не падает).
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from pathlib import Path

# Ранги по маркерам титула (порядок = «лестница»; lower-матч по слову)
_RANK_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("intern", re.compile(
        r"\b(intern|стаж[её]р|интерн)\b", re.I)),
    ("junior", re.compile(
        r"\b(junior|джуниор|младш\w*)\b", re.I)),
    ("middle", re.compile(
        r"\b(middle|миддл|мидл)\b", re.I)),
    ("senior", re.compile(
        r"\b(senior|сеньор|старш\w*)\b", re.I)),
    ("lead", re.compile(
        r"\b(lead|лид|ведущ\w*|главн\w*|руководител\w*|head|chief|"
        r"principal|staff)\b", re.I)),
]

# Юр-шум в названиях компаний: «ООО Ромашка» == «Ромашка»
_LEGAL_NOISE = re.compile(
    r"\b(ооо|оао|зао|ип|пао|ао|нко|фкп|фгуп|гк|групп|компани|company|"
    r"ltd|llc|inc|gmbh|ag|sa)\b", re.I)


def rank_of(title: str) -> str:
    """Титул → ранг ('' если маркера нет). Первое совпадение по
    лестнице: «Senior+» → senior, «junior/middle» → junior (младший
    приоритетнее: разноранговость ловим по любому расхождению)."""
    t = " " + unicodedata.normalize("NFKC", str(title or "")).lower() + " "
    for name, pat in _RANK_PATTERNS:
        if pat.search(t):
            return name
    return ""


def norm_company(name: str) -> str:
    """Норм-форма компании для сравнения: lower, юр-форма и пунктуация
    наружу, схлопнутые пробелы."""
    s = unicodedata.normalize("NFKC", str(name or "")).lower()
    s = _LEGAL_NOISE.sub(" ", s)
    s = re.sub(r"[«»\"'`]+", " ", s)
    s = re.sub(r"[^\wа-яё]+", " ", s)
    return " ".join(s.split())


def applied_company_ranks(db_path: Path | None = None) -> dict[str, set]:
    """Индекс → {норм-компания: {ранги откликов}}.

    Берём карточки с applied_at (дата отклика из трекера): компания и
    титул — из скана, ранг — по титулу. Пустые компании — мимо
    (сопоставить нельзя)."""
    from core.reindex import DB_PATH
    p = Path(db_path) if db_path else DB_PATH
    if not p.exists():
        return {}
    out: dict[str, set] = {}
    try:
        con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT company, title FROM jobs "
                "WHERE applied_at IS NOT NULL AND applied_at != ''"
            ).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return {}
    for company, title in rows:
        nc = norm_company(company)
        if not nc:
            continue
        r = rank_of(title)
        if r:
            out.setdefault(nc, set()).add(r)
    return out


def rank_conflict(company: str, title: str,
                  db_path: Path | None = None) -> str:
    """'' = конфликта нет; иначе — человекочитаемая причина.

    Конфликт: ранг кандидата известен И у компании уже есть отклики
    с другим известным рангом."""
    nc = norm_company(company)
    if not nc:
        return ""
    want = rank_of(title)
    if not want:
        return ""  # ранг неясен — не гадаем, откликаемся
    have = applied_company_ranks(db_path).get(nc) or set()
    other = have - {want}
    if not other:
        return ""
    return (f"разноранг: в «{company.strip()}» уже отклик"
            f"{'и' if len(have) > 1 else ''} с рангом "
            f"{', '.join(sorted(other))}, а тут {want}")


if __name__ == "__main__":
    # selftest: python -m lib.rank_gate
    assert rank_of("Senior Fullstack") == "senior"
    assert rank_of("младший разработчик") == "junior"
    assert rank_of("Ведущий программист 1С") == "lead"
    assert rank_of("Стажер Python") == "intern"
    assert rank_of("Frontend-разработчик") == ""
    assert norm_company('ООО «Ромашка»') == norm_company("Ромашка")
    print("rank_gate selftest ok; компаний с рангами в индексе:",
          len(applied_company_ranks()))
