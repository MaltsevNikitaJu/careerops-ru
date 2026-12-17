# -*- coding: utf-8 -*-
"""rejection_latency.py — пост-откликовое молчание → blacklist-кандидаты.

>30 дней без ответа после applied (courtesy-порог) → suggestion-строка
«компания — молчание N дн». Ничего не пишет (suggestion-only, как оригинал).

Запуск: python core/rejection_latency.py [--days 30]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core import tracker


def main(days: int) -> int:
    today = date.today()
    cutoff = today - timedelta(days=days)
    silent = []
    for r in tracker._load_rows():
        num, d, company, role, score, status = r[0], r[1], r[2], r[3], r[4], r[5]
        if status not in ("applied", "responded", "assessment"):
            continue
        try:
            applied = date.fromisoformat(d)
        except Exception:
            continue
        if applied < cutoff:
            silent.append((num, company, role, (today - applied).days))
    if not silent:
        print(f"молчания >{days} дн нет")
        return 0
    print(f"молчание >{days} дн (кандидаты в blacklist — suggestion):")
    for num, company, role, dd in sorted(silent, key=lambda x: -x[3]):
        print(f"- **{company or '?'}** — молчание {dd} дн "
              f"(#{num}, «{role[:40]}»)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    sys.exit(main(a.days))
