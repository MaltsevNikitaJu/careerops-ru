# -*- coding: utf-8 -*-
"""cover_draft.py — раннер писем-откликов (режим modes/cover_ru.md).

Две команды:
  brief N    — пакет для режима: Machine Summary + Strong-требования из
               отчёта N, JD-путь, 4 промпта, куда писать черновик
  check N    — проверка черновика output/cover-{NNN}-*.md: слова 350-420,
               em/en-dash замены (с отчётом), факт-гвард verify_facts,
               подпись. Блок гварда = код 1, письмо не отправлять.

Модель НИКОГДА не генерит подпись/тему-обёртку — только тело; всё
остальное детерминированный Python.
"""
from __future__ import annotations

import argparse
import glob
import re
import sys
from datetime import date
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core.verify_facts import verify as fact_guard
from core.user_profile import sign_block
import yaml

MIN_WORDS, MAX_WORDS = 350, 420
DASH_RE = re.compile(r"[–—]")


def find_report(num: int) -> Path:
    hits = sorted(glob.glob(str(BASE / "reports" / f"{num:03d}-*.md")))
    if not hits:
        raise SystemExit(f"отчёт {num:03d} не найден в reports/")
    return Path(hits[0])


def parse_summary(rep: Path) -> dict:
    txt = rep.read_text(encoding="utf-8")
    m = re.search(r"## Machine Summary\s*```yaml\s*(.+?)```", txt, re.S)
    if not m:
        raise SystemExit("Machine Summary YAML не найден в отчёте")
    return yaml.safe_load(m.group(1))


def cmd_brief(num: int) -> int:
    rep = find_report(num)
    s = parse_summary(rep)
    strong = [r for r in s.get("requirement_importance", [])
              if r.get("match") in ("strong", "partial")]
    comp = rep.name.split("-")[1] if "-" in rep.name else "?"
    jd_hint = "jds/ (архив из пакета оценки)"
    print(f"=== COVER-ПАКЕТ #{num:03d} — режим modes/cover_ru.md ===")
    print(f"Отчёт: {rep.name}  score: {s.get('score')}  "
          f"decision: {s.get('decision')}")
    if s.get("decision") not in ("apply", "strong_apply"):
        print("ВНИМАНИЕ: decision не apply — письмо обычно не нужно "
              "(письма только где обязательны)")
    print(f"\nStrong/Partial требования (основа Q1):")
    for r in strong[:8]:
        print(f"  [{r.get('match')}] {r.get('req')} "
              f"({r.get('importance')})")
    print(f"\nGaps (НЕ упоминать как свои): {', '.join(s.get('gaps', [])) or '-'}")
    print(f"\n4 промпта: modes/cover_ru.md (Q1 why/Q2 problem/"
          f"Q3 approach/Q4 tone).")
    print(f"Черновик → output/cover-{num:03d}-{comp}.md")
    print(f"Потом: python core/cover_draft.py check {num}")
    return 0


def _body_of(text: str) -> str:
    """Тело письма = всё после разделителя '---'."""
    parts = text.split("\n---\n", 1)
    return parts[1] if len(parts) > 1 else text


def cmd_check(num: int) -> int:
    hits = sorted(glob.glob(str(BASE / "output" / f"cover-{num:03d}-*.md")))
    if not hits:
        print(f"черновик output/cover-{num:03d}-*.md не найден")
        return 1
    f = Path(hits[0])
    raw = f.read_text(encoding="utf-8")
    body = _body_of(raw).strip()
    from core.user_profile import profile
    name = profile()["candidate"]["full_name"]
    problems = []

    # 1) слова (тело без подписи)
    words = len(re.findall(r"\S+", body))
    if not (MIN_WORDS <= words <= MAX_WORDS):
        problems.append(f"слов {words} вне бюджета {MIN_WORDS}-{MAX_WORDS}")

    # 2) em/en-dash: замена с отчётом (тело)
    ndash = len(DASH_RE.findall(body))
    if ndash:
        print(f"замена: {ndash} em/en-dash → '-'")
        body = DASH_RE.sub("-", body)

    # 3) чистовик: шапка как была, тело + подпись
    head = raw.split("\n---\n", 1)[0]
    final = f"{head}\n---\n{body}{sign_block()}\n"
    final_path = BASE / "output" / f"cover-final-{num:03d}.md"
    final_path.write_text(final, encoding="utf-8")

    # 4) факт-гвард по ЧИСТОВИКУ (подпись тоже проверяем)
    gr = fact_guard(final_path)
    for b in gr["blocks"]:
        problems.append(f"гвард ⛔ {b}")
    for w in gr["warns"]:
        print(f"  ⚠ {w}")

    if problems:
        print("ВЕРДИКТ: ПЕРЕПИСАТЬ")
        for p in problems:
            print(f"  ⛔ {p}")
        return 1
    print(f"ВЕРДИКТ: OK ({words} слов) → {final_path.name} "
          f"[НЕ отправлено, {date.today().isoformat()}]")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["brief", "check"])
    ap.add_argument("num", type=int)
    a = ap.parse_args()
    return cmd_brief(a.num) if a.cmd == "brief" else cmd_check(a.num)


if __name__ == "__main__":
    sys.exit(main())
