# -*- coding: utf-8 -*-
"""browser.py — общий Playwright-хелпер для браузерных провайдеров.

Профиль сканирования — ROOT/profiles/scan: копия scan-профиля из старой
папки job-hunt (развёрнута вручную, profiles/ вне git; на чистом клоне
Playwright создаст свежий). Сканирование — только чтение.
"""
from __future__ import annotations

from pathlib import Path

BASE = Path(__file__).parent.parent
PROFILE = BASE / "profiles" / "scan"


def render(url: str, wait_ms: int = 4000, timeout: int = 40000) -> str:
    """Открыть страницу в headless-Chromium, вернуть HTML."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE), headless=True,
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "Chrome/130.0.0.0", locale="ru-RU")
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=timeout)
            pg.wait_for_timeout(wait_ms)
            return pg.content()
        finally:
            ctx.close()
