# -*- coding: utf-8 -*-
"""detect_reposts.py — ghost-детект по scan-history (порт detect-reposts.mjs).

Кластер репостов = одна компания + одинаковый СЕТ слов тайтла (NFKC, lower,
без пунктуации; порядок свободен) + окно ≤90 дней + ≥2 РАЗНЫХ URL +
между первым и вторым появлением ≥1 день (0 дней = параллельные реквизиции
одного sweep, НЕ репост). Зеркальные хосты схлопываются (tyumen.hh.ru=hh.ru,
vakradar→hh). Advisory: репортит, ничего не пишет.

Запуск:  python core/detect_reposts.py [--days 90]
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core.store import ScanHistory

HOST_FOLDS = {
    "tyumen.hh.ru": "hh.ru", "hh.ru": "hh.ru",
    "www.rabota.ru": "rabota.ru", "rabota.ru": "rabota.ru",
    "career.habr.com": "habr.com",
    "hirehi.ru": "hirehi.ru", "www.hirehi.ru": "hirehi.ru",
    "vakradar.ru": "hh.ru",  # зеркало hh
    "www.vakradar.ru": "hh.ru",
}


def title_key(title: str) -> frozenset:
    t = unicodedata.normalize("NFKC", title or "").lower().replace("ё", "е")
    t = re.sub(r"[^a-zа-я0-9 ]+", " ", t)
    return frozenset(w for w in t.split() if len(w) > 1)


def host_of(url: str) -> str:
    m = re.search(r"^https?://([^/]+)", url or "")
    h = m.group(1).lower() if m else ""
    return HOST_FOLDS.get(h, h)


def _days(d1: str, d2: str) -> int:
    try:
        a = date.fromisoformat(d1[:10])
        b = date.fromisoformat(d2[:10])
        return abs((b - a).days)
    except Exception:
        return 0


def find_clusters(days: int = 90, path=None) -> list:
    hist = ScanHistory(path or BASE / "data" / "scan-history.tsv")
    added = [r for r in hist.rows
             if r.get("status") == "added" and r.get("url")]
    # группировка: компания (normalized) → сет слов тайтла → появления
    groups: dict = {}
    for r in added:
        comp = r.get("normalized_company") or "?"
        tk = title_key(r.get("title") or "")
        if not tk:
            continue
        groups.setdefault((comp, tk), []).append(r)
    clusters = []
    for (comp, tk), rows in groups.items():
        if len(rows) < 2:
            continue
        urls = {r["url"] for r in rows}
        if len(urls) < 2:
            continue  # один URL, повторные добавления — не репост
        dates = sorted(r.get("first_seen", "")[:10] for r in rows)
        span = _days(dates[0], dates[-1])
        if span > days:
            continue
        if span < 1:
            continue  # параллельные реквизиции одного sweep
        hosts = {host_of(u) for u in urls}
        clusters.append({
            "company": comp,
            "title": rows[0].get("title", "")[:60],
            "urls": sorted(urls),
            "hosts": sorted(hosts),
            "first": dates[0],
            "last": dates[-1],
            "span_days": span,
            "cross_board": len(hosts) > 1,
        })
    clusters.sort(key=lambda c: -c["span_days"])
    return clusters


def main(days: int) -> int:
    cl = find_clusters(days)
    cross = [c for c in cl if c["cross_board"]]
    print(f"кластеров репостов: {len(cl)} (из них межбордовых: {len(cross)})")
    for c in cl[:20]:
        flag = " ⟵ МЕЖБОРДОВЫЙ" if c["cross_board"] else ""
        print(f"— [{c['company'][:25]}] {c['title']}{flag}")
        print(f"   {c['first']} → {c['last']} ({c['span_days']} дн), "
              f"{len(c['urls'])} URL: {[u[:50] for u in c['urls'][:3]]}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=90)
    a = ap.parse_args()
    sys.exit(main(a.days))
