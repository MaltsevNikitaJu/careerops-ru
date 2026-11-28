# -*- coding: utf-8 -*-
"""rabota.py — rabota.ru через /api-web/v5 (прямой HTTP, без браузера).

Разведка 23.11: POST search_with_similar.json с заголовками application-id:13
+ x-token (без них — пустой ответ при 200); ответ {response:{vacancies}}
В КОРНЕ, без обёртки data. Прямой requests работает (смоук 28.11).
Удалёнка = filters.schedule_ids [6]. response!=null = уже откликались
(для ингеста не фильтр — наш дедуп по scan-history; но метку сохраняем
в trust_flags как сигнал «наш старый отклик»).

Разведка 28.11 (страница вакансии, SSR): зарплата надёжнее из schema.org
микроданных itemprop=baseSalary (+minValue/currency), вопросы
работодателя — блок .vacancy-card-questions. Это DOM страницы вакансии,
а список идёт через API → обогащение опционально: entry["ssr_detail"]=N
дотягивает N первых вакансий (чистый парсер _parse_ssr_detail — офлайн).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import requests

from core.job import Job, Salary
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


def _api_salary(v: dict):
    """Зарплата из API: salary-dict с границами → структурированная
    Salary (posted=True) + display (salary_title приоритетнее, он «как
    объявил работодатель»); иначе display из salary_title/salary-строки."""
    raw = v.get("salary")

    def pick(d: dict, *keys):
        return next((d[k] for k in keys if d.get(k) is not None), None)

    if isinstance(raw, dict):
        mn, mx = pick(raw, "min_value", "minValue", "min", "from"), \
            pick(raw, "max_value", "maxValue", "max", "to")
        cur = str(pick(raw, "currency", "currency_code") or "RUB")
        disp = v.get("salary_title") or " ".join(x for x in (
            f"от {mn}" if mn else "", f"до {mx}" if mx else "",
            cur if (mn or mx) else "") if x)
        sal = Salary()
        sal.min = int(mn) if str(mn).isdigit() else None
        sal.max = int(mx) if str(mx).isdigit() else None
        sal.currency = cur
        sal.posted = bool(sal.min or sal.max)
        return str(disp)[:60], sal
    return str(v.get("salary_title") or raw or "")[:60], None


def _prop(block: str, name: str) -> str:
    """itemprop-значение из микроданных: content=... или текст элемента
    (порядок атрибутов может быть любой)."""
    for p in (r'itemprop="%s"[^>]*\bcontent="([^"]*)"' % name,
              r'\bcontent="([^"]*)"[^>]*itemprop="%s"' % name,
              r'itemprop="%s"[^>]*>\s*([^<]+)' % name):
        m = re.search(p, block)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return ""


def _parse_ssr_detail(html: str) -> dict:
    """Микроданные страницы вакансии (разведка 28.11):
    itemprop=baseSalary (+minValue/maxValue/currency) и блок
    vacancy-card-questions. Чистая функция — тестируется офлайн."""
    out = {"salary_min": None, "salary_max": None, "currency": "",
           "questions": ""}
    m = re.search(r'itemprop="baseSalary"', html)
    if m:
        block = html[m.start():m.start() + 4000]
        out["salary_min"] = _num(_prop(block, "minValue"))
        out["salary_max"] = _num(_prop(block, "maxValue"))
        out["currency"] = _prop(block, "currency")
    q = re.search(r'class="[^"]*\bvacancy-card-questions\b[^"]*"', html)
    if q:
        gt = html.find(">", q.end())  # контейнер, не его __title
        start = gt + 1 if gt != -1 else q.end()
        block = html[start:start + 3000]
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", block)).strip()
        low = txt.lower()
        for head in ("вопросы от работодателя", "вопросы работодателя",
                     "вопросы"):
            if low.startswith(head):
                txt = txt[len(head):].lstrip(" :—-–").strip()
                break
        out["questions"] = txt[:400]
    return out


def _num(val: str):
    digits = re.sub(r"[^\d]", "", val or "")
    return int(digits) if digits else None


def _ssr_enrich(job: Job) -> None:
    """Лучший усилие: SSR-страница вакансии → зарплата из микроданных
    (если API не дал границ) + вопросы работодателя префиксом в
    description («Вопросы: …» — предпросмотр анкеты до отклика).
    Сетевые ошибки молча пропускаем: это обогащение, не источник."""
    try:
        r = requests.get(job.url, headers={"User-Agent": UA["User-Agent"]},
                         timeout=15)
        r.raise_for_status()
    except Exception:
        return
    d = _parse_ssr_detail(r.text)
    if (d["salary_min"] or d["salary_max"]) \
            and not (job.salary.min or job.salary.max):
        job.salary.min = d["salary_min"]
        job.salary.max = d["salary_max"]
        job.salary.currency = d["currency"] or "RUB"
        job.salary.posted = True
        if not job.salary_display:
            job.salary_display = " ".join(x for x in (
                f"от {d['salary_min']}" if d["salary_min"] else "",
                f"до {d['salary_max']}" if d["salary_max"] else "",
                job.salary.currency) if x)
    if d["questions"]:
        job.description = (f"Вопросы: {d['questions']}"
                           + (f" {job.description}"
                              if job.description else ""))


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
                disp, sal = _api_salary(v)
                jobs.append(Job(
                    title=str(v.get("title") or "")[:100],
                    url=f"https://www.rabota.ru/vacancy/{vid}",
                    company=str(v.get("company", {}).get("name", "")
                                if isinstance(v.get("company"), dict)
                                else v.get("company") or ""),
                    salary_display=disp,
                    salary=sal or Salary(),
                    source="rabota",
                    external_id=vid,
                    trust_score=100 - (10 if flags else 0),
                    trust_flags=",".join(flags),
                ))
    # opt-in: дотянуть детали по SSR-страницам (зарплата-микроданные +
    # вопросы работодателя) для N первых вакансий
    for j in jobs[: entry.get("ssr_detail", 0)]:
        _ssr_enrich(j)
    return jobs
