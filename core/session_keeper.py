# -*- coding: utf-8 -*-
"""session_keeper.py — проверка и автологин сессий бордов (директива
05.12: «он должен сам проверять и заходить»).

Креды — в config/secrets.yml (hh_login/hh_password; вписываются в
профиле на сайте, хранятся вне git). Сессия hh живёт в профиле
browser-profile-hh; hh роняет её при скачках指纹/ TTL — волны тогда
молча гоняли not_applied (боевой урок 05.12, сожгло день).

Поток: check_hh() (маркеры «Войти» — и кнопка, и ссылка, редизайн
12.25) → мертва и есть креды → login_hh() (одношаговая и двухшаговая
форма hh) → проверка снова → state в data/session-state.json.
Капча/2FA на входе → waiting_human: один ручной вход решает надолго.

Запуск: python core/session_keeper.py            # проверить и войти
        python core/session_keeper.py --check   # только проверить
Демон зовёт перед волнами (шаг 0/8).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

STATE = BASE / "data" / "session-state.json"

# «Войти» бывает кнопкой И ссылкой (боевой урок: гарды по button
# ослепли после редизайна hh 12.25)
JS_LOGIN_VISIBLE = """() => [...document.querySelectorAll(
        'button, header a, a[data-qa="login"]')]
    .some(el => ((el.innerText||'').trim()==='Войти'
              || (el.getAttribute('href')||'').includes('login'))
         && el.offsetParent!==null)"""


def creds() -> tuple[str, str]:
    import yaml
    try:
        d = yaml.safe_load((BASE / "config" / "secrets.yml")
                           .read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        return "", ""
    return str(d.get("hh_login") or ""), str(d.get("hh_password") or "")


def write_state(**kw) -> None:
    st = {}
    if STATE.exists():
        try:
            st.update(json.loads(STATE.read_text(encoding="utf-8")))
        except ValueError:
            pass
    st.update(kw)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n",
                     encoding="utf-8")


def check_hh(pg) -> bool:
    """Жива ли сессия hh. ПОЗИТИВНАЯ проба: applicant-меню есть =
    жива (ложные «Войти» в href гнали relogin в живую сессию —
    no_form-фейлы весь вечер 13.12)."""
    pg.goto("https://hh.ru/", wait_until="domcontentloaded", timeout=30000)
    pg.wait_for_timeout(3000)
    try:
        probe = pg.evaluate("""() => {
          const app = document.querySelector(
            'a[href*="/applicant/negotiations"], ' +
            'a[href*="/applicant/resumes"], ' +
            '[data-qa="mainmenu_applicant"]');
          if (app && app.offsetParent !== null) return 'alive';
          const enter = [...document.querySelectorAll('button, a')]
            .some(e => (e.textContent || '').trim() === 'Войти'
                   && e.offsetParent !== null);
          return enter ? 'dead' : 'unknown';
        }""")
        if probe == "unknown":  # не догрузился — переждать и повторить
            pg.wait_for_timeout(4000)
            probe = pg.evaluate("""() => {
              const app = document.querySelector(
                'a[href*="/applicant/negotiations"], ' +
                'a[href*="/applicant/resumes"], ' +
                '[data-qa="mainmenu_applicant"]');
              return app && app.offsetParent !== null ? 'alive'
                : 'unknown';
            }""")
        return probe == "alive"
    except Exception:
        return False  # зонд упал — считаем мёртвой (безопаснее)


def _fill_login_step(pg) -> bool:
    """Заполнить поле email/телефона, каким бы ни был его селектор
    (data-qa живёт своей жизнью между редизайнами hh)."""
    for sel in ('input[data-qa="account-signup-email"]',
                'input[name="login"]',
                'input[placeholder*="Email"]',
                'input[placeholder*="email"]',
                'input[placeholder*="телефон"]'):
        loc = pg.locator(sel)
        if loc.count() and loc.first.is_visible():
            return True
    return False


def login_hh(pg, login: str, password: str) -> str:
    """Вход по кредам → 'ok' | 'captcha' | 'bad_creds' | 'no_form'.

    Редизайн hh 12.25: перед формой — экран выбора типа аккаунта
    («Я ищу работу» / «Я ищу сотрудников») с кнопкой «Войти».
    """
    pg.goto("https://hh.ru/account/login",
            wait_until="domcontentloaded", timeout=30000)
    pg.wait_for_timeout(2500)

    # шаг 0: экран типа аккаунта → карточка «Я ищу работу» + «Войти»
    # (клик по КАРТОЧКЕ — radio-input спрятан, его клик тихо никуда
    # не ведёт; боевой скрин 05.12 это поймал)
    if pg.locator('input[name="account-type"]').count():
        try:
            pg.get_by_text("Я ищу работу", exact=False).first.click(
                timeout=4000)
            pg.wait_for_timeout(800)
        except Exception as e:
            print(f"тип-карточка: клик не прошёл ({str(e)[:60]})")
        try:
            pg.locator('button[data-qa="submit-button"]').first.click(
                timeout=4000)
        except Exception as e:
            print(f"«Войти» на тип-экране: ({str(e)[:60]})")
        # форма может приехать навигацией — поллим до 12 с
        try:
            pg.wait_for_selector(
                'input[name="login"], input[data-qa="account-signup'
                '-email"], input[placeholder*="mail"], '
                'input[placeholder*="телефон"]', timeout=12000)
        except Exception:
            pass

    if not _fill_login_step(pg):
        return "no_form"
    for sel in ('input[data-qa="account-signup-email"]',
                'input[name="login"]',
                'input[placeholder*="Email"]',
                'input[placeholder*="email"]',
                'input[placeholder*="телефон"]'):
        loc = pg.locator(sel)
        if loc.count() and loc.first.is_visible():
            loc.first.fill(login)
            break
    pg.wait_for_timeout(400)

    def _submit():
        pg.locator('button[data-qa="account-signup-submit"], '
                   'button[data-qa="submit-button"], '
                   'button[type="submit"]').first.click()
        pg.wait_for_timeout(4000)

    pwd = pg.locator('input[data-qa="account-signup-password"], '
                     'input[type="password"]')
    if pwd.count() and pwd.first.is_visible():
        pwd.first.fill(password)
    _submit()
    # двухшаговая: поле пароля появилось после email-шага
    pwd = pg.locator('input[data-qa="account-signup-password"], '
                     'input[type="password"]')
    if pwd.count() and pwd.first.is_visible():
        pwd.first.fill(password)
        _submit()

    if pg.locator('iframe[src*="captcha"], img[src*="captcha"], '
                  '[class*="captcha"]').count():
        return "captcha"
    return "ok" if not pg.evaluate(JS_LOGIN_VISIBLE) else "bad_creds"


def run(check_only: bool = False) -> dict:
    from engine.core.bootstrap import PROFILE_HH, SCREENSHOTS
    from engine.core.locks import ProfileLock
    from playwright.sync_api import sync_playwright
    login, password = creds()
    # лок-дисциплина: шаг чатов/волна могут держать профиль — ждать,
    # а не падать (6 ночных падений шага «0/8 сессии» 14.12)
    gate = ProfileLock(PROFILE_HH, "chat")
    waited = 0
    while not gate.acquire():
        if waited >= 120:
            return {"hh": {"ok": None,
                           "note": "профиль занят — проверка отложена"}}
        time.sleep(5)
        waited += 5
    out = {"hh": {"checked": time.strftime("%Y-%m-%d %H:%M:%S")}}
    try:
        with sync_playwright() as pw:
            PROFILE_HH.mkdir(parents=True, exist_ok=True)
            ctx = pw.chromium.launch_persistent_context(
                str(PROFILE_HH), headless=True, locale="ru-RU",
                viewport={"width": 1280, "height": 900})
            try:
                pg = ctx.pages[0] if ctx.pages else ctx.new_page()
                alive = check_hh(pg)
                if alive:
                    out["hh"] = {"ok": True, **out["hh"]}
                    print("hh: сессия жива")
                    from core import oplog
                    oplog.log("session-alive")
                elif check_only or not (login and password):
                    out["hh"] = {"ok": False, **out["hh"],
                                 "note": "нет кредов hh_login/hh_password"
                                 if not (login and password) else "мертва"}
                    print("hh: сессия мертва" + ("" if (login and password)
                                                 else " (креды не заданы)"))
                else:
                    print("hh: сессия мертва — вхожу по кредам…")
                    res = login_hh(pg, login, password)
                    if res == "ok":
                        out["hh"] = {"ok": True, **out["hh"], "relogin": True}
                        print("hh: вход выполнен ✓")
                        from core import oplog
                        oplog.log("relogin-ok")
                    else:
                        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
                        pg.screenshot(path=str(SCREENSHOTS / "hh_login_fail.png"))
                        out["hh"] = {"ok": False, **out["hh"], "note": res}
                        print(f"hh: вход не вышел ({res}) — скрин "
                              "output/screenshots/hh_login_fail.png")
                        from core import oplog
                        oplog.error("relogin-fail", reason=res)
            finally:
                ctx.close()
    finally:
        gate.release()
    write_state(**out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="сессии бордов: проверить и войти по кредам")
    ap.add_argument("--check", action="store_true",
                    help="только проверить, без автологина")
    a = ap.parse_args()
    print(json.dumps(run(check_only=a.check), ensure_ascii=False))
