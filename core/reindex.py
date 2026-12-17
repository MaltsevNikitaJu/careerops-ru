# -*- coding: utf-8 -*-
"""reindex.py — производный SQLite-индекс поверх файлового канона.

Файлы (data/*.md, data/*.tsv, reports/, jds/) — канон; data/index.db —
всегда пересобирается из них (удаление базы безопасно, врайтеры канона
не трогаются). Свежесть — лениво по mtime источников: ensure_fresh()
дёшев при свежем индексе (только mtime-проверка), дрейф невозможен
архитектурно. Схема и решение — карта архитектуры v2 (DECISIONS
2026-11-27).

Слияние в jobs (поле берёт первый непустой источник по порядку):
  scan-history.tsv — реестр URL: first_seen/portal, title/company,
                     статус скана (последняя строка URL — файлы
                     append-only, OBSERVATIONAL-дубли не ведут к дублям
                     строк индекса);
  pipeline.md      — posted/salary инбокса (unchecked — только секция
                     ## Pending, как store.Pipeline) + вакансии вне
                     scan-history (статус pending/processed по чекбоксу);
                     портал — каноничный ключ (hh/rabota/hirehi/habr/
                     vakradar/dreamjob, без www/.ru);
  triage-log.tsv   — score триажа (если отчёта нет);
  reports/*.md     — score/decision из Machine Summary (канон оценки),
                     posted, ссылка на JD;
  jds/*.txt        — тексты JD: ссылка отчёта приоритетна (весь файл,
                     как исторически), прочие архивы (витринный fetch_jd
                     пишет без отчёта) добавляются по URL-заголовку —
                     текст после маркера вербатим-блока;
  applications.md  — tracker_num и канонический статус заявки; строка
                     мапится на вакансию маркером hh:<vid>/rabota:<vid>
                     в Notes либо номером отчёта в Report.
FTS5 — с зондом: нет модуля → meta.like_fallback=1 (поиск через LIKE).
rebuild собирает базу во временный файл и атомарно переименовывает
(os.replace): падение посреди пересборки не оставляет полубазу.

Запуск:  python core/reindex.py [--db PATH]
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))
from core.store import ScanHistory  # канонический читатель scan-history

DB_PATH = BASE / "data" / "index.db"

# имя источника → путь канона (staleness меряет mtime КАЖДОГО; для
# каталогов — max(mtime каталога, mtime файлов внутри: новый файл в
# reports/ или jds/ ловится даже если mtime каталога не дрогнул)
SOURCES: dict[str, Path] = {
    "pipeline.md": BASE / "data" / "pipeline.md",
    "scan-history.tsv": BASE / "data" / "scan-history.tsv",
    "triage-log.tsv": BASE / "data" / "triage-log.tsv",
    "applications.md": BASE / "data" / "applications.md",
    "status-log.tsv": BASE / "data" / "status-log.tsv",
    "reports": BASE / "reports",
    "jds": BASE / "jds",
}
# liveness-checks.tsv СОЗНАННО не источник (аудит B7): индекс его не
# читает (_collect), файл потребляет gate_runner напрямую — обновление
# liveness-лога не должно триггерить пересборку, которая ничего не меняет

JOBS_COLS = ("job_key", "url", "title", "company", "portal", "posted",
             "first_seen", "salary", "status", "score", "decision",
             "tracker_num", "hh_id", "applied_at", "has_letter")

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS jobs (
        job_key TEXT PRIMARY KEY, url TEXT, title TEXT, company TEXT,
        portal TEXT, posted TEXT, first_seen TEXT, salary TEXT,
        status TEXT, score REAL, decision TEXT, tracker_num TEXT,
        hh_id TEXT, applied_at TEXT, has_letter INTEGER DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS jd_texts (
        job_key TEXT PRIMARY KEY, raw TEXT)""",
    """CREATE TABLE IF NOT EXISTS events (
        num TEXT, date TEXT, from_st TEXT, to_st TEXT, source TEXT)""",
    """CREATE TABLE IF NOT EXISTS reports (
        num TEXT PRIMARY KEY, slug TEXT, date TEXT, score REAL,
        decision TEXT, file TEXT)""",
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)",
)

_HH_VAC_RE = re.compile(r"^https?://(?:[a-z0-9-]+\.)*hh\.ru/vacancy/(\d+)",
                        re.I)
_HOST_RE = re.compile(r"^https?://([^/]+)/")
_VAC_RE = re.compile(r"/vacancy/(\d+)")
_VID_NOTE_RE = re.compile(r"\b(?:hh|rabota):(\d+)\b")
_LEDGER_PREFIX = " '"  # formula-escaping писцов (core/store.py: esc)
_PLACEHOLDER = "-"     # пустышка в конвейере («- » в полях инбокса)


