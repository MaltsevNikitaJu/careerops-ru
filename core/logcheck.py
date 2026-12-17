# -*- coding: utf-8 -*-
"""logcheck.py — дайджест журналов для периодической самопроверки
(директива 13.12: «раз в какое-то время проверяй и фикси ошибки»).

Что делает: читает ops-*.jsonl с момента последней проверки (курсор
data/logs/.logcheck-cursor), группирует warn/error по событию,
печатает компактный дайджест. Exit 1, если есть НОВЫЕ error —
фоновый цикл зовёт меня только когда что-то реально сломалось.

Запуск: python core/logcheck.py [--all]   (--all — игнорировать курсор)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parent.parent
LOGS = BASE / "data" / "logs"
CURSOR = LOGS / ".logcheck-cursor"


def _records(since: str | None):
    if not LOGS.exists():
        return []
    out = []
    for p in sorted(LOGS.glob("ops-*.jsonl")):
        if since and p.stem < f"ops-{since[:10]}":
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if since and r.get("ts", "") <= since:
                continue
            out.append(r)
    return out


def main(all_time: bool) -> int:
    since = None
    if not all_time and CURSOR.exists():
        since = CURSOR.read_text(encoding="utf-8").strip() or None
    recs = _records(since)
    last_ts = max((r.get("ts", "") for r in recs), default="")
    errs = [r for r in recs if r.get("level") == "error"]
    warns = [r for r in recs if r.get("level") == "warn"]
    infos = [r for r in recs if r.get("level") == "info"]

    if not recs:
        print("логов с курсора нет — чисто")
        return 0

    print(f"с {since or 'начала'}: {len(infos)} событий, "
          f"{len(warns)} warn, {len(errs)} error")

    by = Counter(r.get("event", "?") for r in errs)
    for ev, n in by.most_common(10):
        ex = next(r for r in errs if r.get("event") == ev)
        print(f"  ✗ {ev} ×{n} | {ex.get('error', '')[:70]}")
    byw = Counter(r.get("event", "?") for r in warns)
    for ev, n in byw.most_common(6):
        print(f"  ⚠ {ev} ×{n}")

    if last_ts:
        CURSOR.parent.mkdir(parents=True, exist_ok=True)
        CURSOR.write_text(last_ts, encoding="utf-8")
    return 1 if errs else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="дайджест ops-журнала")
    ap.add_argument("--all", action="store_true",
                    help="игнорировать курсор (вся история)")
    a = ap.parse_args()
    sys.exit(main(a.all))
