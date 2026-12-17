# -*- coding: utf-8 -*-
"""watchdog_shift.py — вечный страж конвейера (директива 15.12:
«работает всегда, пока работает остальное»).

Раз в 20 минут: дайджест логов (logcheck) + живость демона и API +
счётчик откликов за день. Всё пишется в data/logs/watchdog.log.
Ошибки уровня error и падения сервисов поднимают самому себе:
демон мёртв → supervisor поднимет на своём тике (5 минут), страж
лишь фиксирует; НОВЫЕ ошибки в логе → alert-строка в журнал для
разбора при следующем сеансе.

Запуск: pythonw core/watchdog_shift.py   (без окна, вечно)
Остановка: удалить data/logs/.watchdog-stop или taskkill по имени
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from core import oplog  # noqa: E402

LOG = BASE / "data" / "logs" / "watchdog.log"
STOP = BASE / "data" / "logs" / ".watchdog-stop"
EV = BASE / "data" / "events.jsonl"


def wlog(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def applies_today() -> int:
    today = time.strftime("%Y-%m-%d")
    n = 0
    try:
        for l in EV.read_text(encoding="utf-8").splitlines():
            if '"event": "applied"' in l and f'"{today}' in l:
                n += 1
    except OSError:
        pass
    return n


def main() -> int:
    wlog("страж смены встал на пост (вечно, шаг 20 минут)")
    last_applies = applies_today()
    while not STOP.exists():
        time.sleep(1200)
        try:
            # 1) дайджест логов: новые error?
            r = subprocess.run(
                [sys.executable, "-X", "utf8",
                 str(BASE / "core" / "logcheck.py")],
                capture_output=True, text=True, timeout=120)
            errors = r.returncode != 0
            # 2) живость демона
            from core.procutil import pid_alive
            try:
                import json
                st = json.loads((BASE / "data" / "conveyor-state.json")
                                .read_text(encoding="utf-8"))
                daemon = bool(st.get("running")) \
                    and pid_alive(st.get("pid"))
            except (OSError, ValueError):
                daemon = False
            # 3) отклики за день
            n = applies_today()
            grew = n > last_applies
            last_applies = n
            wlog(f"демон={'жив' if daemon else 'МЁРТВ'} | "
                 f"откликов сегодня={n}"
                 f"{' (+новые!)' if grew else ''} | "
                 f"лог={'ERROR' if errors else 'чисто'}")
            if errors:
                for l in (r.stdout or '').splitlines()[:8]:
                    wlog(f"  {l}")
            if not daemon:
                # супервизор поднимет на своём тике (≤5 минут);
                # страж фиксирует и ждёт следующего круга
                wlog("  демон мёртв — супервизор поднимет ≤5 минут; "
                     "если два круга подряд мёртв, см. supervisor.log")
        except Exception as e:
            wlog(f"круг стража упал: {type(e).__name__}: {e}")
    STOP.unlink(missing_ok=True)
    wlog("страж снят флагом остановки")
    return 0


if __name__ == "__main__":
    sys.exit(main())
