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
    """Жива ли сессия hh на текущей странице (главная уже открыта)."""
    pg.goto("https://hh.ru/", wait_until="domcontentloaded", timeout=30000)
    pg.wait_for_timeout(2500)
    try:
        return not pg.evaluate(JS_LOGIN_VISIBLE)
    except Exception:
        return False  # зонд упал — считаем мёртвой (безопаснее)


def login_hh(pg, login: str, password: str) -> str:
    """Вход по кредам → 'ok' | 'captcha' | 'bad_creds' | 'no_form'."""
    pg.goto("https://hh.ru/account/login",
            wait_until="domcontentloaded", timeout=30000)
    pg.wait_for_timeout(2500)
    email = pg.locator('input[data-qa="account-signup-email"], '
                       'input[name="login"]')
    if not email.count():
        return "no_form"
    email.first.fill(login)
    pg.wait_for_timeout(400)
    pwd = pg.locator('input[data-qa="account-signup-password"], '
                     'input[type="password"]')
    if pwd.count():                      # одношаговая форма
        pwd.first.fill(password)
    submit = pg.locator('button[data-qa="account-signup-submit"], '
                        'button[type="submit"]').first
    submit.click()
    pg.wait_for_timeout(4000)
    if pwd.count() == 0:                 # двухшаговая: пароль вторым шагом
        pwd = pg.locator('input[data-qa="account-signup-password"], '
                         'input[type="password"]')
        if pwd.count():
            pwd.first.fill(password)
            pg.locator('button[data-qa="account-signup-submit"], '
                       'button[type="submit"]').first.click()
            pg.wait_for_timeout(4000)
    # капча на входе?
    if pg.locator('iframe[src*="captcha"], img[src*="captcha"], '
                  '[class*="captcha"]').count():
        return "captcha"
    return "ok" if not pg.evaluate(JS_LOGIN_VISIBLE) else "bad_creds"


def run(check_only: bool = False) -> dict:
    from engine.core.bootstrap import PROFILE_HH, SCREENSHOTS
    from playwright.sync_api import sync_playwright
    login, password = creds()
    out = {"hh": {"checked": time.strftime("%Y-%m-%d %H:%M:%S")}}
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
                else:
                    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
                    pg.screenshot(path=str(SCREENSHOTS / "hh_login_fail.png"))
                    out["hh"] = {"ok": False, **out["hh"], "note": res}
                    print(f"hh: вход не вышел ({res}) — скрин "
                          "output/screenshots/hh_login_fail.png")
        finally:
            ctx.close()
    write_state(**out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="сессии бордов: проверить и войти по кредам")
    ap.add_argument("--check", action="store_true",
                    help="только проверить, без автологина")
    a = ap.parse_args()
    print(json.dumps(run(check_only=a.check), ensure_ascii=False))
