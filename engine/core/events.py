# -*- coding: utf-8 -*-
"""events.py — append-only журнал, ЕДИНСТВЕННЫЙ источник истины.

Правило №1 аудита: никаких перезаписей файлов состояния.
Только append. Пулы — производные представления.
"""
import json
import sys
import time
from pathlib import Path
from typing import Optional

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")

# Статусная модель (правило №2)
STATUSES = ("new", "applied", "skipped", "blocked", "failed",
            "need_human", "check_failed", "captcha", "anti_ai",
            "not_applied", "login_dead", "submitted", "already",
            "no_dialog", "crashed", "dry_ok", "already-on-page")


class Events:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def append(self, platform: str, vid: str, event: str,
               status: Optional[str] = None, **kw):
        """Записать событие. event: apply_attempt|applied|skipped|blocked|
        failed|need_human|captcha|login_dead|note."""
        rec = {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "platform": platform,
            "vid": str(vid),
            "event": event,
        }
        if status:
            assert status in STATUSES, f"неизвестный статус {status}"
            rec["status"] = status
        rec.update(kw)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()

    def status_of(self, platform: str, vid: str) -> Optional[str]:
        """Последний статус вакансии (по последнему событию со статусом)."""
        vid = str(vid)
        last = None
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except Exception:
                        continue
                    if r.get("platform") == platform and r.get("vid") == vid:
                        if "status" in r:
                            last = r["status"]
                        if r.get("event") == "applied":
                            last = "applied"
        except FileNotFoundError:
            pass
        return last

    def is_done(self, platform: str, vid: str) -> bool:
        """Вакансия закрыта (applied/skipped — не берём больше)."""
        return self.status_of(platform, vid) in ("applied", "skipped")

    def waiting_human(self, platform: str = None):
        """Капча-очередь и всё, что ждёт живого вмешательства."""
        out = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except Exception:
                        continue
                    if platform and r.get("platform") != platform:
                        continue
                    if r.get("status") in ("need_human", "blocked",
                                           "captcha", "anti_ai"):
                        out[r["vid"]] = r
        except FileNotFoundError:
            pass
        return list(out.values())


if __name__ == "__main__":
    # selftest журнала: python -m engine.core.events (путь — из bootstrap)
    from engine.core import bootstrap
    e = Events(bootstrap.EVENTS_PATH)
    e.append("hh", "999001", "note", status="new", comment="selftest")
    print("status:", e.status_of("hh", "999001"))
    print("done:", e.is_done("hh", "999001"))
    e.append("hh", "999001", "applied", status="applied", evidence="list")
    print("after applied:", e.status_of("hh", "999001"),
          e.is_done("hh", "999001"))
