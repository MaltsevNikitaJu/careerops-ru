# -*- coding: utf-8 -*-
"""oplog.py — единый журнал операций конвейера (директива 13.12:
«логи на всё, что происходит» — разработка, без коммитов).

Одна строка JSON на событие: data/logs/ops-ГГГГ-ММ-ДД.jsonl
(ротация по дням автоматически). Поля: ts, event, level, …контекст.
Ошибки — с трейсбеком (exc_info). Писатель никогда не бросает:
журнал не может уронить того, кого журналирует.

Уровни: info (норма) | warn (деградация: 404-борды, скипы) |
error (починить: исключения, login_dead, нулевые циклы).
Читатель — core/logcheck.py (дайджест для периодической проверки).
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parent.parent
LOGS = BASE / "data" / "logs"


def log(event: str, level: str = "info", **kw) -> None:
    rec = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"),
           "event": event, "level": level, **kw}
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        p = LOGS / f"ops-{time.strftime('%Y-%m-%d')}.jsonl"
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False,
                               default=str) + "\n")
    except OSError:
        pass  # журнал не роняет конвейер


def error(event: str, exc: Exception | None = None, **kw) -> None:
    if exc is not None:
        kw["error"] = f"{type(exc).__name__}: {exc}"[:200]
        kw["trace"] = traceback.format_exc(limit=4)[-400:]
    log(event, level="error", **kw)


def warn(event: str, **kw) -> None:
    log(event, level="warn", **kw)


if __name__ == "__main__":
    # selftest: python -m core.oplog
    log("selftest", note="проверка журнала")
    try:
        1 / 0
    except ZeroDivisionError as e:
        error("selftest-error", exc=e)
    p = LOGS / f"ops-{time.strftime('%Y-%m-%d')}.jsonl"
    tail = p.read_text(encoding="utf-8").splitlines()[-2:]
    for l in tail:
        print(l[:120])
