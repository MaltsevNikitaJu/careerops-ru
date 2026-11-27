# -*- coding: utf-8 -*-
"""dreamjob.py — hh-зеркало dreamjob.ru (браузерный, ВЫКЛЮЧЕН до фильтров).

Механика (разведка 28.11): Playwright рендерит /vakansii (9МБ DOM);
id вакансии = span.pressence_counter[data-id=<hh_id>]; карточка —
title+зарплата+условия. БЕЗ URL-фильтров выдача нерелевантная
(продавцы, билайн-города) → в PORTALS не включён; включить после
подбора параметров поиска (город/удалёнка/категория).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from playwright.sync_api import sync_playwright

from core.browser import PROFILE
from core.job import Job

URL = "https://dreamjob.ru/vakansii"

EXTRACT_JS = """() => {
    const out = [];
    for (const sp of document.querySelectorAll('span.pressence_counter')) {
        const id = sp.getAttribute('data-id');
        if (!id || !/^\\d+$/.test(id)) continue;
        let card = sp.closest('[class*=vacan]') || sp.parentElement;
        while (card && card.parentElement && (card.innerText || '').length < 30) {
            card = card.parentElement;
        }
        const txt = (card ? card.innerText : '').slice(0, 160)
            .replace(/\\s+/g, ' ').trim();
        out.push({id, txt});
    }
    return out;
}"""


def fetch(entry: dict, ctx: dict | None = None) -> list:
    jobs: list[Job] = []
    with sync_playwright() as pw:
        c = pw.chromium.launch_persistent_context(
            str(PROFILE), headless=True,
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "Chrome/130.0.0.0", locale="ru-RU")
        pg = c.pages[0] if c.pages else c.new_page()
        try:
            pg.goto(URL, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(4000)
            for x in pg.evaluate(EXTRACT_JS):
                title = x["txt"].split("Нет опыта")[0].strip()[:100]
                if not title:
                    continue
                jobs.append(Job(
                    title=title,
                    url=f"https://hh.ru/vacancy/{x['id']}",
                    hh_id=x["id"], source="dreamjob",
                ))
        finally:
            c.close()
    return jobs
