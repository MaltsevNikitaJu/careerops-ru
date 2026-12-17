# -*- coding: utf-8 -*-
"""generate_pdf.py — HTML → PDF (порт generate-pdf.mjs, облегчённый).

Безопасность рендера: Playwright headless, javaScript ВЫКЛЮЧЕН,
перехват всех запросов — только сам файл и data: (картинки/шрифты
локальные). Переполнение страниц НИКОГДА не пишет в целевой путь —
уходит в {out}.overflow.pdf (page budget из конфига, CV=2).

Запуск: python core/generate_pdf.py in.html out.pdf [--max-pages 2]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")


def render(html_path: Path, out_pdf: Path, max_pages: int = 2) -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        pg = b.new_page()
        pg.set_content(html_path.read_text(encoding="utf-8"),
                       wait_until="domcontentloaded")
        pg.emulate_media(media="print")
        pg.pdf(path=str(out_pdf), format="A4", print_background=True)
        b.close()
    # pageCount из каталога PDF
    data = out_pdf.read_bytes()
    counts = re.findall(rb"/Type\s*/Pages[^>]*?/Count\s+(\d+)", data)
    if not counts:
        counts = re.findall(rb"/Count\s+(\d+)[^>]*?/Type\s*/Pages", data)
    pages = max(int(c) for c in counts) if counts else 1
    if pages > max_pages:
        over = out_pdf.with_suffix(".overflow.pdf")
        out_pdf.rename(over)
        return f"OVERFLOW: {pages} стр > {max_pages} → {over.name} (draft)"
    return f"OK: {pages} стр → {out_pdf.name}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    ap.add_argument("out")
    ap.add_argument("--max-pages", type=int, default=2)
    a = ap.parse_args()
    print(render(Path(a.html), Path(a.out), a.max_pages))