def _keys(url: str) -> tuple[str, str]:
    """job_key + hh_id: hh:{vid} для hh-URL, иначе sha1(url)[:16]."""
    m = _HH_VAC_RE.match(url or "")
    if m:
        return f"hh:{m.group(1)}", m.group(1)
    return hashlib.sha1((url or "").encode("utf-8")).hexdigest()[:16], ""


def _cell(v: str) -> str:
    """Снимает ledger-префикс formula-escaping (зеркало core/store.esc)."""
    if v.startswith(_LEDGER_PREFIX):
        return v[len(_LEDGER_PREFIX):]
    return v


def _ph(v: str) -> str:
    """Плейсхолдер конвейера → пусто (незаолненное поле)."""
    return "" if v.strip() == _PLACEHOLDER else v.strip()


# каноничные ключи порталов (как в scan-history; без www/.ru)
_PORTALS = ("hh", "rabota", "hirehi", "habr", "vakradar", "dreamjob")


def _portal(name: str) -> str:
    """Хост/имя портала → каноничный ключ (www.rabota.ru → rabota).

    Неизвестный борд проходит как есть (без www) — данные не теряем.
    """
    n = (name or "").strip().lower().removeprefix("www.").removeprefix("m.")
    first = n.split(".")[0]
    return first if first in _PORTALS else n


# ---------- парсеры канона (контракты форматов — как у врайтеров) ----------

def _pipeline_rows(path: Path) -> list[dict]:
    """Инбокс: '- [ ]/[x] url | company | title | loc | comp | posted:...'.

    Unchecked — ТОЛЬКО из секции ## Pending (контракт store.Pipeline:
    '- [ ]' вне её инбоксом не считается); checked берём отовсюду —
    это история обработанного (posted/salary/статус processed).
    """
    if not path.exists():
        return []
    out = []
    in_pend = False
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.startswith("## "):
            in_pend = "Pending" in ln
            continue
        m = re.match(r"- \[([ xX])\]\s*(.+)$", ln)
        if not m:
            continue
        done = m.group(1).lower() == "x"
        if not done and not in_pend:
            continue
        parts = [p.strip() for p in m.group(2).split("|")]
        url = parts[0].split()[0] if parts[0].split() else ""
        if not url:
            continue
        row = {"url": url, "done": done,
               "company": _ph(parts[1] if len(parts) > 1 else ""),
               "title": _ph(parts[2] if len(parts) > 2 else ""),
               "salary": _ph(parts[4] if len(parts) > 4 else ""),
               "posted": ""}
        for extra in parts[5:]:
            if extra.startswith("posted:"):
                row["posted"] = extra[len("posted:"):].strip()
        out.append(row)
    return out


def _triage_rows(path: Path) -> list[dict]:
    """'TRIAGE: VERDICT | ? | title | score/5 | why | url' (без шапки)."""
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("TRIAGE:"):
            continue
        parts = [p.strip() for p in ln.split("|")]
        if len(parts) < 6 or not parts[5]:
            continue
        try:
            score = float(parts[3].split("/")[0])
        except ValueError:
            score = None
        out.append({"url": parts[5], "title": parts[2], "score": score})
    return out


_MS_RE = re.compile(r"## Machine Summary\s*```yaml\s*(.+?)```", re.S)


def parse_report(path: Path) -> dict | None:
    """Разбор одного отчёта — ОБЩИЙ парсер (индекс + дашборд).

    Machine Summary — канон score/decision (score нормализуется во float,
    «4.6/5» → 4.6); «summary» — все yaml-поля блока строками (дашборд
    сам решает, что флотить). Шапка: URL/Posted/JD-архив. None — блока
    Machine Summary нет (файл не отчёт).
    """
    txt = path.read_text(encoding="utf-8")
    m = _MS_RE.search(txt)
    if not m:
        return None
    summary: dict[str, str] = {}
    for ln in m.group(1).splitlines():
        kv = re.match(r"(\w+):\s*(.+)", ln.strip())
        if kv:
            summary[kv.group(1)] = kv.group(2).strip().strip('"')
    head = path.stem.split("-", 2)
    score = None
    if "score" in summary:
        try:
            score = float(summary["score"].split("/")[0])
        except ValueError:
            pass
    url = re.search(r"\*\*URL:\*\*\s*(\S+)", txt)
    posted = re.search(r"\*\*Posted:\*\*\s*(\S+)", txt)
    jd = re.search(r"\*\*JD-архив:\*\*\s*jds/(\S+)", txt)
    return {"num": head[0], "slug": head[1] if len(head) > 2 else "",
            "date": head[-1][:10], "file": path.name, "score": score,
            "decision": summary.get("decision", ""),
            "url": url.group(1) if url else "",
            "posted": posted.group(1) if posted else "",
            "jd": jd.group(1) if jd else "", "summary": summary}


