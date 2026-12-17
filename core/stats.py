# -*- coding: utf-8 -*-
"""stats.py — воронка и velocity из трекера + ledger (порт stats/funnel-velocity).

Честность: цензурирование («n ещё ждут — исключены»), медиана при n≥3,
сравнительные выводы при n≥20. Живой трекер пустой во время стройки —
все числа честно нулевые, никаких выдуманных бенчмарков.

Запуск: python core/stats.py
"""
from __future__ import annotations

import statistics
import sys
from datetime import date
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core import tracker

RANKS = {"evaluated": 1, "speculative": 1, "applied": 2, "responded": 3,
         "assessment": 3, "interview": 4, "offer": 5, "hired": 6}


def load_ledger() -> list:
    out = []
    f = tracker.LEDGER
    if not f.exists():
        return out
    for ln in f.read_text(encoding="utf-8").splitlines():
        parts = ln.split("\t")
        if len(parts) >= 6 and parts[0] != "tracker#":
            out.append({"num": parts[0], "date": parts[1], "frm": parts[2],
                        "to": parts[3], "source": parts[4]})
    return out


def funnel() -> dict:
    """ever-воронка: максимальный достигнутый ранг по строке (ledger живее)."""
    rows = tracker._load_rows()
    best = {}
    for e in load_ledger():
        r = RANKS.get(e["to"], 0)
        if r > best.get(e["num"], 0):
            best[e["num"]] = r
    for r in rows:
        st = RANKS.get(r[5], 0)
        if st > best.get(r[0], 0):
            best[r[0]] = st
    counts = {}
    for num, r in best.items():
        counts[r] = counts.get(r, 0) + 1
    n_applied = sum(v for k, v in counts.items() if k >= 2)
    n_resp = sum(v for k, v in counts.items() if k >= 3)
    n_int = sum(v for k, v in counts.items() if k >= 4)
    n_offer = sum(v for k, v in counts.items() if k >= 5)
    return {"evaluated": len(rows), "applied": n_applied, "responded": n_resp,
            "interview": n_int, "offer": n_offer,
            "resp_rate": round(n_resp / n_applied * 100, 1) if n_applied else None,
            "interview_rate": round(n_int / n_applied * 100, 1) if n_applied else None}


def velocity() -> dict:
    """Медиана дней по хопам applied→responded→interview (цензурирование)."""
    events = {}
    for e in load_ledger():
        events.setdefault(e["num"], []).append((e["date"], e["to"]))
    hops = {"applied→responded": [], "responded→interview": [],
            "applied→rejected": []}
    waiting = 0
    for num, evs in events.items():
        evs.sort()
        first = {}
        for d, to in evs:
            first.setdefault(to, date.fromisoformat(d))
        a = first.get("applied")
        if not a:
            continue
        for hop, (frm, to) in {"applied→responded": ("applied", "responded"),
                               "responded→interview": ("responded", "interview")}.items():
            if frm in first and to in first:
                hops[hop].append((first[to] - first[frm]).days)
        if "rejected" in first:
            hops["applied→rejected"].append((first["rejected"] - a).days)
        elif not any(t in first for t in ("responded", "interview", "offer")):
            waiting += 1
    out = {}
    for hop, days in hops.items():
        if len(days) >= 3:
            out[hop] = {"median": statistics.median(days), "n": len(days)}
        elif days:
            out[hop] = {"n": len(days), "median": None}
    if waiting:
        out["_censored"] = {"still_waiting": waiting}
    return out


def main() -> int:
    f = funnel()
    v = velocity()
    print("=== ВОРОНКА (ever) ===")
    for k in ("evaluated", "applied", "responded", "interview", "offer"):
        print(f"  {k:>10}: {f[k]}")
    for k in ("resp_rate", "interview_rate"):
        if f[k] is not None:
            print(f"  {k:>14}: {f[k]}%")
    print("=== VELOCITY (медианы дней, n≥3) ===")
    for hop, st in v.items():
        print(f"  {hop}: {st}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
