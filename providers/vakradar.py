# -*- coding: utf-8 -*-
"""vakradar.py — агрегатор-зеркало hh (браузерный: анти-бот challenge).

Сайт закрыт JS-challenge'ом (гость получает заглушку 12КБ с кнопкой
«Продолжить») — requests бесполезен. Playwright: кнопка → карточки
(30 на главной, разведка 28.11). Карточки парсим DOM-селекторами
разведки: .vacancy-card, .company-line__name, [class*=salary],
.work-mode--remote; hh_id — из прямой ссылки a[href*="hh.ru/vacancy/<id>]
(span.pressence_counter исчез из DOM 28.11; внутренние /vacancy/<id> и
легаси-span — фолбэки). Навыки-теги (соседи .vacancy-card__link) идут в
description — обогащение SimHash. Если класс карточек переименуют —
старый regex-разбор по href как фолбэк.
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

EXTRACT_JS = """() => {
    const out = [];
    const hhRe = /hh\\.ru\\/vacancy\\/(\\d+)/;
    const localRe = /\\/vacancy\\/(\\d+)/;
    const clean = (s) => (s || '').replace(/\\s+/g, ' ').trim();
    for (const card of document.querySelectorAll('.vacancy-card')) {
        // hh_id: прямая ссылка на hh (pressence_counter исчез 28.11),
        // фолбэки: внутренняя /vacancy/<id>, легаси span[data-id]
        let vid = '';
        for (const a of card.querySelectorAll('a[href]')) {
            const href = a.getAttribute('href') || '';
            const m = href.match(hhRe) || href.match(localRe);
            if (m) { vid = m[1]; break; }
        }
        if (!vid) {
            const sp = card.querySelector('span.pressence_counter[data-id]');
            if (sp) vid = sp.getAttribute('data-id') || '';
        }
        if (!vid || !/^\\d+$/.test(vid)) continue;
        const q = (sel) => {
            const el = card.querySelector(sel);
            return el ? clean(el.textContent) : '';
        };
        const title = q('.vacancy-card__title') || q('.vacancy-card__link');
        const company = q('.company-line__name');
        // зарплата: «Зарплата не указана» текстом при пустой — режем
        let salary = '';
        for (const el of card.querySelectorAll('[class*="salary"]')) {
            const t = clean(el.textContent);
            if (t && !/не указана/i.test(t)) { salary = t.slice(0, 60); break; }
        }
        // теги-скиллы: соседи .vacancy-card__link («VueNuxtSCSS» =
        // отдельные дочерние элементы → собираем по одному)
        const skills = [];
        const link = card.querySelector('.vacancy-card__link');
        if (link && link.parentElement) {
            for (const el of link.parentElement.children) {
                if (el === link) continue;
                const cls = String(el.className || '');
                if (/salary|company|fact|work-mode|title|date/i.test(cls))
                    continue;
                const kids = el.querySelectorAll(':scope > *');
                const parts = kids.length >= 2
                    ? Array.from(kids).map((k) => clean(k.textContent))
                    : [clean(el.textContent)];
                for (const t of parts) {
                    if (t && t.length <= 40 &&
                        !/зарплата|не указана|опыт|удал[её]нн|компани/i.test(t))
                        skills.push(t);
                }
            }
        }
        out.push({
            vid, title, company, salary,
            skills: skills.slice(0, 12),
            remote: card.querySelector('.work-mode--remote') ? 1 : 0,
        });
    }
    return out;
}"""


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


def _jobs_from_dom(pg) -> list:
    """Основной путь: селекторы разведки 28.11 по готовому DOM."""
    jobs: list[Job] = []
    for x in pg.evaluate(EXTRACT_JS):
        title = (x.get("title") or "").strip()
        if not title:
            continue
        skills = [s for s in (x.get("skills") or []) if s]
        remote = bool(x.get("remote"))
        jobs.append(Job(
            title=title[:100],
            url=f"https://hh.ru/vacancy/{x['vid']}",
            company=(x.get("company") or "")[:80],
            location="remote" if remote else "",
            salary_display=x.get("salary") or "",
            description=("Навыки: " + ", ".join(skills)) if skills else "",
            workplace_type="remote" if remote else "",
            hh_id=x["vid"], source="vakradar",
        ))
    return jobs


_HREF = re.compile(
    r'<a[^>]+href="(?:https?://(?:www\.)?hh\.ru)?/vacancy/(\d+)["/?#]')


def _jobs_from_html(html: str) -> list:
    """Фолбэк (классы карточек переименовали): разбор по ссылкам
    /vacancy/<id> и прямым hh.ru/vacancy/<id>."""
    jobs: list[Job] = []
    segs = re.split(r'(?=<a[^>]+href="(?:https?://(?:www\.)?hh\.ru)?'
                    r'/vacancy/\d+(?:["?#/]))', html)[1:]
    for seg in segs:
        m = _HREF.search(seg)
        if not m:
            continue
        vid = m.group(1)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", seg[:6000]))
        tm = re.match(r"\s*(.{5,100}?)\s*(?:Опыт|Зарплата|$)", txt)
        title = (tm.group(1).strip() if tm else txt[:60]).strip()
        if not title:
            continue
        jobs.append(Job(
            title=title[:100],
            url=f"https://hh.ru/vacancy/{vid}",
            hh_id=vid, source="vakradar",
        ))
    return jobs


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
                page_jobs = _jobs_from_dom(pg)
                if not page_jobs:
                    page_jobs = _jobs_from_html(html)
                jobs.extend(page_jobs)
        finally:
            ctx2.close()
    return jobs
