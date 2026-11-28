# -*- coding: utf-8 -*-
"""store.py — канонические читатели/писатели scan-history.tsv и pipeline.md.

Инварианты (АРХИТЕКТУРА.md): append-only; OBSERVATIONAL-статусы не пиняют
URL в дедупе; formula-escaping ячеек TSV; локальный день.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

COLS = ["url", "first_seen", "portal", "title", "company", "status",
        "location", "fingerprint", "posted_at", "trust_score",
        "trust_flags", "normalized_company", "requisition_id", "language",
        "listing_key", "closes_at", "employment_type"]

# статусы, НЕ пинящие URL (наблюдения, а не решения)
OBSERVATIONAL = {"skipped_title", "skipped_location", "skipped_age",
                 "skipped_salary", "skipped_content", "skipped_no_apply"}

LEDGER = " '"  # префикс против spreadsheet-формул


def esc(v) -> str:
    s = str(v if v is not None else "")
    if s.startswith(("=", "+", "-", "@")):
        return LEDGER + s
    return s


class ScanHistory:
    def __init__(self, path: Path):
        self.path = path
        self.rows: list[dict] = []
        self._load()

    def _load(self):
        if not self.path.exists():
            return
        lines = self.path.read_text(encoding="utf-8").splitlines()
        start = 0
        if lines and lines[0].startswith("url\t"):
            start = 1  # header (легаси-файлы могут быть без него)
        for ln in lines[start:]:
            if not ln.strip():
                continue
            vals = ln.split("\t")
            row = {COLS[i]: vals[i] for i in range(min(len(vals), len(COLS)))}
            self.rows.append(row)

    def seen_keys(self) -> set:
        """Пиняющие ключи: url (сырой И нормализованный — B1 аудита:
        норм-форма без схемы никогда не равна сырой, из-за чего не-hh
        борды ре-добавлялись каждым прогоном) + listing_key."""
        keys = set()

        def _norm(u: str) -> str:
            u = u.strip().rstrip("/")
            for pre in ("https://", "http://"):
                if u.startswith(pre):
                    u = u[len(pre):]
                    break
            return u

        for r in self.rows:
            if r.get("status") in OBSERVATIONAL or not r.get("url"):
                continue
            keys.add(r["url"])
            keys.add(_norm(r["url"]))
            if r.get("listing_key"):
                keys.add(r["listing_key"])
        return keys

    def seen_fingerprints(self) -> list:
        return [(r.get("fingerprint", ""), r.get("url", ""))
                for r in self.rows if r.get("fingerprint")]

    def append(self, url: str, status: str, *, portal="", title="",
               company="", location="", fingerprint="", posted_at="",
               trust_score=100, trust_flags="", listing_key="",
               language="ru", employment_type="") -> None:
        row = [esc(url), date.today().isoformat(), portal, esc(title),
               esc(company), status, esc(location), fingerprint,
               str(posted_at or ""), str(trust_score), esc(trust_flags),
               esc(_norm_company(company)), "", language, listing_key, "",
               esc(employment_type)]
        with self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(row) + "\n")
        # сразу в память — seen_keys не должен требовать перечитывания
        self.rows.append({COLS[i]: row[i] for i in range(len(COLS))})


def _norm_company(c: str) -> str:
    s = (c or "").strip().lower()
    s = re.sub(r"^(ооо|зао|оао|ип|ао|нко)\s+[-—]?\s*", "", s)
    return re.sub(r"[«»\"']", "", s)


class Pipeline:
    """Инбокс: ## Pending / ## Processed. Пиняют только '- [ ]' строки."""

    def __init__(self, path: Path):
        self.path = path
        self.pending_urls: set = set()
        self._load()

    def _load(self):
        if not self.path.exists():
            return

        def _norm(u: str) -> str:
            u = u.strip().rstrip("/")
            for pre in ("https://", "http://"):
                if u.startswith(pre):
                    u = u[len(pre):]
                    break
            return u

        in_pend = False
        for ln in self.path.read_text(encoding="utf-8").splitlines():
            if ln.startswith("## "):
                in_pend = "Pending" in ln
                continue
            m = re.match(r"- \[ \]\s*(\S+)", ln)
            if m and in_pend:
                self.pending_urls.add(m.group(1))
                self.pending_urls.add(_norm(m.group(1)))

    def add(self, job_url: str, company: str, title: str,
            location: str, comp: str, posted="", trust="") -> None:
        parts = [job_url, company or "-", title, location or "-",
                 comp or "-"]
        if posted:
            parts.append(f"posted: {posted}")
        if trust:
            parts.append(f"trust: {trust}")
        line = "- [ ] " + " | ".join(parts)
        # вставка в конец секции Pending
        text = self.path.read_text(encoding="utf-8")
        if "## Pending" not in text:
            text += "\n## Pending\n"
        idx = text.index("## Pending") + len("## Pending")
        nxt = text.find("## Processed", idx)
        insert_at = nxt if nxt != -1 else len(text)
        block = ("\n" if not text[:insert_at].endswith("\n") else "") + line
        text = text[:insert_at] + block + "\n" + text[insert_at:]
        # чистка возможных двойных пустых строк
        text = re.sub(r"\n{3,}", "\n\n", text)
        self.path.write_text(text, encoding="utf-8", newline="\n")
        self.pending_urls.add(job_url)
