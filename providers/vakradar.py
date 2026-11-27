# -*- coding: utf-8 -*-
"""vakradar.py — агрегатор-зеркало hh (браузерный: анти-бот challenge).

Сайт закрыт JS-challenge'ом (гость получает заглушку 12КБ с кнопкой
«Продолжить») — requests бесполезен. Playwright: кнопка → карточки
(88 на главной). vid в /vacancy/<hh_id>/ — идеальное зеркало (job_key=hh:{id}).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from playwright.sync_api import sync_playwright

from core.job import Job
from core.browser import PROFILE

PAGES = ["https://vakradar.ru/"] + \
    [f"https://vakradar.ru/page/{i}/" for i in range(2, 4)]


def _render_with_challenge(url: str, pg) -> str:
    pg.goto(url, wait_until="domcontentloaded", timeout=40000)
    pg.wait_for_timeout(2000)
    try:  # challenge-кнопка (один раз за сессию профиля)
        pg.locator("button", has_text="Продолжить").first.click(
            timeout=3000)
        pg.wait_for_timeout(5000)
    except Exception:
        pass  # уже пройден
    return pg.content()


def fetch(entry: dict, ctx: dict | None = None) -> list:
    jobs: list[Job] = []
    with sync_playwright() as pw:
        ctx2 = pw.chromium.launch_persistent_context(
            str(PROFILE), headless=True,
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "Chrome/130.0.0.0", locale="ru-RU")
        pg = ctx2.pages[0] if ctx2.pages else ctx2.new_page()
        try:
            for url in PAGES[: entry.get("pages", 2)]:
                html = _render_with_challenge(url, pg)
                for seg in re.split(
                        r'(?=<a[^>]+href="/vacancy/)', html)[1:]:
                    m = re.match(r'<a[^>]+href="/vacancy/([^"/]+)/', seg)
                    if not m:
                        continue
                    vid = m.group(1)
                    if not vid.isdigit():
                        continue
                    txt = re.sub(r"\s+", " ",
                                 re.sub(r"<[^>]+>", " ", seg[:6000]))
                    tm = re.match(r"\s*(.{5,100}?)\s*(?:Опыт|Зарплата|$)",
                                  txt)
                    title = (tm.group(1).strip() if tm else txt[:60]).strip()
                    jobs.append(Job(
                        title=title[:100],
                        url=f"https://hh.ru/vacancy/{vid}",
                        hh_id=vid, source="vakradar",
                    ))
        finally:
            ctx2.close()
    return jobs
