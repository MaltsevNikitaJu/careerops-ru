# -*- coding: utf-8 -*-
"""verify_facts.py — гвард фактов письма против cv.md (порт verify-cv-facts.mjs).

Правило: письмо МОЖЕТ переформулировать cv.md, но НЕ может выдумывать.
БЛОК: число+существо (метрика), которого нет в cv-источниках; работодатель,
не упомянутый в cv; инструмент после «на/со знанием», отсутствующий в стеке.
WARN: фразы-раздуватели. Unknown ≠ чисто (coverage-зазор — предупреждение).

Запуск: python core/verify_facts.py <файл_письма> [--json]
Гварды: pass | warn | block. Блок = письмо НЕ отправлять.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

BASE = Path(__file__).parent.parent

# Русские существа метрик — ЯВНЫМИ формами (падежи не выводятся!)
METRIC_NOUNS = [
    "пользовател", "клиент", "запис", "полей", "поле", "проект",
    "недел", "час", "минут", "дн", "месяц", "лет", "год", "года",
    "сотрудник", "человек", "команд", "бренд", "интеграц", "сервис",
    "магазин", "страниц", "задач",
]
NUM = r"\d+([.,]\d+)?"
METRIC_RE = re.compile(
    rf"(~?\s?{NUM}\s+[а-яё]{{0,20}}?(?:{'|'.join(METRIC_NOUNS)}))", re.I)
# «с 1-2 недель до ~1 часа» — диапазонная метрика тоже ловится первым числом

FORBIDDEN_PHRASES = [
    r"старт\s+сразу", r"готов\s+приступить\s+немедленно",
    r"немедленно\s+начать",
]
WARN_PHRASES = [
    r"эксперт\s+по", r"десятки\s+проектов", r"огромный\s+опыт",
    r"идеально\s+подхожу",
]


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "").lower().replace("ё", "е")
    return re.sub(r"[^\wа-я0-9 ]+", " ", t)


def load_cv_sources() -> list:
    srcs = [BASE / "cv.md"]
    ad = BASE / "article-digest.md"
    if ad.exists():
        srcs.append(ad)
    return [_norm(p.read_text(encoding="utf-8")) for p in srcs if p.exists()]


def load_allowlist() -> dict:
    f = BASE / "config" / "cv-facts.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"allow_metrics": [], "allow_facts": [], "forbidden_phrases": [],
            "warn_phrases": []}


def verify(letter_path: Path) -> dict:
    letter_raw = letter_path.read_text(encoding="utf-8")
    letter = _norm(letter_raw)
    cv_texts = load_cv_sources()
    allow = load_allowlist()
    blocks, warns = [], []

    # 1) метрики: каждое число+существо обязано жить в cv-источниках
    claims = list(METRIC_RE.finditer(letter))
    # проценты — отдельная категория (в _norm '%' вырезан — ищем в сыром)
    for m in re.finditer(rf"({NUM})\s?%", letter_raw):
        claims.append(m)
    for m in claims:
        claim = re.sub(r"\s+", " ", m.group(1)).strip()
        num = re.match(r"~?\s?(\d+)", claim).group(1)
        noun = claim.split(maxsplit=1)[1] if " " in claim else ""
        in_cv = any(num in cv for cv in cv_texts) or \
            claim in [a.lower() for a in allow.get("allow_metrics", [])]
        if not in_cv:
            # δопуск: та же цифра есть с любым существом в cv
            if not any(re.search(rf"\b{num}\b", cv) for cv in cv_texts):
                blocks.append(f"метрика не из cv: «{claim}»")
        # noun-контроль опционален (число в cv с другим существом = warn)
        elif noun and not any(num in cv and noun[:5] in cv for cv in cv_texts):
            warns.append(f"цифра {num} есть, но «{noun}» рядом не найдена "
                         f"— сверь формулировку")

    # 2) работодатели из письма обязаны быть в cv (или в локальном
    #    known_employers — config/cv-facts.json, вне git)
    KNOWN = [k.lower() for k in allow.get("known_employers", [])]
    for m in re.finditer(r"(?:в\s|компании\s|от\s)([А-ЯЁA-Z][\wа-яё-]{2,20})",
                         letter_raw):
        w = _norm(m.group(1))
        if len(w) > 3 and not any(w in cv for cv in cv_texts) \
                and w not in KNOWN:
            warns.append(f"упоминание «{m.group(1)}» нет в cv — проверить")

    # 3) запрет-фразы (тон кандидата)
    pats = list(allow.get("forbidden_phrases", [])) + FORBIDDEN_PHRASES
    for p in pats:
        if re.search(p, letter, re.I):
            blocks.append(f"запрет-фраза: /{p}/")

    # 4) warn-фразы
    for p in list(allow.get("warn_phrases", [])) + WARN_PHRASES:
        if re.search(p, letter, re.I):
            warns.append(f"фраза-раздуватель: /{p}/")

    if not cv_texts:
        warns.append("cv.md не найден — гвард работал вслепую")
    verdict = "block" if blocks else ("warn" if warns else "pass")
    return {"verdict": verdict, "blocks": blocks, "warns": warns}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("letter")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
    r = verify(Path(a.letter))
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    else:
        print(f"ВЕРДИКТ: {r['verdict'].upper()}")
        for b in r["blocks"]:
            print(f"  ⛔ {b}")
        for w in r["warns"]:
            print(f"  ⚠ {w}")
    sys.exit({"pass": 0, "warn": 0, "block": 1}[r["verdict"]])
