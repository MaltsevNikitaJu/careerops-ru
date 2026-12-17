# -*- coding: utf-8 -*-
"""check_liveness.py — проверка Pending-инбокса на живость.

Ранг 1 (zero-browser): hirehi API status.
Ранг 2 (SSR requests): hh-карточка (302→tyumen → h1-каскад), rabota-карточка,
habr-карточка. Браузер не нужен — все трое отдают SSR-HTML гостю.

Запись: data/liveness-checks.tsv (1 строка на URL, newer-wins —
перезапись файла); expired с closure_evidence → scan-history skipped_expired
(снимается поздним added) + строка уходит в ## Processed зачёркнутой.

Запуск:  python core/check_liveness.py [--limit N] [--dry]
"""
from __future__ import annotations

import argparse
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

import requests

from core.liveness import (ACTIVE, UNCERTAIN, Verdict, classify_hirehi,
                           classify_html)
from core.store import ScanHistory, esc

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "Chrome/130.0.0.0"}
LIV_FILE = BASE / "data" / "liveness-checks.tsv"


def probe(url: str) -> Verdict:
    """Зонд по хосту: ранг 1 (API) → ранг 2 (SSR-карточка)."""
    host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
    if "hirehi." in host:
        jid = url.rstrip("/").rsplit("/", 1)[-1]
        r = requests.get(f"https://hirehi.ru/api/jobs/{jid}",
                         headers=UA, timeout=30)
        if r.status_code == 404:
            return Verdict("expired", "http_gone")
        r.raise_for_status()
        return classify_hirehi(r.json())
    # hh: 302 на региональный хост — идём сразу туда с редиректами
    r = requests.get(url, headers=UA, timeout=30)
    html = r.text
    marker = r'data-qa="vacancy-title"'
    if "rabota." in host:
        marker = r'class="vacancy-card__title"|itemprop="title"'
    if "habr" in host:
        marker = r'class="vacancy-show"'
    return classify_html(r.status_code, html, active_marker=marker)


def load_pending(limit: int | None) -> list:
    """[(url, строка)] из ## Pending."""
    text = (BASE / "data" / "pipeline.md").read_text(encoding="utf-8")
    sec = text.split("## Pending", 1)
    if len(sec) < 2:
        return []
    pend = sec[1].split("## Processed", 1)[0]
    out = []
    for ln in pend.splitlines():
        m = re.match(r"- \[ \]\s+(\S+)", ln)
        if m:
            out.append((m.group(1), ln))
            if limit and len(out) >= limit:
                break
    return out


def write_checks(rows: dict) -> None:
    """1 строка на URL; более старый вердикт не затирает новый."""
    old: dict = {}
    if LIV_FILE.exists():
        for ln in LIV_FILE.read_text(encoding="utf-8").splitlines()[1:]:
            if "\t" in ln:
                u, ts, res = ln.split("\t", 2)
                old[u] = (ts, res)
    merged = dict(old)
    for u, (ts, res) in rows.items():
        if u not in old or old[u][0] <= ts:
            merged[u] = (ts, res)
    with LIV_FILE.open("w", encoding="utf-8", newline="\n") as f:
        f.write("url\tchecked_at\tresult\n")
        for u, (ts, res) in merged.items():
            f.write(f"{esc(u)}\t{ts}\t{res}\n")


def mark_processed(url: str) -> None:
    """Строка из Pending → Processed, зачёркнутая (не удаляем — история)."""
    p = BASE / "data" / "pipeline.md"
    text = p.read_text(encoding="utf-8")
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("- [ ] ") and ln.split()[2] == url:
            lines[i] = "- [x] ~~" + ln[6:] + "~~ (expired)"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(limit: int | None, dry: bool) -> int:
    pend = load_pending(limit)
    print(f"проверяю {len(pend)} Pending-строк")
    hist = ScanHistory(BASE / "data" / "scan-history.tsv")
    results: dict = {}
    n_active = n_exp = n_unc = 0
    for i, (url, _) in enumerate(pend, 1):
        try:
            v = probe(url)
        except Exception as e:
            v = Verdict(UNCERTAIN, f"error:{str(e)[:40]}")
        ts = datetime.now().isoformat(timespec="seconds")
        results[url] = (ts, f"{v.result}:{v.reason}")
        if v.result == ACTIVE:
            n_active += 1
        elif v.result == "expired":
            n_exp += 1
            print(f"  ✗ {url} — {v.reason}")
            if not dry and v.closure_evidence:
                hist.append(url, "skipped_expired", portal=_portal(url))
                mark_processed(url)
        else:
            n_unc += 1
        if i % 25 == 0:
            print(f"  … {i}/{len(pend)}")
        time.sleep(random.uniform(1.2, 2.2))  # вежливость к хостам
    if not dry:
        write_checks(results)
    print(f"\nИТОГ: {n_active} живых, {n_exp} закрытых, {n_unc} неясных")
    return 0


def _portal(url: str) -> str:
    m = re.search(r"(hh\.ru|rabota\.ru|hirehi\.ru|habr\.com)", url)
    return m.group(1).split(".")[0] if m else ""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    sys.exit(main(a.limit, a.dry))