def _report_rows(reports_dir: Path) -> list[dict]:
    """NNN-slug-YYYY-MM-DD.md через parse_report (канон Machine Summary)."""
    if not reports_dir.is_dir():
        return []
    out = []
    for f in sorted(reports_dir.glob("*.md")):
        r = parse_report(f)
        if r is None or len(f.stem.split("-", 2)) < 3:
            continue  # не отчёт либо имя не по канону NNN-slug-DATE
        out.append(r)
    return out


def _apps_rows(path: Path) -> list[dict]:
    """applications.md (формат core/tracker.py: _load_rows/HEADER)."""
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("| ") or ln.startswith("| #") or "---" in ln:
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        cells = (cells + [""] * 9)[:9]
        out.append({"num": cells[0], "status": cells[5], "score": cells[4],
                    "report": cells[7], "notes": cells[8],
                    "company": cells[2], "role": cells[3], "date": cells[1]})
    return out


def _ledger_rows(path: Path) -> list[tuple]:
    """status-log.tsv → события (формат core/tracker.py: LEDGER)."""
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        parts = ln.split("\t")
        if len(parts) >= 5 and parts[0] not in ("", "tracker#"):
            out.append((parts[0], parts[1], parts[2], parts[3], parts[4]))
    return out


# ---------- сборка производного состояния ----------

