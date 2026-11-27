# -*- coding: utf-8 -*-
"""rabota.py — rabota.ru через /api-web/v5 (прямой HTTP, без браузера).

Разведка 23.11: POST search_with_similar.json с заголовками application-id:13
+ x-token (без них — пустой ответ при 200); ответ {response:{vacancies}}
В КОРНЕ, без обёртки data. Прямой requests работает (смоук 28.11).
Удалёнка = filters.schedule_ids [6]. response!=null = уже откликались
(для ингеста не фильтр — наш дедуп по scan-history; но метку сохраняем
в trust_flags как сигнал «наш старый отклик»).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import requests

from core.job import Job
from core.secrets import get_secret

API = "https://www.rabota.ru/api-web/v5/vacancies/search_with_similar.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "Chrome/130.0.0.0",
      "application-id": "13",
      "x-token": get_secret("rabota_x_token"),
      "Content-Type": "application/json"}

# ранги region_id: 3 = Москва (дефолт сайта; удалёнка не зависит от региона)


def _one_page(query: str, offset: int, limit: int = 50) -> list:
    body = {
        "request": {
            "limit": limit, "offset": offset, "query": query,
            "location": {"region_id": 3},
            "filters": {"schedule_ids": [6], "experience_ids": [],
                        "industry_ids": [], "employment_ids": [],
                        "exclude_schedule_ids": [],
                        "specialization_ids": [],
                        "work_schedule_ids": [], "work_hour_ids": [],
                        "has_phone": False,
                        "is_employers_only": False,
                        "disallow_relocation": False,
                        "hide_not_for_retiree": False,
                        "hide_not_for_students": False,
                        "hide_not_for_handicapped": False,
                        "min_salary": 0},
            "sort": {"field": "date", "direction": "desc"},
        },
        "request_id": 7, "application_id": 13,
    }
    r = requests.post(API, json=body, headers=UA, timeout=30)
    r.raise_for_status()
    j = r.json()
    resp = j.get("response") or {}
    rows = resp.get("vacancies")
    if rows is None or not isinstance(rows, list):
        raise ValueError(f"неожиданный конверт rabota: {list(j)[:6]}")
    return rows


def fetch(entry: dict, ctx: dict | None = None) -> list:
    jobs: list[Job] = []
    for q in entry.get("queries", ["разработчик удаленно"]):
        for page in range(entry.get("pages", 2)):
            rows = _one_page(q, offset=page * 50)
            if not rows:
                break
            for v in rows:
                vid = str(v.get("id") or "")
                if not vid:
                    continue
                flags = []
                if v.get("response"):
                    flags.append("already_responded")
                jobs.append(Job(
                    title=str(v.get("title") or "")[:100],
                    url=f"https://www.rabota.ru/vacancy/{vid}",
                    company=str(v.get("company", {}).get("name", "")
                                if isinstance(v.get("company"), dict)
                                else v.get("company") or ""),
                    salary_display=str(v.get("salary_title")
                                       or v.get("salary") or ""),
                    source="rabota",
                    external_id=vid,
                    trust_score=100 - (10 if flags else 0),
                    trust_flags=",".join(flags),
                ))
    return jobs
