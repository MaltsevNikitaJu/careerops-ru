# -*- coding: utf-8 -*-
"""check_layout.py — детерминированная проверка вёрстки HTML (без vision).

Проверяет в headless-рендере: элементы, чей текст шире контейнера
(scrollWidth > clientWidth), пустые секции h2, элементы за пределами
body. Это замена «посмотреть глазами» для машинных дефектов: обрезки,
наложения шире, пустые блоки.

Запуск: python core/check_layout.py in.html
Выход: «LAYOUT OK» или список дефектов (код возврата 1).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")

JS = """
() => {
  const bad = [];
  // 1) текст шире элемента (обрезка / переполнение)
  for (const el of document.querySelectorAll('h1,h2,p,li,span,td,div')) {
    if (el.scrollWidth > el.clientWidth + 1) {
      bad.push(['overflow-x', el.tagName + '.' + (el.className || ''),
                el.scrollWidth + '>' + el.clientWidth,
                (el.textContent || '').trim().slice(0, 60)]);
    }
  }
  // 2) пустые секции: h2, после которого до следующего h2/h1 нет текста
  const heads = [...document.querySelectorAll('h1,h2')];
  for (let i = 0; i < heads.length; i++) {
    let node = heads[i].nextElementSibling, text = false;
    while (node && !/^H[12]$/.test(node.tagName)) {
      if ((node.textContent || '').trim()) { text = true; break; }
      node = node.nextElementSibling;
    }
    if (!text) bad.push(['empty-section', heads[i].tagName,
                         heads[i].textContent.trim(), '']);
  }
  // 3) горизонтальный скролл страницы
  const d = document.documentElement;
  if (d.scrollWidth > d.clientWidth + 1)
    bad.push(['page-overflow', 'html', d.scrollWidth + '>' + d.clientWidth, '']);
  return bad;
}
"""


def check(html_path: Path) -> list:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        pg = b.new_page()
        pg.set_content(html_path.read_text(encoding="utf-8"),
                       wait_until="domcontentloaded")
        pg.emulate_media(media="print")
        bad = pg.evaluate(JS)
        b.close()
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    a = ap.parse_args()
    bad = check(Path(a.html))
    if not bad:
        print("LAYOUT OK")
        return 0
    for kind, el, dims, text in bad:
        print(f"✗ {kind}: {el} [{dims}] «{text}»")
    return 1


if __name__ == "__main__":
    sys.exit(main())