def _collect(sources: dict[str, Path]):
    """Мерж канона в строки индекса. Возвращает (jobs, jds, reports, events)."""
    jobs: dict[str, dict] = {}
    aliases: dict[str, str] = {}  # 'rabota:<vid>' → job_key (URL-ключ sha1)

    def slot(url: str) -> dict:
        key, hh_id = _keys(url)
        j = jobs.get(key)
        if j is None:
            j = dict.fromkeys(JOBS_COLS, "")
            j["job_key"] = key
            j["score"] = None
            jobs[key] = j
        j["hh_id"] = hh_id
        j["url"] = j["url"] or url
        vm = _VAC_RE.search(url or "")
        if vm and "rabota." in url:
            aliases.setdefault(f"rabota:{vm.group(1)}", key)
        return j

    def fill(j: dict, **kw) -> None:
        for k, v in kw.items():
            if v not in ("", None) and j.get(k) in ("", None):
                j[k] = v

    for r in ScanHistory(sources["scan-history.tsv"]).rows:
        url = _cell(r.get("url") or "")
        if not url:
            continue
        j = slot(url)
        fill(j, portal=_portal(_cell(r.get("portal") or "")),
             title=_cell(r.get("title") or ""),
             company=_cell(r.get("company") or ""))
        fs = _cell(r.get("first_seen") or "")
        if fs and (not j["first_seen"] or fs < j["first_seen"]):
            j["first_seen"] = fs  # append-only: первая встреча — ранняя дата
        st = _cell(r.get("status") or "")
        if st:
            j["status"] = st  # последняя строка URL — свежее наблюдение

    for r in _pipeline_rows(sources["pipeline.md"]):
        j = slot(r["url"])
        fill(j, title=r["title"], company=r["company"], salary=r["salary"],
             posted=r["posted"],
             status="processed" if r["done"] else "pending")
        if not j["portal"]:
            hm = _HOST_RE.match(r["url"] or "")
            fill(j, portal=_portal(hm.group(1)) if hm else "")

    for r in _triage_rows(sources["triage-log.tsv"]):
        j = slot(r["url"])
        fill(j, title=r["title"])
        if j["score"] is None and r["score"] is not None:
            j["score"] = r["score"]

    jds: dict[str, str] = {}
    rep_index: dict[str, str] = {}
    reports: list[tuple] = []
    seen_nums: set[str] = set()
    for r in _report_rows(sources["reports"]):
        if r["num"] in seen_nums:
            continue  # дубль номера («... - копия.md») не валит PK reports
        seen_nums.add(r["num"])
        key = ""
        if r["url"]:
            key = slot(r["url"])["job_key"]
            j = jobs[key]
            if r["score"] is not None:
                j["score"] = r["score"]  # Machine Summary — канон оценки
            fill(j, decision=r["decision"], posted=r["posted"])
            if r["jd"]:
                p = sources["jds"] / r["jd"]
                if p.is_file():
                    jds[key] = p.read_text(encoding="utf-8", errors="replace")
        if key:
            rep_index.setdefault(r["num"], key)
            rep_index.setdefault(r["num"].lstrip("0") or r["num"], key)
        reports.append((r["num"], r["slug"], r["date"], r["score"],
                        r["decision"], r["file"]))

    # архивы JD без отчёта (витринный fetch_jd): каталог jds/ сканируем
    # целиком — иначе скачанное витриной не индексируется до появления
    # отчёта (повторные загрузки, FTS слеп). Ключ — из URL-заголовка
    # архива (формат evaluate.fetch_jd_to_archive), отчётная ссылка выше
    # уже заполнила jds — она приоритетна
    for f in sorted(sources["jds"].glob("*.txt")):
        if not f.is_file():
            continue
        txt = f.read_text(encoding="utf-8", errors="replace")
        um = re.match(r"URL:\s*(\S+)", txt)
        if not um:
            continue  # нет URL-связки — не архив evaluate
        key = slot(um.group(1))["job_key"]
        if key in jds:
            continue
        parts = txt.split("--- JD вербатим ---", 1)
        jds[key] = parts[1].lstrip("\r\n") if len(parts) == 2 else txt

    for a in _apps_rows(sources["applications.md"]):
        key = ""
        for vm in _VID_NOTE_RE.finditer(a["notes"]):
            mk = vm.group(0)
            key = mk if mk.startswith("hh:") else aliases.get(mk, "")
            if key:
                break
        if not key:
            rm = re.match(r"(\d+)", a["report"])
            if rm:
                key = rep_index.get(rm.group(1), "")
        if not key or key not in jobs:
            # Карточка-сирота: заявка трекера без вакансии в текущем пуле
            # (исторические отклики до развёртывания индекса). Синтезируем
            # job из данных заявки — иначе история невидима витрине
            # (находка личного аудита Никиты 28.11). Ключ trk:{num} не
            # коллидирует с hh:/sha1-пространствами.
            # Аудит B4: у импортированных заявок Company/Role часто «—» —
            # карточки «— | —» в витрине неотличимы; публичный маркер
            # hh:<vid> из Notes идёт в титул (и hh_id): названиям взяться
            # неоткуда, а vid хотя бы идентифицирует вакансию (бэкфилл
            # имени — при появлении браузерного шва)
            comp = a["company"].strip()
            role = a["role"].strip()
            hm = re.search(r"\bhh:(\d+)\b", a["notes"])
            title, hh_id = a["role"], ""
            if hm and comp in ("", "—", "-"):
                vid = hm.group(1)
                hh_id = vid
                title = (f"hh:{vid} — {role}"
                         if role not in ("", "—", "-") else f"hh:{vid}")
            jobs[f"trk:{a['num']}"] = {
                "job_key": f"trk:{a['num']}", "url": "", "title": title,
                "company": a["company"], "portal": "tracker",
                "posted": a["date"], "first_seen": a["date"],
                "salary": "", "status": a["status"] or "applied",
                "score": None, "decision": "",
                "tracker_num": a["num"], "hh_id": hh_id,
                "applied_at": a["date"], "has_letter": 0,
            }
            continue
        j = jobs[key]
        fill(j, tracker_num=a["num"], applied_at=a["date"])
        if a["status"]:
            j["status"] = a["status"]  # статус заявки каноничнее статуса скана
        if j["score"] is None and a["score"]:
            try:
                j["score"] = float(a["score"].split("/")[0])
            except ValueError:
                pass

    # has_letter — честный 0/1 (fromkeys даёт '', SQLite сохранит как '')
    for j in jobs.values():
        if j.get("has_letter") in ("", None):
            j["has_letter"] = 0
    # письма (канон engine/hh_worker): есть файл → карточка знает,
    # что сопроводительное реально ушло (бейдж «письмо» в витрине)
    letters_dir = BASE / "data" / "letters"
    if letters_dir.is_dir():
        for f in letters_dir.glob("hh-*.md"):
            key = "hh:" + f.stem[3:]
            j = jobs.get(key)
            if j is not None:
                j["has_letter"] = 1

    events = _ledger_rows(sources["status-log.tsv"])
    return jobs, jds, reports, events


