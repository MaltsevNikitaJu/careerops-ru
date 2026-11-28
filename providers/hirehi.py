# -*- coding: utf-8 -*-
"""hirehi.py — hirehi.ru, публичный API /api/search/jobs (без браузера).

Разведка 23.11 + смоук 27.11: GET https://hirehi.ru/api/search/jobs
отдаёт JSON с jobs[] (id/title/company/salary_display/level/format).
hh-происхождение видно по company_icon='company_hh<id>...' — эвристика,
не точный маппинг: hh_id НЕ извлекается без клик-флоу, поэтому hirehi —
обычный источник (не зеркало): дедуп по URL.

Разведка 28.11 (DOM, дублирует поля API): .job-tag.job-level — грейд →
суффикс description «[грейд: …]»; format-remote → remote; даты в DOM
СЛОВЕСНЫЕ («сегодня», «вчера», «N дней назад») — _parse_posted сводит
их (и ISO/epoch) к epoch ms от today.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import requests

from core.job import Job

API = "https://hirehi.ru/api/search/jobs"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "Chrome/130.0.0.0"}

_DAYS_AGO = re.compile(r"(\d+)\s*дн[еия]", re.I)


def _parse_posted(raw, today: datetime | None = None) -> int | None:
    """Дата публикации → epoch ms. Словесные формы (DOM-стиль hirehi):
    сегодня=today, вчера=today-1, «N дн… назад»=today-N, «час/минут
    назад»=today; ISO-строки и epoch (s/ms) — насквозь."""
    if raw is None or raw == "":
        return None
    base = (today or datetime.now()).replace(
        hour=0, minute=0, second=0, microsecond=0)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return int(raw if raw > 1e11 else raw * 1000)
    s = str(raw).strip()
    if re.fullmatch(r"\d{10,13}", s):
        v = int(s)
        return v if v > 1e11 else v * 1000
    low = s.lower()
    if "сегодня" in low or "час" in low or "минут" in low:
        return int(base.timestamp() * 1000)
    if "вчера" in low:
        return int((base - timedelta(days=1)).timestamp() * 1000)
    m = _DAYS_AGO.search(low)
    if m:
        return int((base - timedelta(days=int(m.group(1))))
                   .timestamp() * 1000)
    try:
        return int(datetime.fromisoformat(
            s.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _first(v: dict, *keys):
    return next((str(v.get(k) or "").strip() for k in keys
                 if str(v.get(k) or "").strip()), "")


def fetch(entry: dict, ctx: dict | None = None) -> list:
    jobs: list[Job] = []
    params = dict(entry.get("params", {}))
    r = requests.get(API, params=params, headers=UA, timeout=30)
    r.raise_for_status()
    j = r.json()
    rows = j.get("jobs") if isinstance(j, dict) else j
    if rows is None or not isinstance(rows, list):
        raise ValueError(f"неожиданный конверт: {list(j)[:6] if isinstance(j, dict) else type(j)}")
    for v in rows:
        jid = str(v.get("id") or "")
        if not jid:
            continue
        # грейд (.job-tag.job-level в DOM; поле level в API)
        level = _first(v, "level", "job_level", "grade")
        desc = f"[грейд: {level}]" if level else ""
        fmt = _first(v, "format", "work_format", "job_format").lower()
        remote = "remote" in fmt or "удал" in fmt
        posted = None
        for k in ("published_at", "posted_at", "published", "date",
                  "created_at"):
            if v.get(k):
                posted = _parse_posted(v[k])
                if posted:
                    break
        sal = str(v.get("salary_display") or "").strip()
        if "не указ" in sal.lower():  # «зп не указана» — не тащим мусор
            sal = ""
        jobs.append(Job(
            title=str(v.get("title") or "")[:100],
            url=f"https://hirehi.ru/vacancy/{jid}",
            company=str(v.get("company") or ""),
            salary_display=sal,
            description=desc,
            posted_at=posted,
            workplace_type="remote" if remote else "",
            source="hirehi",
            external_id=jid,
        ))
    return jobs
