# -*- coding: utf-8 -*-
"""calibrate.py — предсказательная сила скора (порт calibrate.mjs).

Полосы <3.5 / 3.5–3.9 / 4.0–4.4 / ≥4.5 против interview-rate.
n<5 в полосе — ставки скрыты (counts видны). Verdict: separating
(крайние полосы ≥+10 п.п.) / inverted (≤−10) / flat / insufficient.
ADVISORY ONLY: скор-пороги не трогает и предложений не делает.

Запуск: python core/calibrate.py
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

BANDS = [(0.0, 3.5), (3.5, 4.0), (4.0, 4.5), (4.5, 5.01)]
MIN_N = 5


def _score_of(cell: str) -> float | None:
    m = re.search(r"(\d\.\d)", cell or "")
    return float(m.group(1)) if m else None


def main() -> int:
    from core.stats import load_ledger
    rows = tracker._load_rows()
    ledger = load_ledger()
    interviewed = set()
    for e in ledger:
        if e["to"] in ("interview", "offer", "hired"):
            interviewed.add(e["num"])
    bands = {i: {"n": 0, "int": 0} for i in range(len(BANDS))}
    in_flight = 0
    for r in rows:
        s = _score_of(r[4])
        if s is None:
            continue
        for i, (lo, hi) in enumerate(BANDS):
            if lo <= s < hi:
                bands[i]["n"] += 1
                if r[0] in interviewed:
                    bands[i]["int"] += 1
                elif r[5] in ("applied", "responded", "assessment"):
                    in_flight += 1
    print(f"калибровка скора (in-flight {in_flight} показаны, не в ставках):")
    rates = []
    for i, (lo, hi) in enumerate(BANDS):
        b = bands[i]
        if b["n"] == 0:
            print(f"  [{lo}-{hi}): n=0")
            continue
        if b["n"] < MIN_N:
            print(f"  [{lo}-{hi}): n={b['n']} (n too small, ставка скрыта)")
            rates.append(None)
        else:
            rate = b["int"] / b["n"] * 100
            rates.append(rate)
            print(f"  [{lo}-{hi}): n={b['n']}, interview {rate:.0f}%")
    vals = [r for r in rates if r is not None]
    verdict = "insufficient"
    if sum(1 for r in rates if r is not None) >= 2 and \
       rates[0] is not None and rates[-1] is not None:
        diff = rates[-1] - rates[0]
        verdict = ("separating" if diff >= 10 else
                   "inverted" if diff <= -10 else "flat")
    print(f"verdict: {verdict} (advisory only — пороги не меняются)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
