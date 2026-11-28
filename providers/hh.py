# -*- coding: utf-8 -*-
"""hh.py — провайдер hh.ru через официальную RSS-ленту поиска.

API hh закрыт для соискателей с 15.12.2025 (403) — RSS остаётся
официальным каналом (урок из job-hunt/hh_api.py). Один запрос
на query из entry['queries']; фильтры поиска hh работают как на сайте.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime

from defusedxml.ElementTree import fromstring as safe_fromstring

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent.parent))
import requests

from core.job import Job, Salary
from core.profile_admin import board_queries

RSS_URL = "https://hh.ru/search/vacancy/rss"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def fetch(entry: dict, ctx: dict | None = None) -> list:
    jobs: list[Job] = []
    # Запросы: entry скана (реестр + правка профиля UI) → engine.yml
    # hh.queries → дефолт реестра PORTALS (4 запроса; прежний fallback
    # с одиночным запросом больше не нужен — разрешение в profile_admin)
    for q in board_queries("hh", entry=entry):
        params = {"text": q}
        params.update(entry.get("search_extra", {}))
        r = requests.get(RSS_URL, params=params, headers=UA, timeout=30)
        r.raise_for_status()
        root = safe_fromstring(r.content)
        items = list(root.iter("item"))
        if not items:  # пусто vs сломано: пустая лента = легитимный ноль
            continue
        for it in items:
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            m = re.search(r"/vacancy/(\d+)", link)
            if not m:  # битая строка — continue, не исключение
                continue
            raw_desc = it.findtext("description") or ""
            company = ""
            cm = re.search(r"Вакансия компании:\s*([^<]+)", raw_desc)
            if cm:
                company = cm.group(1).strip()
            region = ""
            rm = re.search(r"Регион:\s*([^<]+)", raw_desc)
            if rm:
                region = rm.group(1).strip()
            desc = re.sub(r"<[^>]+>", " ", raw_desc)
            pub = ""
            try:
                # hh шлёт ISO-8601: 2026-11-26T10:41:15.253+03:00
                dt = datetime.fromisoformat(
                    (it.findtext("pubDate") or "").strip())
                pub = str(int(dt.timestamp() * 1000))
            except Exception:
                pass
            jobs.append(Job(
                title=title, url=link, hh_id=m.group(1),
                company=company, location=region,
                description=re.sub(r"\s+", " ", desc).strip(),
                posted_at=int(pub) if pub else None,
                source="hh",
            ))
    return jobs
