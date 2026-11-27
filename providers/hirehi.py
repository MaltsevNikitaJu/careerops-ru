# -*- coding: utf-8 -*-
"""hirehi.py — hirehi.ru, публичный API /api/search/jobs (без браузера).

Разведка 23.11 + смоук 27.11: GET https://hirehi.ru/api/search/jobs
отдаёт JSON с jobs[] (id/title/company/salary_display/level/format).
hh-происхождение видно по company_icon='company_hh<id>...' — эвристика,
не точный маппинг: hh_id НЕ извлекается без клик-флоу, поэтому hirehi —
обычный источник (не зеркало): дедуп по URL.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import requests

from core.job import Job

API = "https://hirehi.ru/api/search/jobs"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "Chrome/130.0.0.0"}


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
        jobs.append(Job(
            title=str(v.get("title") or "")[:100],
            url=f"https://hirehi.ru/vacancy/{jid}",
            company=str(v.get("company") or ""),
            salary_display=str(v.get("salary_display") or ""),
            source="hirehi",
            external_id=jid,
        ))
    return jobs
