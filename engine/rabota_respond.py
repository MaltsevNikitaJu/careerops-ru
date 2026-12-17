# -*- coding: utf-8 -*-
"""rabota_respond.py — отклик на вакансию rabota.ru по vid (порт wave-механики).

    python engine/rabota_respond.py <vid> [--title "<титул>"] [--dry]

Из старого rabota_worker.py перенесён ТОЛЬКО отклик: сессия-проверка
(me.json, 401 → login_dead), create.json — авторизация куками браузерного
профиля (credentials: same-origin, заголовки поиска здесь не нужны —
поиск остался в providers/rabota.py), 429 → бэкофф 10-30с и один ретрай.

JSON-итог — на stdout (для вызывающего конвейера), прогресс-лог — на stderr.
Exit-коды: 0 applied · 6 already · 3 login_dead · 1 not_applied ·
8 нет личного конфига/resume_id · 9 профиль занят другим процессом.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")

# Прямой запуск `python engine/rabota_respond.py` кладёт в sys.path каталог
# engine/, а не корень репо — без этого пакета engine не видно.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.core.bootstrap import (EVENTS_PATH, PROFILE_RABOTA, ROOT,
                                   load_engine_config, personal_missing)
from engine.core.events import Events
from engine.core.locks import ProfileLock

JS_FETCH = """async ([url, body]) => {
    const r = await fetch(url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        credentials: 'same-origin',
        body: JSON.stringify(body)
    });
    let data = null;
    try { data = await r.json(); } catch (e) {}
    return {status: r.status, data};
}"""

# request_id из старого воркера: время старта по модулю 10^9
RID = int(time.time()) % 10 ** 9

EXIT_APPLIED = 0
EXIT_NOT_APPLIED = 1
EXIT_LOGIN_DEAD = 3
EXIT_ALREADY = 6
EXIT_PERSONAL = 8


def classify(http_status: int, error_code: str | None) -> str:
    """Вердикт отклика по HTTP-статусу и коду ошибки API. Чистая функция:
    200 → applied, 401 → login_dead, 429 → rate_limited,
    RESPONSE_ALREADY_SENT → already, VACANCY_NOT_FOUND → not_found,
    прочее → unknown."""
    if http_status == 200:
        return "applied"
    if http_status == 401:
        return "login_dead"
    if http_status == 429:
        return "rate_limited"
    if error_code == "RESPONSE_ALREADY_SENT":
        return "already"
    if error_code == "VACANCY_NOT_FOUND":
        return "not_found"
    return "unknown"


def _log(msg: str):
    """Прогресс-лог — только в stderr (stdout занят JSON-итогом)."""
    print(msg, file=sys.stderr, flush=True)


def _emit(vid, outcome: str, code: int, **kw) -> int:
    """JSON-итог на stdout и exit-код для вызывающего."""
    out = {"platform": "rabota", "vid": vid, "outcome": outcome, "exit": code}
    out.update(kw)
    print(json.dumps(out, ensure_ascii=False), flush=True)
    return code


def _api(pg, path: str, req: dict) -> dict:
    """POST к api-web через контекст страницы (cookie-авторизация профиля)."""
    return pg.evaluate(JS_FETCH,
                       [f"https://www.rabota.ru{path}",
                        {"request": req, "request_id": RID}])


def _err_code(r: dict) -> str | None:
    """Код первой ошибки API из ответа (если есть)."""
    errs = (r.get("data") or {}).get("errors")
    return (errs or [{}])[0].get("code")


def _resume_id(cfg: dict) -> str | None:
    """ID резюме rabota: сначала cfg (когда bootstrap начнёт подмешивать
    rabota_resume_id), иначе candidate из config/profile.yml."""
    rid = cfg.get("rabota_resume_id")
    if rid:
        return str(rid)
    import yaml
    f = ROOT / "config" / "profile.yml"
    if not f.exists():
        return None
    try:
        cand = (yaml.safe_load(f.read_text(encoding="utf-8"))
                or {}).get("candidate") or {}
    except Exception:
        return None
    rid = cand.get("rabota_resume_id")
    return str(rid) if rid else None


def _finish(ev: Events, vid, status, code, r: dict,
            title: str | None = None) -> int:
    """Итог: событие в журнал + JSON + exit-код.

    title (флаг --title от волны, фикс A-4) пишется в события
    applied/already — как в оригинале rabota_worker.py:168,173: журнал
    единственный источник истины, витрине нужны названия вакансий
    (воркер сам титул не знает — vid без контекста).
    """
    outcome = classify(status, code)
    kw = {"title": title} if title else {}
    if outcome == "applied":
        rid_new = ((r.get("data") or {}).get("response") or {}).get(
            "response_id")
        ev.append("rabota", vid, "applied", status="applied",
                  response_id=rid_new, **kw)
        return _emit(vid, "applied", EXIT_APPLIED, response_id=rid_new)
    if outcome == "already":
        # дубль = задача решена (как в старом воркере: applied + how)
        ev.append("rabota", vid, "applied", status="applied", how="already",
                  **kw)
        return _emit(vid, "already", EXIT_ALREADY)
    if outcome == "not_found":
        ev.append("rabota", vid, "skipped", status="skipped",
                  reason="not_found")
        return _emit(vid, "not_found", EXIT_NOT_APPLIED)
    if outcome == "login_dead":
        ev.append("rabota", vid, "login_dead", status="login_dead")
        return _emit(vid, "login_dead", EXIT_LOGIN_DEAD)
    if outcome == "rate_limited":
        ev.append("rabota", vid, "failed", status="not_applied",
                  reason="rate_limited_after_retry", http=status)
        return _emit(vid, "rate_limited", EXIT_NOT_APPLIED)
    ev.append("rabota", vid, "failed", status="not_applied",
              reason=f"http_{status}", error_code=code)
    return _emit(vid, "unknown", EXIT_NOT_APPLIED)


def _respond(vid: int, resume_id: str, dry: bool = False,
             title: str | None = None) -> int:
    """Один отклик: сессия → create.json → журнал. Вызывается под локом."""
    from playwright.sync_api import sync_playwright

    ev = Events(EVENTS_PATH)
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE_RABOTA), headless=True,
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 Chrome/130.0.0.0", locale="ru-RU")
        try:
            pg = ctx.pages[0] if ctx.pages else ctx.new_page()
            pg.goto("https://www.rabota.ru/", wait_until="domcontentloaded",
                    timeout=40000)
            pg.wait_for_timeout(4000)

            # 1) сессия: мёртвая = окно для ручного логина, не откликаем
            me = _api(pg, "/api-web/v5/me.json", {})
            if me.get("status") == 401:
                ev.append("rabota", vid, "login_dead", status="login_dead",
                          stage="session_check")
                return _emit(vid, "login_dead", EXIT_LOGIN_DEAD)
            _log("сессия жива")

            if dry:
                ev.append("rabota", vid, "note", status="dry_ok",
                          comment="dry: create.json не выполнялся")
                return _emit(vid, "dry_ok", EXIT_APPLIED, dry=True)

            # 2) отклик (cookie-авторизация профиля, без заголовков поиска)
            payload = {"vacancy_id": vid, "resume_id": int(resume_id),
                       "need_create_response": True}
            r = _api(pg, "/api-web/v5/me/response/create.json", payload)
            status, code = r.get("status"), _err_code(r)

            # 3) 429 → бэкофф 10-30с и ровно один ретрай
            if classify(status, code) == "rate_limited":
                back = random.randint(10, 30)
                _log(f"429 — бэкофф {back}с, один ретрай")
                time.sleep(back)
                r = _api(pg, "/api-web/v5/me/response/create.json", payload)
                status, code = r.get("status"), _err_code(r)

            return _finish(ev, vid, status, code, r, title=title)
        finally:
            ctx.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Отклик на вакансию rabota.ru по vid "
                    "(cookie-авторизация браузерного профиля)")
    ap.add_argument("vid", type=int, help="ID вакансии rabota (число)")
    ap.add_argument("--title", default=None,
                    help="титул вакансии — в события applied/already "
                         "(передаёт волна; сам воркер знает только vid)")
    ap.add_argument("--dry", action="store_true",
                    help="проверить сессию, не отправляя отклик")
    args = ap.parse_args(argv)

    missing = personal_missing()
    if missing:
        _log(f"личный конфиг не заполнен: {', '.join(missing)}")
        _log("заполни config из examples/engine-personal.yml "
             "(и config/profile.yml)")
        return EXIT_PERSONAL

    rid = _resume_id(load_engine_config())
    if not rid:
        _log("нет rabota_resume_id — добавь ключ в config/profile.yml "
             "(блок candidate)")
        return EXIT_PERSONAL

    # один профиль = один процесс (правило №6): второй старт = отказ
    PROFILE_RABOTA.mkdir(parents=True, exist_ok=True)
    with ProfileLock(PROFILE_RABOTA):
        try:
            return _respond(args.vid, rid, dry=args.dry, title=args.title)
        except SystemExit:
            raise
        except Exception as e:  # крах ≠ not_applied: оркестратор обязан видеть
            _log(f"воркер упал: {type(e).__name__}: {e}")
            return _emit(args.vid, "unknown", EXIT_NOT_APPLIED,
                         crash=type(e).__name__)


if __name__ == "__main__":
    sys.exit(main())
