# -*- coding: utf-8 -*-
"""locks.py — lock-файлы профилей (правило №6: один профиль = один процесс).

Второй старт на живом локе = ОТКАЗ с печатью PID, не сосуществование.
"""
import os
import sys
from pathlib import Path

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
                    # проверить, жив ли процесс
                    try:
                        os.kill(int(old), 0)
                        print(f"LOCK ЗАНЯТ PID {old} — отказ. "
                              f"Убей: taskkill /PID {old} /F")
                        return False
                    except (ProcessLookupError, ValueError):
                        pass  # PID не существует / мусор — лок протух
                    except PermissionError:
                        # процесс жив, но доступа к нему нет (чужой/повышенный):
                        # fail-closed — чужой живой лок НЕ перезаписываем
                        print(f"LOCK ЗАНЯТ PID {old} (нет доступа) — отказ. "
                              f"Убей: taskkill /PID {old} /F")
                        return False
                    except OSError:
                        # Windows: мёртвый PID даёт OSError(22) — протух
                        pass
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
