# -*- coding: utf-8 -*-
"""job.py — единый Job-контракт (порт providers/_types.js career-ops).

Все провайдеры (этап 1) возвращают List[Job]. Инварианты:
- title и url обязательны (url — первичный дедуп-ключ);
- hh_id — глобальный ключ дедупа `hh:{id}` (зеркала vakradar/dreamjob
  обязаны прокидывать id оригинала);
- fingerprint (SimHash по JD) считается один раз при ингесте;
- ``пусто ≠ сломано``: провайдер, не нашедший секцию, кидает ProviderError,
  а не возвращает молча [].
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Salary:
    min: Optional[int] = None
    max: Optional[int] = None
    currency: str = "RUB"
    period: str = "month"      # month | year | hour
    posted: bool = False       # объявлена работодателем (не оценка)


@dataclass
class Job:
    title: str
    url: str
    company: str = ""
    location: str = ""
    posted_at: Optional[int] = None          # epoch ms
    description: str = ""                    # только если бесплатно в list-payload
    salary: Salary = field(default_factory=Salary)
    salary_display: str = ""                  # как объявил работодатель («от 100 000 ₽»)
    workplace_type: str = ""                 # remote | onsite | hybrid
    employment_type: str = ""                # full | part | project | contract
    language: str = "ru"
    external_id: str = ""                    # id на борде
    hh_id: str = ""                          # глобальный ключ `hh:{vacancy_id}`
    requisition_id: str = ""                 # REQ-ключ (hh не даёт; вакантно)
    fingerprint: str = ""                    # 16-hex SimHash JD (этап 1)
    trust_score: int = 100
    trust_flags: list = field(default_factory=list)
    source: str = ""                         # провайдер: hh | rabota | vakradar | ...
    archived_verbatim: bool = False          # JD сохранён в jds/

    # ---- ключи дедупа (канон) ----
    def job_key(self) -> str:
        """Глобальный ключ: hh-id бьёт URL; иначе нормализованный URL."""
        if self.hh_id:
            return f"hh:{self.hh_id}"
        return self._norm_url()

    def _norm_url(self) -> str:
        u = self.url.strip().lower()
        for pre in ("https://", "http://"):
            if u.startswith(pre):
                u = u[len(pre):]
        if u.startswith("www."):
            u = u[4:]
        # срез трекинг-параметров
        if "?" in u:
            base, _, q = u.partition("?")
            keep = [p for p in q.split("&")
                    if not p.startswith(("utm_", "ysclid", "vacancyId="))]
            u = base + ("?" + "&".join(keep) if keep else "")
        return u.split("#")[0]

    def is_aggregator_copy(self, aggregators: list) -> bool:
        return self.source in aggregators and bool(self.hh_id)


class ProviderError(Exception):
    """Провайдер не смог прочитать источник — ≠ «0 вакансий»."""