def _src_mtime(p: Path) -> float:
    """Эффективный mtime источника (для каталога — самый свежий файл)."""
    if not p.exists():
        return 0.0
    m = p.stat().st_mtime
    if p.is_dir():
        for f in p.glob("*"):
            if f.is_file():
                m = max(m, f.stat().st_mtime)
    return m


def _try_fts(con: sqlite3.Connection) -> bool:
    """FTS5-зонд: внешний контент jd_texts; провал → LIKE-fallback."""
    try:
        con.execute("CREATE VIRTUAL TABLE jd_fts USING fts5("
                    "raw, content='jd_texts', content_rowid='rowid')")
    except sqlite3.OperationalError:
        return False
    try:
        con.execute("INSERT INTO jd_fts(jd_fts) VALUES('rebuild')")
    except sqlite3.OperationalError:
        con.execute("DROP TABLE jd_fts")
        return False
    return True


def rebuild(db_path: Path = DB_PATH, sources: dict[str, Path] | None = None
            ) -> dict:
    """Полная пересборка индекса из канона; возвращает статистику.

    Собирает во временную базу и атомарно переименовывает поверх
    старой: падение посреди пересборки не оставляет полубазу.
    """
    src = sources or SOURCES
    stamps = {name: _src_mtime(p) for name, p in src.items()}  # ДО парсинга:
    # файл, изменённый во время сборки, получит mtime новее записанного и
    # будет пойман следующей проверкой свежести
    jobs, jds, reports, events = _collect(src)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_name(db_path.name + ".tmp")
    tmp.unlink(missing_ok=True)  # огарок прошлого падения
    fts_ok = False
    try:
        con = sqlite3.connect(str(tmp), isolation_level=None)
        try:
            con.execute("BEGIN")
            for st in SCHEMA:
                con.execute(st)
            con.executemany(
                "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [tuple(j[c] for c in JOBS_COLS) for j in jobs.values()])
            con.executemany("INSERT INTO jd_texts VALUES (?,?)",
                            list(jds.items()))
            con.executemany("INSERT INTO events VALUES (?,?,?,?,?)", events)
            con.executemany("INSERT INTO reports VALUES (?,?,?,?,?,?)",
                            reports)
            fts_ok = _try_fts(con)
            meta = {
                "build_stamp": datetime.now(timezone.utc).isoformat(
                    timespec="seconds"),
                "fts": "1" if fts_ok else "0",
                "like_fallback": "0" if fts_ok else "1",
                "count:jobs": str(len(jobs)),
                "count:jd_texts": str(len(jds)),
                "count:events": str(len(events)),
                "count:reports": str(len(reports)),
            }
            for name, m in stamps.items():
                meta[f"mtime:{name}"] = repr(m)
            con.executemany("INSERT INTO meta VALUES (?,?)",
                            sorted(meta.items()))
            con.execute("COMMIT")
        finally:
            con.close()
        os.replace(tmp, db_path)  # атомарная подмена
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return {"jobs": len(jobs), "jd_texts": len(jds), "events": len(events),
            "reports": len(reports), "fts": fts_ok}


def staleness(db_path: Path = DB_PATH,
              sources: dict[str, Path] | None = None) -> list[str]:
    """Имена источников, изменившихся с последней пересборки."""
    src = sources or SOURCES
    if not Path(db_path).exists():
        return [n for n, p in src.items() if p.exists()]
    try:
        con = sqlite3.connect(str(db_path))
        try:
            rows = dict(con.execute("SELECT key, value FROM meta"))
        finally:
            con.close()
    except sqlite3.DatabaseError:  # без схемы/мусорная база — всё под
        return list(src)            # подозрением: пересборка починит
    out = []
    for name, p in src.items():
        saved = rows.get(f"mtime:{name}")
        try:
            fresh = saved is not None and abs(float(saved) - _src_mtime(p)) \
                <= 1e-6
        except ValueError:  # мусор в meta — считаем протухшим
            fresh = False
        if not fresh:
            out.append(name)
    return out


def ensure_fresh(db_path: Path = DB_PATH,
                 sources: dict[str, Path] | None = None) -> bool:
    """Пересобрать при протухании; True — если пересобрал."""
    if Path(db_path).exists() and not staleness(db_path, sources):
        return False
    rebuild(db_path, sources)
    return True


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(
        description="Пересборка производного SQLite-индекса из канона")
    ap.add_argument("--db", default=str(DB_PATH),
                    help="путь к index.db (по умолчанию data/index.db)")
    a = ap.parse_args(argv)
    st = rebuild(Path(a.db))
    print("reindex: " + " ".join(f"{k}={v}" for k, v in st.items()))
    return 0


if __name__ == "__main__":
    if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
