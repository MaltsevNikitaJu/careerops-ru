# -*- coding: utf-8 -*-
"""procutil.py — проверка живости процесса без побочных эффектов.

Почему не os.kill(pid, 0): на Windows он НЕ «нулевой зондирующий сигнал»
из юникса — CTRL_C_EVENT == 0, и os.kill(pid, 0) уходит в
GenerateConsoleCtrlEvent/TerminateProcess: из чужой консоли кидает OSError
(ложно «мёртв»), из своей — может послать Ctrl+C (убить/прервать цель).
Единственный безопасный паттерн — OpenProcess(PROCESS_QUERY_LIMITED_
INFORMATION) + GetExitCodeProcess == STILL_ACTIVE, он же работает на POSIX
через os.kill(pid, 0). Используется: locks.py (стейл-локи), wave.py и
conveyor_loop.py (лок чатов), dashboard_api.py (статус демона).
"""
from __future__ import annotations

import ctypes
import os
import sys

_IS_WIN = sys.platform == "win32"
STILL_ACTIVE = 259


def pid_alive(pid: int | None) -> bool:
    """Жив ли процесс с этим pid (None/мусор → False). Без побочных
    эффектов: ничего не сигнализирует и не терминирует."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if not _IS_WIN:
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:  # жив, но чужой юзер
            return True
        except OSError:
            return False
    k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    # PROCESS_QUERY_LIMITED_INFORMATION — минимальные права, доступно
    # даже для процессов других сессий того же пользователя
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        # ERROR_ACCESS_DENIED (5): процесс есть, но спросить нельзя —
        # fail-closed, считаем живым (чужой живой лок НЕ перезаписываем)
        return k32.GetLastError() == 5
    try:
        code = ctypes.c_ulong()
        if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
            return True  # не смогли спросить — считаем живым (безопаснее)
        return code.value == STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


if __name__ == "__main__":
    import subprocess
    import time
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    time.sleep(0.5)
    print("живой:", pid_alive(p.pid))
    p.kill()
    p.wait()
    print("мёртвый:", pid_alive(p.pid))
    print("мусор:", pid_alive(None), pid_alive(-5))
