# -*- coding: utf-8 -*-
"""fetch_jds.py — пакетная загрузка JD для pending вакансий.

SSR через requests (без браузера): hh отдаёт HTML напрямую.
Результат — текст в jds/{sha16}.md (архив), индекс подхватит.

Запуск: python core/fetch_jds.py [N] [--urls-only]
"""
import argparse
import re
import sys
import time
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from core.evaluate import fetch_jd_to_archive
from core.reindex import DB_PATH, SOURCES
import sqlite3

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "Chrome/130.0.0.0 Safari/537.36"}


def pending_without_jd(db: Path, limit: int) -> list[dict]:
    """Вакансии без JD, приоритет: hh (SSR работает) → habr → rabota;
    hirehi мимо: его SSR-страницы стабильно 404 (боевой лог 05.12 —
    весь батч сгорал на них), отклики с hirehi идут через переход
    на hh."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("""
        SELECT j.job_key, j.url, j.title, j.company, j.portal
        FROM jobs j
        LEFT JOIN jd_texts t ON t.job_key = j.job_key
        WHERE t.job_key IS NULL AND j.url != '' AND j.url IS NOT NULL
          AND j.portal != 'hirehi'
        ORDER BY CASE WHEN j.portal = 'hh' THEN 0
                      WHEN j.portal = 'habr' THEN 1
                      WHEN j.portal = 'rabota' THEN 2
                      ELSE 3 END
        LIMIT ?
    """, (limit,)).fetchall()
    con.close()
    return [dict(zip(["job_key", "url", "title", "company", "portal"], r))
            for r in rows]


def run(limit: int = 50, urls_only: bool = False) -> int:
    jobs = pending_without_jd(DB_PATH, limit)
    print(f"без JD: {len(jobs)} (лимит {limit})")
    fetched = 0
    for i, j in enumerate(jobs, 1):
        if urls_only:
            print(f"  {j['url']}")
            continue
        print(f"  [{i}/{len(jobs)}] {j['title'][:40]}...", end=" ", flush=True)
        try:
            txt = fetch_jd_to_archive(j["url"], company=j["company"] or "?",
                                      title=j["title"] or "?", posted="?")
            if txt:
                fetched += 1
                print(f"✓ {len(txt)} симв")
            else:
                print("— пусто")
        except Exception as e:
            print(f"✗ {str(e)[:50]}")
        time.sleep(1.5)  # вежливость
    print(f"\nИТОГ: {fetched}/{len(jobs)} JD загружено")
    return fetched


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=50)
    ap.add_argument("--urls-only", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if run(a.n, a.urls_only) >= 0 else 1)
