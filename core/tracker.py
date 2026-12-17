# -*- coding: utf-8 -*-
"""tracker.py — канонический писатель трекера (порт set-status/merge-tracker).

Один шлюз на все записи: add_row() для новых заявок, set_status() для
переходов (пишет ledger-строку). Follow-up-пин сеется при Applied.
Формат applications.md — markdown-таблица; даты живут в ledger/Date,
в Status — только каноническое значение из states.yml.
"""
from __future__ import annotations

import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import yaml

BASE = Path(__file__).parent.parent
APPS = BASE / "data" / "applications.md"
LEDGER = BASE / "data" / "status-log.tsv"
FOLLOWUPS = BASE / "data" / "follow-ups.md"

HEADER = ("| # | Date | Company | Role | Score | Status | Source | Report "
          "| Notes |")


def _states() -> dict:
    return yaml.safe_load(
        (BASE / "templates" / "states.yml").read_text(encoding="utf-8"))["states"]


def _load_rows() -> list:
    rows = []
    for ln in APPS.read_text(encoding="utf-8").splitlines():
        if ln.startswith("| ") and not ln.startswith("| #") and "---" not in ln:
            cells = [c.strip() for c in ln.strip("|").split("|")]
            rows.append(cells)
    return rows


def _write_rows(rows: list) -> None:
    out = ["# Трекер заявок", "", HEADER,
           "|---|------|---------|------|-------|--------|--------|--------|-------|"]
    for r in rows:
        cells = (r + [""] * 9)[:9]
        cells = [c.replace("|", "/") for c in cells]
        out.append("| " + " | ".join(cells) + " |")
    APPS.write_text("\n".join(out) + "\n", encoding="utf-8")


def add_row(company: str, role: str, score: str, source: str,
            report: str = "—", notes: str = "", url: str = "") -> int:
    rows = _load_rows()
    num = max([int(r[0]) for r in rows if r[0].isdigit()], default=0) + 1
    if url:
        notes = (notes + f" url: {url}").strip()
    rows.append([str(num), date.today().isoformat(), company, role, score,
                 "applied" if source.startswith("wave") else "evaluated",
                 source, report, notes])
    _write_rows(rows)
    return num


def set_status(num: int, to: str, *, note: str = "",
               source: str = "manual") -> bool:
    st = _states()
    if to not in st:
        raise ValueError(f"неканонический статус {to}; канон: {list(st)}")
    rows = _load_rows()
    row = next((r for r in rows if r[0] == str(num)), None)
    if not row:
        return False
    frm = row[5] if row[5] in st else "-"
    row[5] = to
    if note:
        row[8] = (row[8] + f"; {note}").strip("; ")
    _write_rows(rows)
    with LEDGER.open("a", encoding="utf-8", newline="\n") as f:
        f.write(f"{num}\t{date.today().isoformat()}\t{frm}\t{to}\t"
                f"{source}\t{note}\n")
    if to == "applied":  # хук: сеем follow-up-пин (7 дней)
        seed_followup(num)
    return True


def seed_followup(num: int, days: int = 7) -> None:
    """Пин-директива: '- next #N YYYY-MM-DD'. Идемпотентен."""
    text = FOLLOWUPS.read_text(encoding="utf-8") if FOLLOWUPS.exists() else ""
    if re.search(rf"^- next #{num}\b", text, re.M):
        return
    due = (date.today() + timedelta(days=days)).isoformat()
    with FOLLOWUPS.open("a", encoding="utf-8", newline="\n") as f:
        f.write(f"- next #{num} {due}\n")


def due_followups() -> list:
    """Пины с датой ≤ сегодня — кому пора напомнить."""
    out = []
    if not FOLLOWUPS.exists():
        return out
    today = date.today().isoformat()
    for ln in FOLLOWUPS.read_text(encoding="utf-8").splitlines():
        m = re.match(r"- next #(\d+)\s+(\d{4}-\d{2}-\d{2})", ln)
        if m and m.group(2) <= today:
            out.append({"num": int(m.group(1)), "due": m.group(2), "raw": ln})
    return out


if __name__ == "__main__":
    if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
    import json
    cmd = sys.argv[1] if len(sys.argv) > 1 else "due"
    if cmd == "due":
        print(json.dumps(due_followups(), ensure_ascii=False, indent=1))
