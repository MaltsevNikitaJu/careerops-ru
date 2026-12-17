# -*- coding: utf-8 -*-
"""story_bank.py — STAR+R-банк историй для интервью (interview-prep).

Две правды сходятся в один файл:
  1) seeds — канонические истории, факты ТОЛЬКО из cv.md (правится тут,
     гвардится check-режимом);
  2) Provenance — какие отчёты (Block F) эту историю запрашивали:
     частота спроса = приоритет репетиции. Считается из reports/*.md.

Строки Block F, не покрывшиеся ни одной темой, попадают в «unmatched»
внизу файла — молча проглотить нельзя.

Запуск:
  python core/story_bank.py build  — перегенерить interview-prep/story-bank.md
  python core/story_bank.py check  — гвард: пустые поля, цифры не из cv
"""
from __future__ import annotations

import argparse
import glob
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent

# Ключи соответствия: подстрока (нормализованная, ё→е, lower) в строке
# Block F → тема. Не попало никуда → unmatched.
# Seeds — персональные истории: data/story-seeds.yml (вне git);
# шаблон — examples/story-seeds.example.yml.
import yaml


def load_seeds() -> list:
    f = BASE / "data" / "story-seeds.yml"
    if not f.exists():
        raise SystemExit("нет data/story-seeds.yml — скопируй "
                         "examples/story-seeds.example.yml и заполни "
                         "своими историями")
    return yaml.safe_load(f.read_text(encoding="utf-8")) or []


STORY_SEEDS = []  # загружается лениво в build()/check()


def _norm(t: str) -> str:
    return (t or "").lower().replace("ё", "е")


def collect_block_f() -> list:
    """[(отчёт, строка)] из всех Block F."""
    out = []
    for f in sorted(glob.glob(str(BASE / "reports" / "*.md"))):
        txt = Path(f).read_text(encoding="utf-8")
        m = re.search(r"## F\)[^\n]*\n(.*?)(?=\n## |\Z)", txt, re.S)
        if not m:
            continue
        rep = Path(f).name
        for ln in m.group(1).splitlines():
            s = ln.strip()
            starts_item = bool(re.match(r"^(\d+[.)]|[-*])\s", s))
            cont = s and not starts_item and out and out[-1][0] == rep
            if not s or s.startswith("*"):
                continue
            if cont:
                out[-1] = (rep, out[-1][1] + " " + s)  # продолжение
            elif starts_item:
                item = re.sub(r"^(\d+[.)]|[-*])\s+", "", s)
                if len(item) > 3:
                    out.append((rep, item))
            else:
                # пункт без маркера (формат «;» в одну строку)
                out.append((rep, s))
    return out


def build() -> int:
    global STORY_SEEDS
    STORY_SEEDS = load_seeds()
    rows = collect_block_f()
    dest = BASE / "interview-prep" / "story-bank.md"
    dest.parent.mkdir(exist_ok=True)
    lines = ["# Story Bank — STAR+R истории (interview-prep)",
             "",
             "Факты — только из cv.md. Provenance: отчёты, чей Block F "
             "запрашивал историю (спрос = приоритет репетиции).",
             "Гвард: python core/story_bank.py check", ""]
    unmatched = []
    for seed in STORY_SEEDS:
        dem = [rep for rep, ln in rows
               if any(k in _norm(ln) for k in seed["keys"])]
        freq = len(dem)
        star = f" ({freq} спрос)" if freq else ""
        lines += [f"### [{seed['theme']}]{star}",
                  f"- **S**: {seed['s']}",
                  f"- **T**: {seed['t']}",
                  f"- **A**: {seed['a']}",
                  f"- **R**: {seed['r']}",
                  f"- **Reflection**: {seed['refl']}",
                  f"- **Provenance**: cv.md"
                  + (f"; {', '.join(sorted(set(dem)))}" if dem else ""),
                  ""]
    matched = {ln for rep, ln in rows
               if any(k in _norm(ln)
                      for s in STORY_SEEDS for k in s["keys"])}
    unmatched = [ln for rep, ln in rows if ln not in matched]
    if unmatched:
        lines += ["## Unmatched (из Block F, темы нет в seeds)", ""]
        lines += [f"- {ln}" for ln in unmatched]
        lines.append("")
    dest.write_text("\n".join(lines), encoding="utf-8")
    print(f"story-bank → {dest} "
          f"(историй: {len(STORY_SEEDS)}, строк Block F: {len(rows)}, "
          f"unmatched: {len(unmatched)})")
    return 0


def check() -> int:
    global STORY_SEEDS
    STORY_SEEDS = load_seeds()
    cv = _norm((BASE / "cv.md").read_text(encoding="utf-8"))
    problems = []
    for seed in STORY_SEEDS:
        for field in ("s", "t", "a", "r", "refl"):
            if not seed.get(field, "").strip():
                problems.append(f"{seed['theme']}: пустое поле {field}")
        text = " ".join(seed[k] for k in ("s", "t", "a", "r"))
        for num in re.findall(r"\d[\d\s]*", text):
            n = num.strip()
            if n and n not in cv:
                problems.append(f"{seed['theme']}: цифра «{n}» "
                                f"не из cv.md")
    if problems:
        print("STORY-BANK: ПРАВИТЬ")
        for p in problems:
            print(f"  ⛔ {p}")
        return 1
    print(f"STORY-BANK: OK ({len(STORY_SEEDS)} исторей, цифры из cv)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "check"])
    a = ap.parse_args()
    return build() if a.cmd == "build" else check()


if __name__ == "__main__":
    sys.exit(main())
