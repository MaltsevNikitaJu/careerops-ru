# -*- coding: utf-8 -*-
"""contact_bridge.py — мост «черновик → канал контакта» (hh-чат/попап).

НИКОГДА не отправляет. Формирует пакет контакта в data/outreach-queue/
для движка отклика (движок ест очередь, когда конвейер включён):
  N --kind cover    — письмо из output/cover-final-{NNN}.md
  N --kind followup — фоллоу-ап из трекера (взят из cadence профиля)

Пакет: тема + тело + метаданные (vacancy url из отчёта, статус DRAFT).
Движок обязан: dry-режим по умолчанию, факт-гвард перед боевой отправкой.
"""
from __future__ import annotations

import argparse
import glob
import sys
from datetime import date
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
QUEUE = BASE / "data" / "outreach-queue"


def find_report_path(num: int) -> Path:
    hits = sorted(glob.glob(str(BASE / "reports" / f"{num:03d}-*.md")))
    if not hits:
        raise SystemExit(f"отчёт {num:03d} не найден")
    return Path(hits[0])


def report_url(rep: Path) -> str:
    for ln in rep.read_text(encoding="utf-8").splitlines():
        m = re_match_url(ln)
        if m:
            return m
    return "?"


def re_match_url(ln: str):
    import re
    m = re.search(r"https?://\S+", ln)
    return m.group(0) if m else None


def bridge(num: int, kind: str) -> int:
    rep = find_report_path(num)
    if kind == "cover":
        src = BASE / "output" / f"cover-final-{num:03d}.md"
        if not src.exists():
            print(f"нет {src} — сначала cover_draft check {num}")
            return 1
        text = src.read_text(encoding="utf-8")
    else:  # followup
        from core.email_draft import TEMPLATES
        t = TEMPLATES["followup"]
        role = rep.stem.split("-", 2)[-1]
        text = (f"Тема: {t['subject'].format(role=role, extra='')}\n---\n"
                + t["body"].format(role=role, extra=""))
    url = report_url(rep)
    QUEUE.mkdir(parents=True, exist_ok=True)
    dest = QUEUE / f"{num:03d}-{kind}-{date.today().isoformat()}.md"
    dest.write_text(
        f"# outreach {num:03d} {kind} [DRAFT — не отправлено]\n"
        f"vacancy: {url}\nотчёт: {rep.name}\n"
        f"создано: {date.today().isoformat()}\n\n{text}",
        encoding="utf-8")
    print(f"очередь → {dest}")
    print("движок отклика возьмёт отсюда при включённом конвейере "
          "(dry по умолчанию)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("num", type=int)
    ap.add_argument("--kind", choices=["cover", "followup"],
                    default="cover")
    a = ap.parse_args()
    return bridge(a.num, a.kind)


if __name__ == "__main__":
    sys.exit(main())
