# -*- coding: utf-8 -*-
"""supervisor.py — системный супервизор: конвейер и API живут всегда.

Директива 13.12: «если держу рабочим неделю — неделю работает, а не
отработал волну и встал». Демон умирает с перезагрузкой машины/крахом
процесса; сторож внутри API помогал, только пока жив API. Этот
супервизор — наружное кольцо: его поднимает Планировщик Windows
(каждые 10 минут + при входе), он поднимает всё остальное.

Проверяет и (тихо) лечит:
  1. демон конвейера: state running + pid жив → иначе старт
     (core/conveyor_loop.py --waves hh:4,rabota:4)
  2. API: 127.0.0.1:8765 отвечает → иначе старт core/dashboard_api.py
Журнал: data/supervisor.log (append, по строке на действие).
Запуск: python core/supervisor.py   (идемпотентен, живёт секунды)
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
LOG = BASE / "data" / "supervisor.log"


def log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _pid_alive(pid) -> bool:
    try:
        from core.procutil import pid_alive
        return pid_alive(int(pid))
    except Exception:
        return False


def api_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 8765), timeout=2):
            return True
    except OSError:
        return False


def daemon_alive() -> bool:
    st = BASE / "data" / "conveyor-state.json"
    if not st.exists():
        return False
    try:
        d = json.loads(st.read_text(encoding="utf-8"))
    except ValueError:
        return False
    return bool(d.get("running")) and _pid_alive(d.get("pid"))


def start(cmd: list[str], out: str) -> None:
    o = BASE / out
    o.parent.mkdir(parents=True, exist_ok=True)
    with o.open("a", encoding="utf-8") as fh:
        subprocess.Popen(
            [sys.executable, "-X", "utf8", "-u"] + cmd,
            cwd=str(BASE), stdout=fh, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True)


def main() -> int:
    # стоп-флаг — единственный способ осознанной остановки: супервизор
    # уважает его и не воскрешает демона, пока флаг стоит
    stop = BASE / "data" / "conveyor-stop.flag"
    if not daemon_alive():
        if stop.exists():
            log("демон остановлен флагом — не поднимаю "
                "(снять: rm data/conveyor-stop.flag)")
        else:
            start(["core/conveyor_loop.py", "--waves", "hh:4,rabota:4"],
                  "data/conveyor-loop.log")
            log("демон поднят супервизором")
    if not api_up():
        start(["core/dashboard_api.py"], "data/_api-run.log")
        log("API поднят супервизором")
    # страж смены (вечный наблюдатель логов/демона): живёт пока
    # жив стек; директива 15.12 «работает всегда пока работает
    # остальное» — супервизор гарантирует и его
    try:
        import subprocess as _sp
        r = _sp.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process -Filter "
             "\"Name='pythonw.exe'\" | Where-Object "
             "{$_.CommandLine -match 'watchdog_shift'} | "
             "Measure-Object).Count"], capture_output=True, text=True,
            timeout=30)
        if "1" not in (r.stdout or ""):
            start(["core/watchdog_shift.py"],
                  "data/logs/watchdog.log")
            log("страж смены поднят супервизором")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
