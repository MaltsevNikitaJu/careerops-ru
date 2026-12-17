# -*- coding: utf-8 -*-
"""fetch_jds.py — пакетная загрузка JD для pending вакансий.

hh: БРАУЗЕРОМ на живом профиле (анти-бот 13.12 закрыл голый requests
403-ми на весь батч) — лок 'wave' как у волны, шаг демона идёт до
волн, конфликта нет. Прочие борды — прежний SSR-requests.
Результат — архив jds/, индекс подхватит.

Запуск: python core/fetch_jds.py [N] [--urls-only]
"""
import argparse
import hashlib
import re
import sys
import time
from pathlib import Path

import requests

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from core.evaluate import fetch_jd_to_archive
from core.reindex import DB_PATH, SOURCES
import sqlite3

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "Chrome/130.0.0.0 Safari/537.36"}

JS_JD = """() => {
  const d = document.querySelector('[data-qa="vacancy-description"]')
    || document.querySelector('.vacancy-description');
  if (d) return (d.innerText || '').trim();
  const h1 = document.querySelector('h1[data-qa="vacancy-title"]');
  if (!h1) return '';  // не страница вакансии
  return (document.body.innerText || '').trim().slice(0, 12000);
}"""


def _strike_pending(url: str) -> None:
    """Строку Pending → Processed (зачёркнутую): корка мёртвых не
    возвращается в батчи. Хелпер check_liveness не матчит наш формат
    строки (split()[2]=']'), закрываем сами — по префиксу URL."""
    p = BASE / "data" / "pipeline.md"
    text = p.read_text(encoding="utf-8")
    pref = f"- [ ] {url} "
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith(pref) or ln.rstrip() == f"- [ ] {url}":
            lines[i] = "- [x] ~~" + ln[6:] + "~~ (jd-dead)"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


_STRUCK: list = []


def browser_fetch_hh(jobs: list[dict]) -> tuple[int, int]:
    """JD hh через playwright на профиле движка. → (ok, всего)."""
    from engine.core.bootstrap import PROFILE_HH
    from engine.core.locks import ProfileLock
    lock = ProfileLock(PROFILE_HH, "wave")
    if not lock.acquire():
        print("  (профиль hh занят — JD-hh скип в этом прогоне)")
        return 0, len(jobs)
    ok = 0
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                str(PROFILE_HH), headless=True, locale="ru-RU",
                viewport={"width": 1280, "height": 900})
            try:
                pg = ctx.pages[0] if ctx.pages else ctx.new_page()
                for i, j in enumerate(jobs, 1):
                    print(f"  [{i}/{len(jobs)}] {j['title'][:40]}…",
                          end=" ", flush=True)
                    try:
                        pg.goto(j["url"], wait_until="domcontentloaded",
                                timeout=30000)
                        pg.wait_for_timeout(2200)
                        txt = pg.evaluate(JS_JD)
                        if not txt or len(txt) < 200:
                            print("— пусто/не страница (закрываю строку)")
                            # «Вам недоступна эта вакансия»/архив —
                            # корка pending: закрываем, чтобы не
                            # возвращаться каждый цикл (как liveness)
                            _strike_pending(j["url"])
                            _STRUCK.append(j["url"])
                            continue
                        h = hashlib.sha256(j["url"].encode()) \
                            .hexdigest()[:16]
                        jf = BASE / "jds" / f"{h}.txt"
                        jf.parent.mkdir(exist_ok=True)
                        jf.write_text(
                            f"URL: {j['url']}\nКомпания: "
                            f"{j['company'] or '?'}\nТитул: "
                            f"{j['title'] or '?'}\nОпубликовано: ?\n"
                            f"--- JD вербатим ---\n{txt}",
                            encoding="utf-8")
                        ok += 1
                        print(f"✓ {len(txt)} симв")
                    except Exception as e:
                        print(f"✗ {str(e)[:45]}")
                    time.sleep(1.8)  # вежливость к hh
            finally:
                ctx.close()
    finally:
        lock.release()
    return ok, len(jobs)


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
                      ELSE 3 END,
                 COALESCE(NULLIF(j.first_seen, ''), j.posted) DESC
        LIMIT ?
    """, (limit,)).fetchall()
    con.close()
    return [dict(zip(["job_key", "url", "title", "company", "portal"], r))
            for r in rows]


def run(limit: int = 50, urls_only: bool = False) -> int:
    jobs = pending_without_jd(DB_PATH, limit)
    print(f"без JD: {len(jobs)} (лимит {limit})")
    if urls_only:
        for j in jobs:
            print(f"  {j['url']}")
        return 0
    # hh — браузером (403 на requests с 13.12); прочие — SSR как раньше
    hh = [j for j in jobs if "hh.ru" in (j["url"] or "")]
    rest = [j for j in jobs if "hh.ru" not in (j["url"] or "")]
    ok = total = 0
    if hh:
        ok_hh, n = browser_fetch_hh(hh)
        ok += ok_hh
        total += n
    fetched = 0
    for i, j in enumerate(rest, 1):
        print(f"  [{i}/{len(rest)}] {j['title'][:40]}...", end=" ", flush=True)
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
    ok += fetched
    total += len(rest)
    print(f"\nИТОГ: {ok}/{total} JD загружено")
    from core import oplog
    oplog.log("jd-fetch", ok=ok, total=total,
              dead=len(_STRUCK))
    return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=50)
    ap.add_argument("--urls-only", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if run(a.n, a.urls_only) >= 0 else 1)
