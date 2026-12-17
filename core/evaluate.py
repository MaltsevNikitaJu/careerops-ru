# -*- coding: utf-8 -*-
"""evaluate.py — раннер триажа/оценки: Pending → пакеты для LLM-режимов.

Три команды:
  triage  [N]   — печатаешь пачку строк для modes/triage.md (title|company|
                  comp|loc, БЕЗ открытия URL); TRIAGE-ответы раннер ест из stdin
                  или файла: по строке "TRIAGE: ... | url"
  pack    N     — полная оценка одной вакансии: тянет JD (SSR), архивирует
                  jds/{sha8}.txt, резервирует номер отчёта, печатает пакет
  report  N     — зарезервированные номера (файл data/report-counter)
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

import requests

from core.check_liveness import load_pending

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "Chrome/130.0.0.0"}
COUNTER = BASE / "data" / "report-counter"


def parse_pending_line(line: str) -> dict:
    parts = [p.strip() for p in line.split("|")]
    d = {"url": parts[0], "raw": line}
    # позиционно после URL: company | title | loc | comp | метки
    d["company"] = parts[1] if len(parts) > 1 and parts[1] != "-" else ""
    d["title"] = parts[2] if len(parts) > 2 else ""
    d["location"] = parts[3] if len(parts) > 3 and parts[3] != "-" else ""
    d["comp"] = parts[4] if len(parts) > 4 and parts[4] != "-" else ""
    for p in parts[5:]:
        if p.startswith("posted:"):
            d["posted"] = p.split(":", 1)[1].strip()
    return d


def cmd_triage(n: int) -> int:
    pend = load_pending(n)
    if not pend:
        print("Pending пуст")
        return 1
    print(f"=== ПАЧКА ТРИАЖА ({len(pend)}) — режим modes/triage.md ===")
    for url, line in pend:
        d = parse_pending_line(line)
        print(f"VAC: {d.get('company') or '?'} | {d['title']} | "
              f"{d.get('comp') or 'комп?'} | {d.get('location') or 'лок?'} "
              f"| {d.get('posted', '')} | {url}")
    print("\nОтветы (по одной на вакансию, этот же порядок):")
    print("TRIAGE: VERDICT | Company | Role | X.X/5 | причина")
    return 0


def reserve_num() -> int:
    COUNTER.parent.mkdir(exist_ok=True)
    cur = int(COUNTER.read_text().strip() or 0) if COUNTER.exists() else 0
    cur += 1
    COUNTER.write_text(str(cur))
    return cur


def extract_jd(url: str) -> str:
    """SSR-текст вакансии (hh: div vacancy-description; habr: секция
    basic-section--appearance-vacancy-description; rabota: whole)."""
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    html = r.text
    if "career.habr.com" in url:
        # habr: чистая секция описания, без навигации (разведка 28.11)
        from providers.habr import extract_description
        jd = extract_description(html)
        if jd:
            return jd
    m = re.search(r'<div[^>]+data-qa="vacancy-description"[^>]*>(.*?)</div>\s*'
                  r'(?=<div|<footer|$)', html, re.S)
    body = m.group(1) if m else html
    # вырезаем скрипты/стили/теги
    body = re.sub(r"<(script|style).*?</\1>", " ", body, flags=re.S)
    txt = re.sub(r"<[^>]+>", "\n", body)
    txt = re.sub(r"&nbsp;?", " ", txt)
    txt = re.sub(r"&amp;", "&", txt)
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r"\n{2,}", "\n", txt).strip()
    return txt[:20000]


def fetch_jd_to_archive(url: str, company: str = "?", title: str = "",
                        posted: str = "?") -> str | None:
    """SSR-тяг JD вакансии → архив jds/{sha256(url)[:16]}.txt; текст или None.

    Переиспользуемый шов (pack здесь + витрина /api/job?fetch_jd=1 в
    dashboard_api): формат архива тот же, что исторически писал pack.
    None — JD пуст (архив не пишем); сетевые ошибки идут наверх
    исключением (pack падает как раньше, витрина ловит и деградирует
    в jd_fetched:false, не роняя API).
    """
    jd = extract_jd(url)
    if not jd:
        return None
    h = hashlib.sha256(url.encode()).hexdigest()[:16]
    jf = BASE / "jds" / f"{h}.txt"
    jf.parent.mkdir(exist_ok=True)
    jf.write_text(f"URL: {url}\nКомпания: {company or '?'}\n"
                  f"Титул: {title}\nОпубликовано: {posted}\n"
                  f"--- JD вербатим ---\n{jd}", encoding="utf-8")
    return jd


def cmd_pack(n: int) -> int:
    pend = load_pending(None)
    if not pend or n > len(pend):
        print(f"нет такой строки (всего {len(pend)})")
        return 1
    url, line = pend[n - 1]
    d = parse_pending_line(line)
    print(f"тяну JD: {url} …", file=sys.stderr)
    jd = fetch_jd_to_archive(url, company=d.get("company"),
                             title=d["title"], posted=d.get("posted", "?"))
    if jd is None:
        print("JD пуст — архив не писан, номер отчёта не резервирован",
              file=sys.stderr)
        return 1
    h = hashlib.sha256(url.encode()).hexdigest()[:16]
    num = reserve_num()
    print(f"=== ПАКЕТ ОЦЕНКИ #{num} — режим modes/oferta_ru.md ===")
    print(f"URL: {url}")
    print(f"Отчёт: reports/{num:03d}-...-{d.get('posted', 'nodate')}.md")
    print(f"JD-архив: jds/{h}.txt ({len(jd)} символов)")
    print("Читай: oferta_ru.md + _brief.md + cv.md + этот JD")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["triage", "pack", "report"])
    ap.add_argument("n", type=int, nargs="?", default=20)
    a = ap.parse_args()
    if a.cmd == "triage":
        return cmd_triage(a.n)
    if a.cmd == "pack":
        return cmd_pack(a.n)
    cur = int(COUNTER.read_text().strip() or 0) if COUNTER.exists() else 0
    print(f"зарезервировано отчётов: {cur}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
