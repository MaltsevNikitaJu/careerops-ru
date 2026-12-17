# -*- coding: utf-8 -*-
"""tg_notify.py — Telegram-уведомления конвейера (rm-tg-notify, 05.12).

Лечение «я захожу на сайты и проверяю»: пусть система сама говорит,
что произошло — отклик ушёл, капча ждёт, работодатель ответил.

Конфиг (config/secrets.yml, оба ключа опциональны — нет любого →
тихий пропуск, демон не зависит от телеграма):
  tg_bot_token: "<токен от @BotFather>"
  tg_chat_id:   "<твой id от @userinfobot>"

Дисциплина: уведомление НИКОГДА не роняет такт — любые ошибки сети
печатаются в stderr и глотаются; send() возвращает bool. Тексты —
списками, без спама: одна волна = одно сообщение.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

LAST_STATE = BASE / "data" / "tg-last.json"  # снимок для диффов ответов


def _cfg() -> tuple[str, str]:
    import yaml
    try:
        d = yaml.safe_load(
            (BASE / "config" / "secrets.yml").read_text(encoding="utf-8")) \
            or {}
    except FileNotFoundError:
        return "", ""
    return str(d.get("tg_bot_token") or ""), str(d.get("tg_chat_id") or "")


def send(text: str) -> bool:
    """Одно сообщение в чат; False = не настроено/не ушло (тихо)."""
    token, chat = _cfg()
    if not token or not chat:
        return False
    try:
        import requests
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text[:4000]},
            timeout=10)
        return r.status_code == 200
    except Exception as e:  # сеть/таймаут — не повод ронять такт
        print(f"tg: не ушло ({str(e)[:80]})", file=sys.stderr)
        return False


def fmt_applies(rows: list[dict]) -> str:
    """Волна → одно сообщение: «Конвейер: +2 отклика» + список."""
    if not rows:
        return ""
    n = len(rows)
    word = "отклик" if n == 1 else "отклика" if n < 5 else "откликов"
    lines = [f"🚀 Конвейер: +{n} {word}"]
    for r in rows[:8]:
        title = (r.get("title") or "?").strip()[:60]
        board = r.get("platform") or "?"
        lines.append(f"• {title} ({board})")
    if n > 8:
        lines.append(f"… и ещё {n - 8}")
    return "\n".join(lines)


def fmt_captcha(fresh: int) -> str:
    if fresh <= 0:
        return ""
    word = "капча" if fresh == 1 else "капчи" if fresh < 5 else "капч"
    return (f"⏳ Ждут тебя: {fresh} {word} — открой hh и реши "
            f"(монитор → «Ждут тебя»)")


def diff_replies(negotiations: list[dict]) -> list[dict]:
    """Новые/изменившиеся переговоры с прошлого снимка (по ключу
    вакансия+компания): статус сменился или строка новая."""
    key = lambda n: (n.get("vacancy_title") or "", n.get("company") or "")  # noqa: E731
    prev = {}
    if LAST_STATE.exists():
        try:
            prev = {tuple(str(k).split("|", 1)): v for k, v in json.loads(
                LAST_STATE.read_text(encoding="utf-8")).items()}
        except ValueError:
            prev = {}
    cur = {}
    fresh = []
    for n in negotiations:
        k = key(n)
        st = n.get("status") or ""
        cur[k] = st
        if k in prev and prev[k] != st:
            fresh.append(n)
        elif k not in prev and st and st != "unknown":
            fresh.append(n)
    LAST_STATE.parent.mkdir(parents=True, exist_ok=True)
    LAST_STATE.write_text(
        json.dumps({"|".join(k): v for k, v in cur.items()},
                   ensure_ascii=False, indent=1),
        encoding="utf-8")
    return fresh


NEG_RU = {"interview": "собеседование", "responded": "ответ",
          "offer": "оффер", "rejected": "отказ",
          "discarded": "списан"}


def fmt_replies(rows: list[dict]) -> str:
    if not rows:
        return ""
    lines = [f"💬 Работодатели отозвались: {len(rows)}"]
    for r in rows[:8]:
        st = NEG_RU.get(r.get("status")) or r.get("status_tag_text") or "?"
        lines.append(f"• {(r.get('vacancy_title') or '?')[:50]} — {st}"
                     f" ({(r.get('company') or '?')[:25]})")
    if len(rows) > 8:
        lines.append(f"… и ещё {len(rows) - 8}")
    return "\n".join(lines)


def notify_all(applies: list[dict] | None = None,
               captcha_fresh: int = 0,
               negotiations: list[dict] | None = None) -> None:
    """Сводный прогон после такта демона: отклики → капчи → ответы.
    Каждое уведомление — отдельное сообщение, ошибки тихи."""
    msgs = []
    if applies:
        m = fmt_applies(applies)
        if m:
            msgs.append(m)
    m = fmt_captcha(captcha_fresh)
    if m:
        msgs.append(m)
    if negotiations:
        m = fmt_replies(diff_replies(negotiations))
        if m:
            msgs.append(m)
    for m in msgs:
        send(m)


if __name__ == "__main__":
    # selftest без сети: форматтеры; send — только с --live
    import argparse
    ap = argparse.ArgumentParser(description="TG-уведомления конвейера")
    ap.add_argument("--live", action="store_true",
                    help="тестовая отправка (нужен токен в secrets.yml)")
    a = ap.parse_args()
    print(fmt_applies([{"title": "Frontend Vue", "platform": "hh"}]))
    print(fmt_captcha(3))
    print(fmt_replies([{"vacancy_title": "Dev", "company": "Corp",
                        "status": "interview"}]))
    ok, chat = _cfg()
    print("токен настроен:", bool(ok and chat))
    if a.live:
        print("ушло:", send("careerops: тест уведомлений ✅"))
