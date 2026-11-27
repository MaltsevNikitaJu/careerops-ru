# -*- coding: utf-8 -*-
"""dashboard_api.py — локальный JSON-API для React-дашборда (этап 8).

Stdlib http.server, без новых зависимостей. Порт 8765. Только чтение
боевых TSV/MD — дашборд ничего не пишет и ничего не отправляет.

Эндпоинты:
  /api/overview   — воронка/velocity/KPI-счётчики
  /api/sources    — источники: сколько дал каждый борд, статусы
  /api/scans      — сканы по дням (таймлайн ингеста)
  /api/scores     — Machine Summary всех отчётов
  /api/ghosts     — кластеры репостов (detect_reposts)
  /api/followups  — due-пины
  /api/events     — хвост ledger (status-log)

Запуск: python core/dashboard_api.py [порт]
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core import tracker
from core.stats import funnel, velocity
from core.detect_reposts import find_clusters
from core.store import ScanHistory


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
        txt = f.read_text(encoding="utf-8")
        m = re.search(r"## Machine Summary\s*```yaml\s*(.+?)```", txt, re.S)
        if not m:
            continue
        y = {}
        for ln in m.group(1).splitlines():
            kv = re.match(r"(\w+):\s*(.+)", ln.strip())
            if kv and kv.group(1) in ("score", "decision", "legitimacy"):
                v = kv.group(2).strip().strip('"')
                try:
                    v = float(v)
                except ValueError:
                    pass
                y[kv.group(1)] = v
        head = f.stem.split("-", 2)
        out.append({"num": head[0], "slug": head[1] if len(head) > 2 else "",
                    "date": head[-1][:10], "file": f.name, **y})
    return out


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
    }


class Handler(BaseHTTPRequestHandler):
    routes = build_routes()

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/") or "/"
        fn = self.routes.get(path)
        if not fn:
            self._send(404, {"error": f"нет роута {path}"})
            return
        try:
            self._send(200, fn())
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

    def log_message(self, fmt, *args):
        pass  # тихий сервер; ошибки — в ответах


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"dashboard API → http://127.0.0.1:{port}/api/overview "
          f"(Ctrl+C — стоп)")
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
