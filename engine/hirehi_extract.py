# -*- coding: utf-8 -*-
"""hirehi_extract.py — извлечение hh_id из карточек hirehi (порт).

Перенесено из rebuild/hirehi_worker.py (разведка 23.11):
    python engine/hirehi_extract.py <url карточки>
      → JSON {status, hh_id?, url?} (+ строка HH_ID=<n> при успехе)

Флоу: goto → scroll 2500 → клик a.sidebar-apply-btn (НЕ .last — там
мобильная кнопка!) → модалка (письмо может быть/нет) → локаторный клик
«Перейти к отклику» (JS-клик вкладку НЕ открывает) → поллинг ctx.pages
на hh.ru/vacancy/N.

Отличия порта (пути/конфиг — только через engine.core.bootstrap):
  * профиль браузера — bootstrap.PROFILE_HIREHI, а не BASE.parent;
  * письмо в модалке НЕ вшито в код: берётся personal.hirehi_letter
    (config/engine-personal.yml, ключ описан в examples/); нет
    personal-конфига или ключа → письмо пропускаем, не крашимся
    (fail-soft, как bootstrap._read_yaml).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

# Скриптовый запуск (python engine/hirehi_extract.py <url>): движок —
# пакет от корня репо. При импорте пакетом/из теста путь уже есть —
# вставка идемпотентна.
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from engine.core import bootstrap  # noqa: E402 — после правки sys.path

PROFILE = bootstrap.PROFILE_HIREHI


def _letter_from_config() -> str:
    """personal.hirehi_letter; нет личного конфига/ключа → ""."""
    personal = bootstrap.load_engine_config().get("personal") or {}
    letter = personal.get("hirehi_letter")
    return letter.strip() if isinstance(letter, str) else ""


def extract(card_url: str, letter: str | None = None) -> dict:
    """hh_id из карточки hirehi; JSON-совместимый статус-словарь.

    letter=None → письмо из personal-конфига; "" → модалку не заполняем.
    Статусы: ok / no_apply_button / no_goto_button / no_hh_tab.
    """
    from playwright.sync_api import sync_playwright
    if letter is None:
        letter = _letter_from_config()
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE), headless=True,
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 Chrome/130.0.0.0", locale="ru-RU")
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        # прокладка для антибота
        pg.goto("https://hirehi.ru/vacancies/frontend",
                wait_until="domcontentloaded", timeout=40000)
        pg.wait_for_timeout(3000)

        pg.goto(card_url, wait_until="domcontentloaded", timeout=30000)
        pg.wait_for_timeout(4000)
        pg.evaluate("window.scrollTo(0, 2500)")
        pg.wait_for_timeout(2000)

        # кнопка: a[data-apply-link] видимая (две в DOM — desktop/mobile!)
        clicked = pg.evaluate("""() => {
            const btns = [...document.querySelectorAll(
                'a[data-apply-link], a.sidebar-apply-btn')].filter(
                b => b.offsetParent !== null);
            if (btns.length) { btns[0].click(); return 1; }
            return 0;
        }""")
        if not clicked:
            ctx.close()
            return {"status": "no_apply_button"}
        pg.wait_for_timeout(6000)  # модалка анимируется

        # письмо в модалке (может не быть); текст — из конфига, не вшит
        if letter:
            pg.evaluate("""letter => {
                const ta = document.querySelector('textarea');
                if (ta && !ta.value.trim()) {
                    ta.value = letter;
                    ta.dispatchEvent(new Event('input', {bubbles: true}));
                }
            }""", letter)
        pg.wait_for_timeout(800)

        # «Перейти к отклику» — ЛОКАТОРНЫЙ клик (JS не открывает вкладку!)
        try:
            pg.get_by_text("Перейти к отклику").last.click(timeout=6000)
        except Exception:
            # fallback: кнопка btn-primary в модалке
            try:
                pg.locator("button.btn-primary").last.click(timeout=4000)
            except Exception:
                ctx.close()
                return {"status": "no_goto_button"}

        # поллинг вкладок на hh-ссылку (до 15с; about:blank сначала)
        for _ in range(15):
            time.sleep(1)
            for p in ctx.pages:
                m = re.search(r"hh\.ru/vacancy/(\d+)", p.url or "")
                if m:
                    hh_id = m.group(1)
                    # классификация: hh или внешний ATS
                    ctx.close()
                    return {"status": "ok", "hh_id": hh_id,
                            "url": f"https://tyumen.hh.ru/vacancy/{hh_id}"}
        ctx.close()
        return {"status": "no_hh_tab"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Извлечь hh_id из карточки hirehi (порт hirehi_worker.py)")
    ap.add_argument("url", help="URL карточки вакансии на hirehi.ru")
    args = ap.parse_args(argv)
    r = extract(args.url)
    print(json.dumps(r, ensure_ascii=False))
    if r.get("hh_id"):
        print(f"HH_ID={r['hh_id']}")
    return 0


if __name__ == "__main__":
    if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")  # консоль Windows (cp1251)
    sys.exit(main())
