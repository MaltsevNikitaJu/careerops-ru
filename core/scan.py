# -*- coding: utf-8 -*-
"""scan.py — ингест: провайдеры → фильтры → дедуп → pipeline + scan-history.

Запуск:  python core/scan.py [--dry]
Порядок фильтров (порт каскада career-ops, обрезанный под этап 1):
blacklist-маски → дедуп URL/ключа → fingerprint-дедуп → запись.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

import providers
from core import fingerprint as fp
from core.job import Job
from core.profile_admin import board_enabled, load_engine, queries_override
from core.store import Pipeline, ScanHistory

# ---- записи источников (portals.yml-аналог; вынесем в yaml на росте) ----
# vakradar: сайт закрылся анти-бот заглушкой (JS-challenge) — нужен
# браузер-рендер, вернём в этапе 2 вместе с liveness-браузером
PORTALS = {
    "hh": {
        "queries": ["frontend vue", "typescript разработчик",
                    "bitrix php разработчик", "fullstack удаленно"],
        "search_extra": {"schedule": "remote"},
    },
    "hirehi": {"params": {"q": "frontend"}},
    "rabota": {"queries": ["разработчик удаленно", "frontend удаленно",
                           "верстальщик удаленно", "php удаленно"],
               "pages": 2},
    "habr": {"remote": True, "pages": 3},
    "vakradar": {"pages": 2},
    # dreamjob: механика готова, но без фильтров выдача нерелевантная —
    # включить после подбора параметров поиска (см. providers/dreamjob.py)
}


def portal_entry(pid: str, engine: dict | None = None) -> dict | None:
    """entry провайдера pid: реестр PORTALS + правки engine.yml (профиль UI).

    boards.{pid}: false → None — борд выключен из скана (default True);
    {pid}.queries непустым списком перекрывает дефолт реестра (запросы
    из страницы профиля едут в провайдер тем же entry). Вне PORTALS →
    None: dreamjob-гейт прежний — конфигом борд вне реестра не включить.
    """
    if pid not in PORTALS or not board_enabled(pid, engine or {}):
        return None
    entry = dict(PORTALS[pid])
    q = queries_override(pid, engine or {})
    if q is not None:
        entry["queries"] = q
    return entry


def load_blacklist_masks() -> list:
    bl = (BASE / "data" / "blacklist.md").read_text(encoding="utf-8")
    if "```" not in bl:
        return []
    block = bl.split("```")[1]
    return [l.strip() for l in block.splitlines() if l.strip()]


def main(dry: bool = False) -> int:
    pkg = sys.modules["providers"]
    provs = providers.load_providers(pkg)
    print(f"провайдеров: {len(provs)} — {list(provs)}")

    masks = load_blacklist_masks()
    print(f"blacklist-масок: {len(masks)}")

    hist = ScanHistory(BASE / "data" / "scan-history.tsv")
    pipe = Pipeline(BASE / "data" / "pipeline.md")
    seen = hist.seen_keys() | pipe.pending_urls
    seen_fp = hist.seen_fingerprints()
    print(f"дедуп-память: {len(seen)} ключей, {len(seen_fp)} фингерпринтов")

    stats = {"added": 0, "skipped_blacklist": 0, "skipped_dup": 0,
             "skipped_fingerprint": 0}
    engine = load_engine()  # boards вкл/выкл + queries из профиля UI
    for pid, mod in provs.items():
        if pid not in PORTALS:  # гейт: бегают только включённые источники
            continue
        entry = portal_entry(pid, engine)
        if entry is None:  # выключен бордом engine.yml boards.{pid}
            print(f"— {pid}: выключен (engine.yml boards.{pid})")
            continue
        try:
            jobs: list[Job] = mod.fetch(entry)
        except Exception as e:
            print(f"!! провайдер {pid} упал: {e}")
            continue
        print(f"— {pid}: {len(jobs)} вакансий")
        for j in jobs:
            # 1) blacklist-маски по титулу
            if any(re.search(m, j.title, re.I) for m in masks):
                stats["skipped_blacklist"] += 1
                if not dry:
                    hist.append(j.url, "skipped_title", portal=j.source,
                                title=j.title, company=j.company,
                                posted_at=j.posted_at or "")
                continue
            # 2) дедуп по ключу (hh:{id} сворачивает зеркала)
            key = j.job_key()
            jkey = key if key.startswith("hh:") else j._norm_url()
            if jkey in seen or j._norm_url() in seen:
                stats["skipped_dup"] += 1
                continue
            # 3) fingerprint-дедуп (репосты с другим URL)
            f = j.fingerprint or (fp.simhash(j.description)
                                  if j.description else "")
            if f:
                hit = next((u for uf, u in seen_fp if fp.similar(uf, f)), None)
                if hit and hit != j._norm_url():
                    stats["skipped_fingerprint"] += 1
                    if not dry:
                        hist.append(j.url, "skipped_dup", portal=j.source,
                                    title=j.title, fingerprint=f,
                                    posted_at=j.posted_at or "")
                    continue
            # 4) новое → инбокс + история
            stats["added"] += 1
            sal = j.salary
            comp = j.salary_display
            if not comp and (sal.min or sal.max):
                comp = f"{sal.min or ''}–{sal.max or ''} {sal.currency}"
            posted = ""
            if j.posted_at:
                from datetime import datetime
                posted = datetime.fromtimestamp(
                    j.posted_at / 1000).strftime("%Y-%m-%d")
            if not dry:
                pipe.add(j.url, j.company, j.title, j.location, comp,
                         posted=posted)
                hist.append(j.url, "added", portal=j.source, title=j.title,
                            company=j.company, fingerprint=f,
                            posted_at=j.posted_at or "",
                            listing_key=key if key.startswith("hh:") else "")
            seen.add(jkey)
            seen.add(j._norm_url())
            if f:
                seen_fp.append((f, j._norm_url()))
    print(f"\nИТОГ: +{stats['added']} новых | "
          f"скипы: маски {stats['skipped_blacklist']}, "
          f"дубли {stats['skipped_dup']}, фингерпринты {stats['skipped_fingerprint']}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    sys.exit(main(a.dry))
