# -*- coding: utf-8 -*-
"""interview_prep.py — раннер подготовки к интервью (режим
modes/interview_prep.md).

  pack N — пакет из отчёта N: Machine Summary, gaps, требование-риски
           (match != strong), истории по спросу из story-bank.
           Куда писать бриф: interview-prep/{NNN}-{slug}.md
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core.cover_draft import find_report, parse_summary


def risks_from_report(rep: Path) -> list:
    """Строки блока B с interview-risk/mitigation (если автор писал)."""
    txt = rep.read_text(encoding="utf-8")
    m = re.search(r"## B\)[^\n]*\n(.*?)(?=\n## )", txt, re.S)
    out = []
    if m:
        for ln in m.group(1).splitlines():
            if re.search(r"interview-risk|mitigation|risk", ln, re.I):
                out.append(ln.strip())
    return out


def cmd_pack(num: int) -> int:
    rep = find_report(num)
    s = parse_summary(rep)
    slug = rep.stem.split("-", 2)[-1]
    risk_reqs = [r for r in s.get("requirement_importance", [])
                 if r.get("match") not in ("strong", None)]
    print(f"=== PREP-ПАКЕТ #{num:03d} — режим modes/interview_prep.md ===")
    print(f"Отчёт: {rep.name}  score: {s.get('score')}  "
          f"decision: {s.get('decision')}")
    print(f"Компания/роль: см. отчёт блок A. Бриф → "
          f"interview-prep/{num:03d}-{slug}.md")
    print(f"\nGaps (прогноз вопросов №1): "
          f"{', '.join(s.get('gaps', [])) or '-'}")
    print(f"\nТребования с риском (⚠️/❌):")
    for r in risk_reqs:
        print(f"  [{r.get('match')}] {r.get('req')} "
              f"({r.get('importance')}) — проговори mitigation")
    ri = risks_from_report(rep)
    if ri:
        print(f"\nInterview-risk строки из блока B:")
        for ln in ri[:8]:
            print(f"  {ln[:150]}")
    sb = BASE / "interview-prep" / "story-bank.md"
    if sb.exists():
        demand = [ln.strip() for ln in sb.read_text(encoding="utf-8")
                  .splitlines() if "спрос)" in ln]
        if demand:
            print(f"\nИстории по спросу (репетиция в первую очередь):")
            for d in demand:
                print(f"  {d.lstrip('#').strip()}")
    print(f"\nЗапреты и структура: modes/interview_prep.md")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pack"])
    ap.add_argument("num", type=int)
    a = ap.parse_args()
    return cmd_pack(a.num)


if __name__ == "__main__":
    sys.exit(main())
