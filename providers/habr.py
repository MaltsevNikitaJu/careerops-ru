# -*- coding: utf-8 -*-
"""habr.py — career.habr.com, SSR-страница /vacancies (без браузера).

Карточка = class="vacancy-card": aria-label (тайтл), href=/vacancies/N,
<time datetime="ISO"> (в .vacancy-card__date), vacancy-card__company,
vacancy-card__salary (ОСТОРОЖНО: predicted-salary — оценка хабра, не
объявление работодателя — берём только если блок не содержит «не указана»).

JD со страницы вакансии: extract_description() режет по секции
.basic-section--appearance-vacancy-description (разведка 28.11) —
чистый текст без навигации; используется core/evaluate.extract_jd.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import requests

from core.job import Job

BASE_URL = "https://career.habr.com"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "Chrome/130.0.0.0"}

_DESC_SECTION = re.compile(
    r'class="[^"]*basic-section--appearance-vacancy-description[^"]*"')
_NEXT_SECTION = re.compile(r'basic-section--appearance-(?!vacancy-description)')


def extract_description(html: str) -> str:
    """Текст JD из HTML страницы вакансии: секция описания целиком,
    до следующей basic-section (без шапки/навигации/футера)."""
    m = _DESC_SECTION.search(html)
    if not m:
        return ""
    gt = html.find(">", m.end())  # конец открывающего тега секции
    rest = html[gt + 1:] if gt != -1 else html[m.end():]
    nxt = _NEXT_SECTION.search(rest)
    body = rest[:nxt.start()] if nxt else rest
    body = re.sub(r"<(script|style).*?</\1>", " ", body, flags=re.S)
    txt = re.sub(r"<[^>]+>", "\n", body)
    txt = re.sub(r"&nbsp;?", " ", txt)
    txt = re.sub(r"&amp;", "&", txt)
    txt = re.sub(r"&[a-zA-Z]+;", " ", txt)
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r"\n{2,}", "\n", txt).strip()
    return txt[:20000]


def _parse_cards(html: str) -> list:
    out = []
    for seg in re.split(r'class="vacancy-card"', html)[1:]:
        seg = seg[:4000]
        m = re.search(r'href="/vacancies/(\d+)"[^>]*aria-label="([^"]+)"',
                      seg) or re.search(
            r'aria-label="([^"]+)"[^>]*href="/vacancies/(\d+)"', seg)
        if not m:
            m2 = re.search(r'href="/vacancies/(\d+)"', seg)
            t2 = re.search(r'aria-label="([^"]+)"', seg)
            if not (m2 and t2):
                continue
            vid, title = m2.group(1), t2.group(1)
        else:
            g = m.groups()
            vid, title = (g[0], g[1]) if g[0].isdigit() else (g[1], g[0])
        comp = re.search(r'vacancy-card__company[^>]*>\s*<a[^>]*>([^<]+)<',
                         seg)
        # дата: time[datetime] внутри .vacancy-card__date (разведка 28.11);
        # фолбэк — любой time в карточке; Z-суффикс → +00:00 (py<3.11)
        tm = re.search(
            r'vacancy-card__date[^>]*>.*?<time[^>]+datetime="([^"]+)"',
            seg, re.S) or re.search(r'<time[^>]+datetime="([^"]+)"', seg)
        sal = re.search(r'vacancy-card__salary[^>]*>(.{0,220}?)</div>\s*</div>',
                        seg, re.S)
        sal_txt = ""
        if sal:
            raw = re.sub(r"<[^>]+>", " ", sal.group(1))
            raw = re.sub(r"\s+", " ", raw).strip()
            if raw and "не указана" not in raw.lower():
                sal_txt = raw[:60]
        pub = ""
        if tm:
            iso = tm.group(1).strip()
            if iso.endswith("Z"):
                iso = iso[:-1] + "+00:00"
            try:
                pub = str(int(datetime.fromisoformat(iso).timestamp() * 1000))
            except Exception:
                pass
        remote = "remote" if re.search(r"удал[её]нн", seg, re.I) else ""
        out.append(Job(
            title=title[:100],
            url=f"{BASE_URL}/vacancies/{vid}",
            company=comp.group(1).strip() if comp else "",
            salary_display=sal_txt,
            posted_at=int(pub) if pub else None,
            workplace_type=remote,
            source="habr",
            external_id=vid,
        ))
    return out


def fetch(entry: dict, ctx: dict | None = None) -> list:
    jobs: list[Job] = []
    pages = entry.get("pages", 3)
    params = {"type": "all"}
    if entry.get("remote", True):
        params["remote"] = "true"
    q = entry.get("query")
    if q:
        params["q"] = q
    for p in range(1, pages + 1):
        params["page"] = str(p)
        r = requests.get(f"{BASE_URL}/vacancies", params=params,
                         headers=UA, timeout=30)
        r.raise_for_status()
        cards = _parse_cards(r.text)
        if not cards:  # конец пагинации
            break
        jobs.extend(cards)
    return jobs
