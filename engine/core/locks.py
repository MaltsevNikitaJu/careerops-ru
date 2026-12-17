# -*- coding: utf-8 -*-
"""locks.py — lock-файлы профилей (правило №6: один профиль = один процесс).

Второй старт на живом локе = ОТКАЗ с печатью PID, не сосуществование.
"""
import os
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")


class ProfileLock:
    def __init__(self, profile_dir: Path, name: str = "main"):
        self.lock = profile_dir / f".lock-{name}"
        self.held = False

    def acquire(self) -> bool:
        if self.lock.exists():
            try:
                old = self.lock.read_text().strip()
                if old:
                    # проверить, жив ли процесс. os.kill(pid, 0) на Windows
                    # — НЕ зонд: CTRL_C_EVENT==0 уходит в консольные события
                    # и врёт из чужой сессии; единый безопасный зонд —
                    # core/procutil.pid_alive (OpenProcess+GetExitCodeProcess)
                    from core.procutil import pid_alive
                    try:
                        pid = int(old)
                    except ValueError:
                        pid = None
                    if pid is not None and pid_alive(pid):
                        print(f"LOCK ЗАНЯТ PID {old} — отказ. "
                              f"Убей: taskkill /PID {old} /F")
                        return False
                    # PID не существует / мусор — лок протух, перезапишем
            except Exception:
                pass
        self.lock.write_text(str(os.getpid()))
        self.held = True
        return True

    def release(self):
        if self.held:
            try:
                self.lock.unlink()
            except FileNotFoundError:
                pass
            self.held = False

    def __enter__(self):
        if not self.acquire():
            sys.exit(9)  # код 9 = лок занят
        return self

    def __exit__(self, *a):
        self.release()
