# -*- coding: utf-8 -*-
"""full_cycle.py — полный такт конвейера: скан → JD → триаж → reindex.

Запуск: python core/full_cycle.py [--jd-limit 30]
"""
import subprocess
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parent.parent


def run(cmd: list[str], label: str) -> int:
    print(f"\n{'='*50}")
    print(f"  {label}")
    print(f"{'='*50}")
    r = subprocess.run([sys.executable] + cmd, cwd=str(BASE),
                       encoding="utf-8", errors="replace")
    return r.returncode


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--jd-limit", type=int, default=30)
    a = ap.parse_args()

    steps = [
        (["core/scan.py"], "1/4 СКАН"),
        (["core/fetch_jds.py", str(a.jd_limit)], "2/4 ЗАГРУЗКА JD"),
        (["core/auto_triage.py", "--rebuild-index"], "3/4 АВТО-ТРИАЖ"),
        (["core/wave.py", "3", "--dry"], "4/4 ПРОБНАЯ ВОЛНА"),
    ]
    ok = 0
    for cmd, label in steps:
        if run(cmd, label) == 0:
            ok += 1
        else:
            print(f"\n!! {label} — ошибка, останавливаюсь")
            break
    print(f"\n{'='*50}")
    print(f"ИТОГ: {ok}/{len(steps)} шагов успешно")
