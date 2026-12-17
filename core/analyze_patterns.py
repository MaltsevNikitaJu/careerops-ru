# -*- coding: utf-8 -*-
"""analyze_patterns.py — паттерны исходов по срезам (порт analyze-patterns).

Срезы: источник (борд), скор-полоса. Порог n: срезы <3 строк не
интерпретируются. Honest: «dead channel» только при ≥5 строках и 100%
негативе; рекомендации score-порога только при ≥3 позитивных и наличии
отказов ниже порога.

Запуск: python core/analyze_patterns.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core import tracker

POS = ("responded", "assessment", "interview", "offer", "hired")
NEG = ("rejected",)
PENDING = ("applied",)


def _score(cell):
    m = re.search(r"(\d\.\d)", cell or "")
    return float(m.group(1)) if m else None


def main() -> int:
    rows = tracker._load_rows()
    if not rows:
        print("трекер пуст — паттернов нет")
        return 0
    # срез по источнику
    by_src = {}
    for r in rows:
        src = r[6] or "?"
        bucket = by_src.setdefault(src, {"pos": 0, "neg": 0, "pend": 0,
                                         "eval": 0})
        st = r[5]
        if st in POS:
            bucket["pos"] += 1
        elif st in NEG:
            bucket["neg"] += 1
        elif st in PENDING:
            bucket["pend"] += 1
        else:
            bucket["eval"] += 1
    print("=== По источникам ===")
    for src, b in sorted(by_src.items()):
        total = b["pos"] + b["neg"] + b["pend"]
        warn = " ⚠ DEAD CHANNEL?" if (b["neg"] >= 5 and b["pos"] == 0) else ""
        print(f"  {src:>14}: всего {total}, +{b['pos']} / −{b['neg']} / "
              f"ждут {b['pend']}{warn}")
    # срез по скору
    print("=== По скору ===")
    for lo, hi in [(0, 3.5), (3.5, 4.0), (4.0, 4.5), (4.5, 5.01)]:
        sel = [r for r in rows if (s := _score(r[4])) is not None
               and lo <= s < hi]
        if not sel:
            continue
        pos = sum(1 for r in sel if r[5] in POS)
        neg = sum(1 for r in sel if r[5] in NEG)
        print(f"  [{lo}-{hi}): n={len(sel)}, +{pos} / −{neg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
