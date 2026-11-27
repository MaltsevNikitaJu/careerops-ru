# -*- coding: utf-8 -*-
"""dashboard_api.py — локальный JSON-API + раздача собранного фронта.

Stdlib http.server, без новых зависимостей. Порт 8765. Только чтение
боевых TSV/MD — дашборд ничего не пишет и ничего не отправляет.

Свежесть производного индекса: на старте и перед каждым /api-запросом
reindex.ensure_fresh() — при свежем индексе это лишь mtime-проверка
(микросекунды), протухший канон пересобирается в data/index.db
(файлы — канон, индекс всегда производный; друг получает всё одним
Python-процессом).

Эндпоинты:
  /                — dashboard/dist/index.html + статика dist/, если
                     фронт собран (cd dashboard && npm run build);
                     иначе 404 + подсказка
  /api/overview    — воронка/velocity/KPI-счётчики
  /api/sources     — источники: сколько дал каждый борд, статусы
  /api/scans       — сканы по дням (таймлайн ингеста)
  /api/scores      — Machine Summary всех отчётов (reindex.parse_report)
  /api/ghosts      — кластеры репостов (detect_reposts)
  /api/followups   — due-пины
  /api/events      — хвост ledger (status-log)
  /api/index/stats — статистика индекса (jobs/jd/events/reports/fts +
                     build_stamp) из meta

Запуск: python core/dashboard_api.py [порт]
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core import reindex
from core import tracker
from core.stats import funnel, velocity
from core.detect_reposts import find_clusters
from core.store import ScanHistory

DIST = BASE / "dashboard" / "dist"
BUILD_HINT = "собери фронт: cd dashboard && npm run build"

# Content-Type статики dist по расширению (выход vite: html/js/css,
# шрифты, иконки); неизвестное расширение — octet-stream
CTYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".map": "application/json; charset=utf-8",
}

_FRESH_LOCK = threading.Lock()  # параллельные /api не затевают две пересборки


def _ensure_index() -> str | None:
    """Свежесть индекса перед /api/*: свежий — только mtime-проверка.

    WinError 5: SQLite на Windows без FILE_SHARE_DELETE — os.replace
    поверх index.db падает, если чужой процесс держит соединение.
    Один ретрай после паузы, затем работаем с прежним индексом (API не
    роняем; соединений к базе между запросами не держим). Возвращает
    текст-предупреждение либо None.
    """
    with _FRESH_LOCK:
        try:
            reindex.ensure_fresh()
            return None
        except PermissionError:
            time.sleep(0.5)
            try:
                reindex.ensure_fresh()
            except PermissionError:
                return ("index.db занят другим процессом — отдаю прежний "
                        "индекс (пересборка повторится на следующем запросе)")


def pipeline_counts() -> dict:
    txt = (BASE / "data" / "pipeline.md").read_text(encoding="utf-8")
    pend = len(re.findall(r"^- \[ \]", txt, re.M))
    done = len(re.findall(r"^- \[x\]", txt, re.M))
    return {"pending": pend, "processed": done}


def scan_stats() -> dict:
    hist = ScanHistory(BASE / "data" / "scan-history.tsv")
    by_portal = {}
    by_day = Counter()
    statuses = Counter()
    for r in hist.rows:
        p = r.get("portal") or "?"
        by_portal.setdefault(p, Counter())
        by_portal[p]["total"] += 1
        by_portal[p][r.get("status") or "added"] += 1
        statuses[r.get("status") or "added"] += 1
        d = (r.get("first_seen") or "")[:10]
        if d:
            by_day[d] += 1
    portals = {p: dict(c) for p, c in by_portal.items()}
    days = [{"date": d, "count": n} for d, n in sorted(by_day.items())]
    return {"total": len(hist.rows), "portals": portals,
            "statuses": dict(statuses), "by_day": days}


def report_summaries() -> list:
    out = []
    for f in sorted((BASE / "reports").glob("*.md")):
        r = reindex.parse_report(f)  # общий парсер Machine Summary
        if r is None:
            continue
        y = {}
        for k in ("score", "decision", "legitimacy"):
            if k in r["summary"]:
                v = r["summary"][k]
                try:
                    v = float(v)
                except ValueError:
                    pass
                y[k] = v
        out.append({"num": r["num"], "slug": r["slug"], "date": r["date"],
                    "file": r["file"], **y})
    return out


def index_stats(db_path: Path | None = None) -> dict:
    """Статистика производного индекса из meta (счётчики пишет rebuild)."""
    p = reindex.DB_PATH if db_path is None else Path(db_path)
    if not p.exists():
        return {"jobs": 0, "jd_texts": 0, "events": 0, "reports": 0,
                "fts": False, "build_stamp": ""}

    def n(meta: dict, key: str) -> int:
        try:
            return int(meta.get(key, 0))
        except (TypeError, ValueError):
            return 0

    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta"))
    finally:
        con.close()
    return {"jobs": n(meta, "count:jobs"), "jd_texts": n(meta, "count:jd_texts"),
            "events": n(meta, "count:events"), "reports": n(meta, "count:reports"),
            "fts": meta.get("fts") == "1", "build_stamp": meta.get("build_stamp", "")}


def _dist_file(dist: Path, rel: str) -> Path | None:
    """Файл СТРОГО внутри dist (гейт path-traversal); None — мимо.

    Гейт «/» → index.html (SPA-вход); resolve+контейнер отсекает «..»,
    двоеточие и бэкслэш — винтовые попытки выйти наружу/на диск.
    """
    if not rel:
        return dist / "index.html"
    rel = unquote(rel)
    if ":" in rel or "\\" in rel:
        return None
    p = (dist / rel).resolve()
    if dist.resolve() not in p.parents:
        return None
    return p if p.is_file() else None


def static_response(path: str, dist: Path | None = None):
    """Статика GET path из dashboard/dist.

    (200, bytes, content_type) при попадании; (404, dict, None) иначе —
    для «/» при несобранном dist в dict добавлен hint сборки. Выделено
    из обработчика для прямой проверки (validate, секция 40).
    """
    dist = DIST if dist is None else dist
    if not (dist / "index.html").is_file():
        err = {"error": f"нет роута {path}"}
        if path == "/":
            err["hint"] = BUILD_HINT
        return 404, err, None
    f = _dist_file(dist, path.lstrip("/"))
    if f is None:
        return 404, {"error": f"нет файла {path} в dashboard/dist"}, None
    return 200, f.read_bytes(), CTYPES.get(f.suffix.lower(),
                                           "application/octet-stream")


def ledger_tail(n: int = 100) -> list:
    f = tracker.LEDGER
    if not f.exists():
        return []
    rows = []
    for ln in f.read_text(encoding="utf-8").splitlines():
        parts = ln.split("\t")
        if len(parts) >= 6 and parts[0] != "tracker#":
            rows.append({"num": parts[0], "date": parts[1], "from": parts[2],
                         "to": parts[3], "source": parts[4]})
    return rows[-n:]


def triage_counts() -> dict:
    f = BASE / "data" / "triage-log.tsv"
    if not f.exists():
        return {"total": 0}
    lines = [ln for ln in f.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("ts\t")]
    verdicts = Counter(ln.split("\t")[3].split()[0] if len(
        ln.split("\t")) > 3 and ln.split("\t")[3] else "?" for ln in lines)
    return {"total": len(lines), "verdicts": dict(verdicts)}


def build_routes() -> dict:
    return {
        "/api/overview": lambda: {
            "funnel": funnel(), "velocity": velocity(),
            "pipeline": pipeline_counts(), "scan": {
                "total": scan_stats()["total"],
                "statuses": scan_stats()["statuses"]},
            "triage": triage_counts(),
            "reports": len(report_summaries()),
            "followups_due": len(tracker.due_followups()),
            "ghost_clusters": len(find_clusters()),
        },
        "/api/sources": lambda: scan_stats(),
        "/api/scans": lambda: {"by_day": scan_stats()["by_day"]},
        "/api/scores": lambda: {"reports": report_summaries()},
        "/api/ghosts": lambda: {"clusters": find_clusters()},
        "/api/followups": lambda: {"due": tracker.due_followups()},
        "/api/events": lambda: {"events": ledger_tail()},
        "/api/index/stats": lambda: index_stats(),
    }


class Handler(BaseHTTPRequestHandler):
    routes = build_routes()

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/") or "/"
        try:
            fn = self.routes.get(path)
            if fn:
                warn = _ensure_index()  # ленивая свежесть перед /api/*
                body = fn()
                if warn and isinstance(body, dict):
                    body["index_warning"] = warn  # деградация, не падение
                self._send(200, body)
                return
            code, payload, ctype = static_response(path)
            if ctype is not None:  # собранный фронт: файл из dist
                self._send_file(code, payload, ctype)
            else:
                self._send(code, payload)
        except Exception as e:  # дашборд не должен падать молча
            self._send(500, {"error": str(e)[:200]})

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False,
                          default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type",
                         "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass  # тихий сервер; ошибки — в ответах


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    warn = _ensure_index()  # старт: протухший канон пересобирается до запросов
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"dashboard API → http://127.0.0.1:{port}/api/overview "
          f"(Ctrl+C — стоп)")
    if warn:
        print(f"⚠ {warn}")
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
