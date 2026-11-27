# -*- coding: utf-8 -*-
"""chat_adapter.py — сбор ответов работодателей hh в reply-candidates.json.

Порт read_chats.py + check_negotiations.py старого ассистента: текст
negotiations (список откликов) + чаты (вход через сайдбар/иконку,
cookie-баннеры «Принять/Согласен/Хорошо/Понятно/Ок») → парсинг
«компания/роль/последнее сообщение/дата» → ДОПИСЫВАЕТ (не перезаписывает)
список в data/reply-candidates.json — paste-формат этапа 5, объекты
{company, role, text, date}; скрины-доказательства → output/screenshots/.

Лок-дисциплина (урок 06.11: второй chromium на persistent-профиле убивает
сессию): перед браузером берём на profiles/browser-profile-hh ДВА лока —
«wave» и «chat». Живой .lock-wave → «профиль занят волной» и exit 9 БЕЗ
запуска браузера; .lock-wave держим весь сеанс, чтобы волна не стартовала
поверх чатов (взаимное исключение, а не только проверка на старте).
playwright импортируется лениво внутри run(): модуль импортируется и
печатает --help даже на чистом клоне без playwright.

Запуск: python core/chat_adapter.py [--visible]   (по умолчанию headless)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from engine.core.bootstrap import PROFILE_HH, ROOT, SCREENSHOTS
from engine.core.locks import ProfileLock

CANDIDATES = ROOT / "data" / "reply-candidates.json"

COOKIE_BUTTONS = ("Принять", "Согласен", "Хорошо", "Понятно", "Ок")

# Строка-дата в списках hh: «15:25» (сегодня), «5 ноя», «05.11», «05.11.2026»
_DATE_PATTERNS = (
    re.compile(r"^\d{1,2}:\d{2}$"),
    re.compile(r"^\d{1,2}\s+[а-яё]+$"),
    re.compile(r"^\d{1,2}\.\d{2}(?:\.\d{2,4})?$"),
)


def _is_date_line(s: str) -> bool:
    return any(p.match(s) for p in _DATE_PATTERNS)


def _parse_chats(text: str) -> list:
    """Текст списка (negotiations/чаты) → [{company, role, text, date}].

    Эвристика под структуру строк hh: блок «роль / компания / последнее
    сообщение» заканчивается строкой-датой. У чатов блока из двух строк
    (заголовок чата + сообщение) заголовок идёт в company — по нему
    матчится трекер (match_tracker). Точная разметка проверяется живым
    прогоном и скринами, не тестами.
    """
    out, buf, seen = [], [], set()
    for raw in (text or "").splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if _is_date_line(ln) and len(buf) >= 2:
            if len(buf) >= 3:
                role, company, msg = buf[-3], buf[-2], buf[-1]
            else:
                role, company, msg = "", buf[-2], buf[-1]
            key = (company, role, msg)
            if key not in seen and len(msg) > 1:
                seen.add(key)
                out.append({"company": company, "role": role,
                            "text": msg, "date": ln})
            buf = []
        else:
            buf.append(ln)
    return out


def append_candidates(items: list, path: Path = None) -> int:
    """ДОПИСЫВАТЬ в reply-candidates.json (существующий список не трогаем)."""
    p = path or CANDIDATES
    data = []
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            data = []
    if not isinstance(data, list):
        data = []
    data.extend(items)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                 encoding="utf-8")
    return len(items)


def _read_negotiations(page) -> str:
    """Порт check_negotiations: список откликов — только текст и скрин."""
    page.goto("https://hh.ru/applicant/negotiations",
              wait_until="domcontentloaded")
    page.wait_for_timeout(7000)
    print("negotiations URL:", page.url)
    txt = page.locator("body").inner_text()
    print(txt[:1500])
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SCREENSHOTS / "negotiations_list.png"))
    print("скрин: output/screenshots/negotiations_list.png")
    return txt


def _dismiss_cookies(page) -> None:
    """Cookie-баннеры hh (порт read_chats): клики по известным кнопкам."""
    for t in COOKIE_BUTTONS:
        try:
            loc = page.get_by_role("button", name=t).first
            if loc.count() and loc.is_visible():
                loc.click()
                page.wait_for_timeout(1200)
        except Exception:
            pass


def _read_chats(page) -> str:
    """Порт read_chats: вход в чаты через сайдбар/иконку → текст фрейма."""
    page.goto("https://tyumen.hh.ru/", wait_until="domcontentloaded")
    page.wait_for_timeout(5000)
    _dismiss_cookies(page)
    chats_link = page.locator(
        'a:has-text("Чаты"), [data-qa*="chat"]:has-text("Чаты")').first
    if chats_link.count() and chats_link.is_visible():
        chats_link.click()
        print("кликнул «Чаты» в сайдбаре")
    else:
        icon = page.locator(
            '[data-qa="chatik-activator-navi-item"], '
            '[data-qa="chatikActivator-button"]').first
        if icon.count() and icon.is_visible():
            icon.click()
            print("кликнул иконку чата")
        else:
            print("не нашёл вход в чаты — скрин")
            SCREENSHOTS.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(SCREENSHOTS / "chats_noentry.png"))
            sys.exit(1)
    page.wait_for_timeout(6000)
    print("чаты URL:", page.url)
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SCREENSHOTS / "chats_list.png"))
    chat_fr = next((f for f in page.frames if "chatik.hh.ru" in f.url), None)
    target = chat_fr if chat_fr else page
    txt = target.locator("body").inner_text()
    print("=== ЧАТЫ (текст, начало) ===")
    print(txt[:1500])
    return txt


def run(headless: bool = True) -> Path:
    """Собрать negotiations+чаты → дописать reply-candidates.json.

    При живом локе волны печатает «профиль занят волной» и выходит
    кодом 9, НЕ запуская браузер. Возвращает путь к json-файлу.
    """
    PROFILE_HH.mkdir(parents=True, exist_ok=True)
    wave_lock = ProfileLock(PROFILE_HH, "wave")
    if not wave_lock.acquire():
        print("профиль занят волной, попробуй после")
        sys.exit(9)
    lock = ProfileLock(PROFILE_HH, "chat")
    if not lock.acquire():
        wave_lock.release()
        print("профиль занят другим сборщиком чатов, попробуй после")
        sys.exit(9)
    try:
        from playwright.sync_api import sync_playwright  # лениво
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                str(PROFILE_HH), headless=headless,
                viewport={"width": 1280, "height": 900}, locale="ru-RU")
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                neg = _read_negotiations(page)
                chats = _read_chats(page)
            finally:
                ctx.close()
    finally:
        lock.release()
        wave_lock.release()
    seen, uniq = set(), []
    for it in _parse_chats(neg) + _parse_chats(chats):
        key = (it["company"], it["role"], it["text"])
        if key not in seen:
            seen.add(key)
            uniq.append(it)
    append_candidates(uniq)
    print(f"кандидатов дописано: {len(uniq)} -> {CANDIDATES}")
    return CANDIDATES


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Сбор ответов hh (negotiations + чаты) "
                    "в data/reply-candidates.json")
    ap.add_argument("--visible", action="store_true",
                    help="браузер с окном (по умолчанию headless)")
    a = ap.parse_args()
    print(run(headless=not a.visible))
