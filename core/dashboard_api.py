# -*- coding: utf-8 -*-
"""dashboard_api.py — локальный JSON-API + раздача собранного фронта.

Stdlib http.server, без новых зависимостей. Порт 8765. Чтение боевых
TSV/MD + управляемые правки пульта (PUT профиля/статусов, POST тактов)
под CSRF-гвардом; в браузер ничего боевого не отправляется.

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
  /api/ghosts      — кластеры репостов (detect_reposts): clusters
                     (зеркальный проход) + title_clusters (без HOST_FOLDS)
  /api/followups   — due-пины
  /api/events      — хвост ledger (status-log)
  /api/index/stats — статистика индекса (jobs/jd/events/reports/fts +
                     build_stamp) из meta
  /api/jobs        — витрина вакансий: portal/status/score_min/q/sort/
                     page → {total, items} (колонки jobs + has_jd +
                     has_report; страница 24, q — FTS по JD/титулу либо
                     LIKE-fallback); status= принимает точный код (как
                     раньше) либо имя группы из STATUS_GROUPS
  /api/status-groups — реестр групп статусов (STATUS_GROUPS как есть);
                     лёгкий эндпоинт для самопроверки фронта
  /api/job/<key>   — карточка целиком: все поля + jd_text + report +
                     timeline; ?fetch_jd=1 при отсутствии JD тянет его
                     SSR-швом evaluate.fetch_jd_to_archive в jds/
  /api/profile     — страница профиля: who (profile.yml, резюме масками;
                     tg/phone — engine-personal.yml answers), creds (маски,
                     полные значения НЕ отдаются), boards (реестр скана +
                     engine.yml), queries (hh/rabota)
  PUT /api/profile/creds|boards|queries|candidate — правка конфигов через
                     core/profile_admin.py (secrets.yml/engine.yml/
                     profile.yml/engine-personal.yml — merge одной ветки,
                     журнал data/profile-actions.log); ВСЕ PUT — под
                     CSRF-гвардом _same_site (как fetch_jd),
                     не-сайт-источник → 403, неизвестный ключ/борд → 400
  PUT /api/job/<key>/status — статус заявки каноническим писателем
                     core/tracker.py (set_status source='ui'); заявки нет
                     в трекере — строка создаётся (add_row с URL-маркером);
                     статус обязан быть из templates/states.yml; индекс НЕ
                     пересобирается — ленивая свежесть на следующем GET
  POST /api/action/scan|liveness — такты пульта: subprocess ядра
                     (core/scan.py / core/check_liveness.py), rate-limit
                     1/мин на действие, лог data/profile-actions.log +
                     stdout ребёнка → data/action-<имя>.log; гварды те же
                     (Host + CSRF), частый повтор → 429
  /api/captcha-queue — капча-очередь hh: events.jsonl waiting_human
                     (read-only, [{vid, status, title, ts}])

Запуск: python core/dashboard_api.py [порт]
"""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import isfinite
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core import evaluate
from core import profile_admin
from core import reindex
from core import tracker
from core.stats import funnel, velocity
from core.detect_reposts import find_clusters
from core.store import ScanHistory
from engine.core import bootstrap
from engine.core.events import Events

DIST = BASE / "dashboard" / "dist"
BUILD_HINT = "собери фронт: cd dashboard && npm run build"
# Локальные источники, которым эхается ACAO (security-фикс пуш-ревью):
# сам API (dist same-origin), dev/preview порты vite
ALLOWED_ORIGINS = {
    "http://127.0.0.1:8765", "http://localhost:8765",
    "http://127.0.0.1:5180", "http://localhost:5180",
    "http://127.0.0.1:4173", "http://localhost:4173",
}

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
    f = BASE / "data" / "pipeline.md"
    if not f.exists():  # чистый клон: data/ вне git (аудит C-5) — нули
        return {"pending": 0, "processed": 0}
    txt = f.read_text(encoding="utf-8")
    # uniq по URL-токену строки (аудит B2): дубли прогонов (наследие
    # B1 до чистки канона) не разносят счётчик
    pend = {m.group(1) for m in re.finditer(r"^- \[ \] (\S+)", txt, re.M)}
    done = {m.group(1) for m in re.finditer(r"^- \[x\] (\S+)", txt, re.M)}
    return {"pending": len(pend), "processed": len(done)}


def scan_stats() -> dict:
    """Счётчики ингеста. total/by_portal — по УНИКАЛЬНЫМ URL (аудит B2):
    дубли прогонов в scan-history — строка ≠ вакансия; per-статус внутри
    портала — тоже uniq (URL, хоть раз побывавший в статусе). statuses —
    построчно: наблюдения skipped_* легитимно множатся от прогона к
    прогону, uniq их смазал бы."""
    hist = ScanHistory(BASE / "data" / "scan-history.tsv")
    urls = set()
    by_portal = {}  # портал → {ключ: set(url)}: "total" + статусы
    by_day = Counter()
    statuses = Counter()
    for r in hist.rows:
        u = r.get("url") or ""
        p = r.get("portal") or "?"
        st = r.get("status") or "added"
        if u:
            urls.add(u)
            bp = by_portal.setdefault(p, {"total": set()})
            bp["total"].add(u)
            bp.setdefault(st, set()).add(u)
        statuses[st] += 1
        d = (r.get("first_seen") or "")[:10]
        if d:
            by_day[d] += 1
    portals = {p: {k: len(s) for k, s in c.items()}
               for p, c in by_portal.items()}
    days = [{"date": d, "count": n} for d, n in sorted(by_day.items())]
    return {"total": len(urls), "portals": portals,
            "statuses": dict(statuses), "by_day": days}


def _or_empty(fn):
    """Чистый клон (data/ вне git): отсутствующий канон — пустой
    результат, не 500 (аудит C-5; паттерн ledger_tail: у funnel под
    собой tracker._load_rows без exists-чека)."""
    try:
        return fn()
    except FileNotFoundError:
        return {}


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


# Кэш-политики статики dist (аудит C-13): ассеты vite несут хэш в имени —
# immutable на год; html ссылается на хэши и обязан перечитываться после
# пересборки, иначе закэшированная страница ведёт на несуществующие ассеты
# (белый экран до Ctrl+F5)
CACHE_ASSETS = "public, max-age=31536" + "000, immutable"  # год в секундах
CACHE_HTML = "no-cache"


def static_response(path: str, dist: Path | None = None):
    """Статика GET path из dashboard/dist.

    (200, bytes, content_type, cache_control) при попадании (cache_control
    — строка Cache-Control либо None); (404, dict, None, None) иначе — для
    «/» при несобранном dist в dict добавлен hint сборки. Выделено из
    обработчика для прямой проверки (validate, секция 40).
    """
    dist = DIST if dist is None else dist
    if not (dist / "index.html").is_file():
        err = {"error": f"нет роута {path}"}
        if path == "/":
            err["hint"] = BUILD_HINT
        return 404, err, None, None
    f = _dist_file(dist, path.lstrip("/"))
    if f is None:
        return 404, {"error": f"нет файла {path} в dashboard/dist"}, None, None
    cache = None
    if path.lstrip("/").startswith("assets/"):
        cache = CACHE_ASSETS
    elif f.suffix.lower() == ".html":
        cache = CACHE_HTML
    return 200, f.read_bytes(), CTYPES.get(f.suffix.lower(),
                                           "application/octet-stream"), cache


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


JOBS_PAGE = 24                                  # страница витрины (план)
_JOB_ROUTE = re.compile(r"^/api/job/([^/]+)$")  # параметрический роут карточки
# PUT-статус заявки и POST-такты пульта (спека 2026-11-29 pult-design)
_JOB_STATUS_ROUTE = re.compile(r"^/api/job/([^/]+)/status$")
CAPTCHA_TTL_DAYS = 7  # протухшая капча: вакансия закрыта, решать нечего

_ACTION_ROUTE = re.compile(r"^/api/action/([a-z_]+)$")
_CONVEYOR_ROUTE = re.compile(r"^/api/conveyor/(start|stop)$")

# Такты пульта: имя действия → скрипт от корня репо. Запуск — отдельным
# процессом (Popen, cwd=BASE), stdout/stderr ребёнка — data/action-<имя>.log
ACTIONS = {
    "scan": "core/scan.py",
    "liveness": "core/check_liveness.py",
    "wave_dry": ["core/wave.py", "5", "--dry"],
    "fetch_jds": ["core/fetch_jds.py", "30"],
    "auto_triage": ["core/auto_triage.py", "--rebuild-index"],
}
ACTION_MIN_PAUSE = 60.0            # rate-limit: не чаще 1/мин на действие
_ACTION_LAST: dict[str, float] = {}  # имя → monotonic-ts последнего запуска
_ACTION_LOCK = threading.Lock()    # check-and-set таймера атомарен


class RateLimited(Exception):
    """Действие уже запускалось в окне rate-limit (HTTP 429)."""

# Пользовательские группы статусов (план human-ui / rm-lang): ключ — имя
# группы для status= в /api/jobs и фронта, значение — внутренние коды
# (множество SQL IN). Инвентаризация кодов: SELECT DISTINCT status по
# боевой data/index.db (added, skipped_title) + все писатели канона —
# scan.py/check_liveness.py → scan-history.tsv (added, skipped_dup,
# skipped_expired, skipped_* из store.OBSERVATIONAL), reindex.
# _pipeline_rows → pipeline.md (pending, processed), templates/states.yml
# → applications.md (11 состояний; статус заявки каноничнее статуса
# скана). Каждый код индекса входит РОВНО в одну группу:
#   новая   — из скана/инбокса, оценки ещё нет (added, pending)
#   оценена — прошла оценку: отчёт или обработанный инбокс (evaluated,
#             processed)
#   отклик  — отклик отправлен (applied)
#   ответ   — работодатель вовлечён: ответ/этапы/оффер/найм (responded,
#             offer, hired) — оффер это успех, не «закрыта» (микрофикс
#             ревью волны)
#   ждёт    — «Ждёт тебя»: следующий шаг наш — присматриваемся, тестовое,
#             интервью (speculative, assessment, interview)
#   закрыта — терминальные негативные состояния (rejected/discarded/
#             skip) + скан-скипы skipped_*: воронку не продолжают
# Вне групп осознанно: статусы engine events.jsonl (captcha, need_human,
# blocked, anti_ai, …) — другой журнал, индексом не читается (reindex.
# _collect); появится такой код в jobs.status — он останется без группы,
# фильтр по нему по-прежнему работает точным матч status=<код>.
STATUS_GROUPS: dict[str, list[str]] = {
    "новая": ["added", "pending"],
    "оценена": ["evaluated", "processed"],
    "отклик": ["applied"],
    "ответ": ["responded", "offer", "hired"],
    "ждёт": ["speculative", "assessment", "interview"],
    "закрыта": ["rejected", "discarded", "skip",
                "skipped_title", "skipped_dup", "skipped_expired",
                "skipped_location", "skipped_age", "skipped_salary",
                "skipped_content", "skipped_no_apply"],
}


def _one(q: dict, name: str) -> str:
    """Первое значение query-параметра (нет/пусто → '').

    Строгий разбор: неизвестные параметры просто не читаются, пустые и
    мусорные значения трактуются как отсутствующие.
    """
    v = q.get(name)
    return v[0].strip() if v else ""


def _like(text: str) -> str:
    """LIKE-паттерн подстроки; %/_ экранируются (искать литерал, не маску)."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace(
        "_", "\\_") + "%"


def _fts_query(text: str) -> str:
    """FTS5-матч пользовательского запроса: токены кавычены + префикс-*.

    Кавычка внутри удваивается — операторы/скобки FTS становятся
    литералами, инъекция синтаксиса исключена: 'vue react' → "vue"* "react"*.
    Токены без единого словесного символа отбрасываются (пустая фраза —
    не валидный MATCH).
    """
    toks = [t for t in text.split() if re.search(r"\w", t)]
    return " ".join('"' + t.replace('"', '""') + '"*' for t in toks)


# Кэш отчётных ссылок (аудит C-12): _report_links зовёт каждый /api/jobs и
# /api/job/<key>, полный парсинг reports/*.md на запрос деградирует линейно
# по числу отчётов. Ключ — эффективный mtime каталога (максимум каталога и
# файлов — как reindex._src_mtime: правка файла на месте тоже ловится);
# смена mtime = перечитать
_REPORT_LINKS_CACHE: dict[tuple[str, float], dict[str, dict]] = {}


def _report_links(reports_dir: Path | None = None) -> dict[str, dict]:
    """job_key → свежайший отчёт {num, score, decision} (канон reports/).

    В индексе reports не несут job_key (связь отчёт↔вакансия живёт в URL
    файла), а витрине нужны и num, и has_report — читаем канон тем же
    парсером reindex.parse_report (прецедент: /api/scores), дедуп по
    номеру как в _report_rows. Результат кэшируется по mtime каталога
    (см. _REPORT_LINKS_CACHE); возвращённый словарь менять нельзя.
    """
    rd = BASE / "reports" if reports_dir is None else Path(reports_dir)
    stamp = reindex._src_mtime(rd)
    ckey = (str(rd), stamp)
    cached = _REPORT_LINKS_CACHE.get(ckey)
    if cached is not None:
        return cached
    out: dict[str, dict] = {}
    best: dict[str, tuple[str, str]] = {}  # key → (date, num) свежайшего
    seen: set[str] = set()
    for f in sorted(rd.glob("*.md")):
        r = reindex.parse_report(f)
        if r is None or len(f.stem.split("-", 2)) < 3 or not r["url"] \
                or r["num"] in seen:
            continue  # не отчёт / имя не по канону / дубль номера / нет URL
        seen.add(r["num"])
        key = reindex._keys(r["url"])[0]  # вывод ключа — общий с индексом
        # свежайший wins по (date, num); дата живёт в best, а не в выдаче
        # (контракт поля report: {num, score, decision} — нашёл C-12-тест:
        # прежнее cur["date"] падало KeyError на 2-м отчёте того же URL)
        if best.get(key) is None or (r["date"], r["num"]) > best[key]:
            best[key] = (r["date"], r["num"])
            out[key] = {"num": r["num"], "score": r["score"],
                        "decision": r["decision"]}
    if len(_REPORT_LINKS_CACHE) > 8:  # tmp-каталоги тестов не копятся
        for stale in list(_REPORT_LINKS_CACHE)[:-8]:
            _REPORT_LINKS_CACHE.pop(stale)
    _REPORT_LINKS_CACHE[ckey] = out
    return out


def jobs_list(q: dict, db_path: Path | None = None,
              reports_dir: Path | None = None) -> dict:
    """Витрина: {total, items} по jobs c фильтрами/поиском/пагинацией.

    portal — равенство; status — точный код ИЛИ имя группы STATUS_GROUPS
    (SQL IN, параметризованно); score_min — «>=»; q — FTS по JD-тексту
    (префикс-токены) + LIKE по титулу, при выключенном FTS — LIKE по
    title и jd_texts.raw; sort posted|score (мусор → posted), свежие
    сверху; page с 1, по JOBS_PAGE позиций. items — колонки jobs +
    has_jd (EXISTS) + has_report (URL-связь отчёта, _report_links).
    SQL параметризован; соединение короткоживущее (паттерн index_stats).
    """
    p = reindex.DB_PATH if db_path is None else Path(db_path)
    if not p.exists():  # чистый клон: базу создаст ensure_fresh запроса
        return {"total": 0, "items": []}
    where: list[str] = []
    params: list = []
    portal = _one(q, "portal")
    if portal:
        where.append("portal = ?")
        params.append(portal)
    status = _one(q, "status")
    if status:
        # список через запятую (view «Отклики»: отклик,ответ,ждёт) —
        # объединение групп; одиночное имя/код — прежнее поведение
        codes: list = []
        for part in status.split(","):
            part = part.strip()
            if not part:
                continue
            if part in STATUS_GROUPS:
                codes.extend(STATUS_GROUPS[part])
            else:
                codes.append(part)  # точный код
        if codes:
            where.append(f"status IN ({','.join('?' * len(codes))})")
            params.extend(codes)
    score_min = _one(q, "score_min")
    if score_min:
        try:
            sm = float(score_min)
        except ValueError:
            sm = None  # мусор — фильтра нет
        if sm is not None and not isfinite(sm):
            sm = None  # nan/inf — невалидный фильтр (NaN-байнд как NULL
        if sm is not None:              # отсёк бы всё; игнорируем как мусор)
            where.append("score >= ?")
            params.append(sm)
    q_text = _one(q, "q")
    try:  # кламп сверху: дикий page → OFFSET > 2^63 → OverflowError
        page = min(max(1, int(_one(q, "page"))), 100000)
    except ValueError:
        page = 1
    sort = _one(q, "sort")
    # свежесть = posted, при пустом posted — first_seen (аудит B5: ~44%
    # вакансий без даты публикации иначе тонут в конце витрины в
    # случайном порядке sha1-ключей)
    fresh = "COALESCE(NULLIF(posted, ''), first_seen) DESC"
    order = (f"score DESC, {fresh}, job_key" if sort == "score"
             else f"applied_at DESC, {fresh}, job_key"
             if sort == "applied"
             else f"{fresh}, job_key")
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    try:
        fts_on = False
        if q_text:
            meta = dict(con.execute("SELECT key, value FROM meta"))
            fts_on = meta.get("fts") == "1"
        if q_text:
            # запрос матчит и идентификаторы: номер hh находит карточку
            # по job_key, компания — по company (находка 01.12: боевой
            # отклик есть, а поиск по vid из events карточку не находил)
            ident = "job_key LIKE ? ESCAPE '\\' OR company LIKE ? ESCAPE '\\'"
            idp = [_like(q_text), _like(q_text)]
            fq = _fts_query(q_text) if fts_on else ""
            if fq:
                where.append(
                    "(job_key IN (SELECT jd_texts.job_key FROM jd_fts JOIN "
                    "jd_texts ON jd_texts.rowid = jd_fts.rowid WHERE "
                    "jd_fts MATCH ?) OR title LIKE ? ESCAPE '\\' OR "
                    + ident + ")")
                params += [fq, _like(q_text)] + idp
            elif fts_on:  # все токены мусорные — остаётся титул
                where.append("(title LIKE ? ESCAPE '\\' OR " + ident + ")")
                params += [_like(q_text)] + idp
            else:  # сборка без FTS5: LIKE по титулу и сырому JD
                where.append("(title LIKE ? ESCAPE '\\' OR job_key IN "
                             "(SELECT job_key FROM jd_texts WHERE raw LIKE ?"
                             " ESCAPE '\\') OR " + ident + ")")
                params += [_like(q_text), _like(q_text)] + idp
        wsql = (" WHERE " + " AND ".join(where)) if where else ""
        total = con.execute("SELECT COUNT(*) FROM jobs" + wsql,
                            params).fetchone()[0]
        rows = con.execute(
            f"SELECT {','.join(reindex.JOBS_COLS)},"
            "EXISTS(SELECT 1 FROM jd_texts WHERE jd_texts.job_key = "
            f"jobs.job_key) FROM jobs{wsql} ORDER BY {order} "
            "LIMIT ? OFFSET ?", (*params, JOBS_PAGE, (page - 1) * JOBS_PAGE)
        ).fetchall()
    finally:
        con.close()
    links = _report_links(reports_dir)
    items = []
    for r in rows:
        it = dict(zip(reindex.JOBS_COLS, r[:len(reindex.JOBS_COLS)]))
        it["has_jd"] = bool(r[len(reindex.JOBS_COLS)])
        it["has_report"] = r[0] in links
        items.append(it)
    return {"total": total, "items": items}


def job_detail(job_key: str, q: dict, db_path: Path | None = None,
               reports_dir: Path | None = None) -> dict | None:
    """Полная карточка вакансии; None — ключа нет в индексе.

    jd_text — из jd_texts либо (fetch_jd=1 и текста нет) SSR-тега общим
    швом evaluate.fetch_jd_to_archive: архив в jds/, текст в ответе,
    jd_fetched:true; сеть недоступна/пусто → jd_text:null, jd_fetched:
    false, API не падает. timeline — события ledger по tracker_num
    (номер мапится на вакансию маркером hh:vid/rabota:vid при сборке
    индекса). report — {num, score, decision} свежайшего отчёта.
    """
    p = reindex.DB_PATH if db_path is None else Path(db_path)
    if not p.exists():
        return None
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            f"SELECT {','.join(reindex.JOBS_COLS)} FROM jobs "
            "WHERE job_key = ?", (job_key,)).fetchone()
        if row is None:
            return None
        job = dict(zip(reindex.JOBS_COLS, row))
        jd = con.execute("SELECT raw FROM jd_texts WHERE job_key = ?",
                         (job_key,)).fetchone()
        jd_text = jd[0] if jd else None
        timeline = []
        if job["tracker_num"]:
            timeline = [{"date": d, "from": f, "to": t, "source": s}
                        for d, f, t, s in con.execute(
                            "SELECT date, from_st, to_st, source FROM events "
                            "WHERE num = ? ORDER BY date, rowid",
                            (job["tracker_num"],))]
    finally:
        con.close()
    jd_fetched = False
    if not jd_text and _one(q, "fetch_jd") == "1" and job["url"]:
        try:  # метаданные вакансии — в заголовок архива (не '?')
            txt = evaluate.fetch_jd_to_archive(
                job["url"], company=job["company"], title=job["title"],
                posted=job["posted"] or "?")
        except Exception:  # сеть недоступна — витрина не падает
            txt = None
        if txt:
            jd_text = txt
            jd_fetched = True
    # письмо, реально ушедшее работодателю (канон data/letters/ из
    # engine/hh_worker: «какое сопроводительное было написано»)
    letter = None
    hm = re.match(r"^hh:(\d+)$", job_key)
    if hm:
        lp = BASE / "data" / "letters" / f"hh-{hm.group(1)}.md"
        if lp.is_file():
            letter = lp.read_text(encoding="utf-8")
    job.update(jd_text=jd_text, jd_fetched=jd_fetched,
               report=_report_links(reports_dir).get(job_key),
               letter=letter, timeline=timeline)
    return job


def put_profile_creds(body: dict) -> dict:
    """PUT /api/profile/creds {key, value} → {ok, masked}.

    Полное значение проходит только память запроса → secrets.yml;
    в ответе — маска нового значения. Пустое value = удалить ключ.
    """
    key, value = body.get("key"), body.get("value")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("creds: key — непустая строка")
    if not isinstance(value, str):
        raise ValueError("creds: value — строка (пустая = удалить ключ)")
    return profile_admin.put_cred(key.strip(), value)


def put_profile_boards(body: dict) -> dict:
    """PUT /api/profile/boards {id, enabled} → {ok}."""
    pid, enabled = body.get("id"), body.get("enabled")
    if not isinstance(pid, str) or not pid.strip():
        raise ValueError("boards: id — непустая строка")
    if not isinstance(enabled, bool):
        raise ValueError("boards: enabled — bool (true/false)")
    return profile_admin.put_board(pid.strip(), enabled)


def put_profile_queries(body: dict) -> dict:
    """PUT /api/profile/queries {board, queries: [str]} → {ok}."""
    board, queries = body.get("board"), body.get("queries")
    if not isinstance(board, str) or not board.strip():
        raise ValueError("queries: board — непустая строка")
    if not isinstance(queries, list):
        raise ValueError("queries: список строк (строка = запрос)")
    return profile_admin.put_queries(board.strip(), queries)


def put_profile_candidate(body: dict) -> dict:
    """PUT /api/profile/candidate {field, value} → {ok}.

    Whitelist и валидация — profile_admin.put_candidate (name/city/
    salary_floor/remote_only → profile.yml; tg/phone → engine-personal).
    """
    field, value = body.get("field"), body.get("value")
    if not isinstance(field, str) or not field.strip():
        raise ValueError("candidate: field — непустая строка")
    return profile_admin.put_candidate(field.strip(), value)


def put_profile_threshold(body: dict) -> dict:
    """PUT /api/profile/threshold {apply} → {ok, apply}: порог отбора.

    Гварды и запись — profile_admin.put_threshold (3.5–4.5, порядок
    порогов не ломаем); гейты перечитывают на каждом такте.
    """
    return profile_admin.put_threshold(body.get("apply"))


def put_job_status(job_key: str, body: dict,
                   db_path: Path | None = None) -> dict | None:
    """PUT /api/job/<key>/status {status, note} → {ok, num, status}.

    Канонический писатель — core/tracker.py: заявки с tracker_num меняем
    set_status'ом (source='ui'), вакансии без заявки заводим add_row'ом
    (URL-маркер в Notes сшьёт строку с индексом при пересборке). Статус —
    только из templates/states.yml. None — ключа нет в индексе (→ 404).
    Индекс сознательно НЕ пересобираем: ленивая свежесть ближайшего GET
    подхватит изменившийся applications.md.
    """
    status = body.get("status")
    states = tracker._states()
    if not isinstance(status, str) or status not in states:
        raise ValueError(f"неканонический статус {status!r}; "
                         f"канон: {list(states)}")
    note = body.get("note") or ""
    if not isinstance(note, str):
        raise ValueError("note — строка")
    note = note.strip()[:300]
    p = reindex.DB_PATH if db_path is None else Path(db_path)
    if not p.exists():  # чистый клон без индекса — заявки заводить нечем
        return None
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT tracker_num, title, company, url, score FROM jobs "
            "WHERE job_key = ?", (job_key,)).fetchone()
    finally:
        con.close()
    if row is None:
        return None
    tracker_num, title, company, url, score = row
    num = str(tracker_num or "").strip()
    if num.isdigit():
        num = int(num)
    else:
        # вакансия ещё не заведена в трекер: строка создаётся каноническим
        # писателем (source='ui' → стартовый статус evaluated, который
        # следующим же set_status'ом переводится в целевой)
        num = tracker.add_row(
            company or title or job_key, title or "—",
            f"{score:g}/5" if isinstance(score, (int, float)) else "—",
            "ui", url=url or "")
    if not tracker.set_status(num, status, source="ui", note=note):
        raise ValueError(f"заявки #{num} нет в трекере — индекс протух; "
                         "открой карточку ещё раз и повтори")
    return {"ok": True, "num": num, "status": status}


def start_action(name: str, base: Path | None = None) -> dict:
    """POST /api/action/<name> → {started, pid}: такт пульта отдельным
    процессом (спека pult-design: скан/актуальность — длинные, API не
    ждёт). Rate-limit 1/мин на действие (модульный таймер под локом),
    запуск пишется в журнал data/profile-actions.log, вывод ребёнка —
    data/action-<имя>.log (append). Неизвестное действие → KeyError →404.
    """
    script = ACTIONS.get(name)
    if script is None:
        raise KeyError(name)
    now = time.monotonic()
    with _ACTION_LOCK:
        if now - _ACTION_LAST.get(name, 0.0) < ACTION_MIN_PAUSE:
            raise RateLimited(f"«{name}» уже запускался — не чаще "
                              "1 раза в минуту")
        _ACTION_LAST[name] = now
    root = BASE if base is None else Path(base)
    out = root / "data" / f"action-{name}.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    # script: str (одиночный) или list (команда с аргументами)
    if isinstance(script, list):
        cmd = [sys.executable] + [str(root / script[0])] + script[1:]
    else:
        cmd = [sys.executable, str(root / script)]
    with out.open("a", encoding="utf-8") as log:
        proc = subprocess.Popen(cmd,
                                cwd=str(root), stdout=log,
                                stderr=subprocess.STDOUT)
    profile_admin._log_action(root, "action", f"{name} started "
                                              f"pid={proc.pid}")
    return {"started": True, "pid": proc.pid}


def captcha_queue(events_path: Path | None = None) -> list:
    """Капча-очередь hh: events.jsonl → waiting_human, только чтение
    (локов нет — журнал append-only, читаем строку за строкой). Семантика
    движка (engine.core.events): last-wins по vid среди статусов
    need_human/blocked/captcha/anti_ai, платформа — hh.

    Протухшие (старше CAPTCHA_TTL_DAYS, директива 05.12): вакансия
    давно закрыта, решать нечего — в очередь «Ждут тебя» не попадают,
    считаются отдельно (stale), чтобы витрина не врала мёртвым грузом.
    Правило то же, что у демона (_captcha_queue_len)."""
    from datetime import datetime, timedelta
    p = bootstrap.EVENTS_PATH if events_path is None else Path(events_path)
    if not p.exists():  # чистый клон — очередь пуста, файл не создаём
        return [], []
    horizon = datetime.now() - timedelta(days=CAPTCHA_TTL_DAYS)
    fresh, stale = [], []
    for r in Events(p).waiting_human("hh"):
        row = {"vid": str(r.get("vid") or ""), "status": r.get("status")
               or "", "title": r.get("title") or "", "ts": r.get("ts") or ""}
        try:
            is_stale = datetime.strptime(row["ts"] or "",
                                         "%Y-%m-%d %H:%M:%S") <= horizon
        except ValueError:
            is_stale = False  # кривая дата — считаем живой (безопаснее)
        (stale if is_stale else fresh).append(row)
    return fresh, stale


def captcha_queue_payload(events_path: Path | None = None) -> dict:
    fresh, stale = captcha_queue(events_path)
    return {"queue": fresh, "stale": len(stale)}


def today_counts(base: Path | None = None) -> dict:
    """«Сегодня» для полосы монитора: боевые отклики за сегодня (из
    events.jsonl) и новые вакансии за сегодня (индекс first_seen)."""
    import time as _t
    root = BASE if base is None else Path(base)
    today = _t.strftime("%Y-%m-%d")
    applied = 0
    ev = root / "data" / "events.jsonl"
    if ev.exists():
        for line in ev.read_text(encoding="utf-8").splitlines():
            if f'"ts": "{today}' in line and '"event": "applied"' in line:
                applied += 1
    new_jobs = 0
    try:
        con = sqlite3.connect(
            f"file:{(root / 'data' / 'index.db').as_posix()}?mode=ro",
            uri=True)
        try:
            new_jobs = con.execute(
                "SELECT COUNT(*) FROM jobs WHERE first_seen LIKE ?",
                (today + "%",)).fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        pass
    return {"applied": applied, "new_jobs": new_jobs}


_WATCHDOG_LAST = {"t": 0.0}
_WATCHDOG_COOLDOWN = 300  # с: анти-флап — не чаще подъёма в 5 минут


def conveyor_state() -> dict:
    """Статус демона автоконвейера (core/conveyor_loop.py): data/
    conveyor-state.json + проверка живости pid. Демона не было — честный
    «остановлен» с подсказкой запуска; pid протух — «умер».

    Чистое чтение, без побочных эффектов (security-ревью 05.12:
    GET-роут не должен спавнить процессы — иначе csrf-стрелка <img>
    поднимает демонов; авто-подъём живёт в серверном потоке
    _watchdog_loop, с общим бюджетом rate-limit кнопки).
    """
    p = BASE / "data" / "conveyor-state.json"
    st = {"running": False,
          "note": "демон не запускался — python core/conveyor_loop.py"}
    if p.exists():
        try:
            st.update(json.loads(p.read_text(encoding="utf-8")))
        except ValueError:
            pass
    if st.get("running"):
        st.pop("note", None)  # подсказка «не запускался» не нужна живому
    pid = st.get("pid")
    if st.get("running") and isinstance(pid, int):
        from core.procutil import pid_alive  # os.kill на Windows лжёт/убивает
        if not pid_alive(pid):
            st["running"] = False
            st["note"] = "процесс демона умер — смотри data/conveyor-state.json"
    return st


def _watchdog_loop() -> None:
    """Серверный поток-сторож (rm-daemon-watchdog): раз в минуту
    смотрит state; «работает» + мёртвый pid → авто-подъём.

    Подъём — под _ACTION_LOCK с общим бюджетом _ACTION_LAST['conveyor']
    (кнопка и сторож делят rate-limit, двойной спавн исключён),
    кулдаун 5 мин против флапа, факт подъёма — в журнал пульта.
    """
    import time as _time
    while True:
        _time.sleep(60)
        try:
            st = conveyor_state()
            if st.get("running"):
                continue  # жив — не трогаем
            # «работает» в файле, но мёртв — state уже сказал «умер»;
            # поднимаем только если демон РАНЕЕ работал (pid в файле)
            raw = json.loads(
                (BASE / "data" / "conveyor-state.json")
                .read_text(encoding="utf-8")) \
                if (BASE / "data" / "conveyor-state.json").exists() else {}
            if not (raw.get("running") and raw.get("pid")):
                continue  # никогда не запускался/остановлен руками
            with _ACTION_LOCK:
                now = _time.monotonic()
                if now - _ACTION_LAST.get("conveyor", 0.0) \
                        < ACTION_MIN_PAUSE \
                        or now - _WATCHDOG_LAST["t"] < _WATCHDOG_COOLDOWN:
                    continue
                _ACTION_LAST["conveyor"] = now
                _WATCHDOG_LAST["t"] = now
            r = conveyor_start()
            if r.get("started"):
                profile_admin._log_action(
                    BASE, "watchdog",
                    f"daemon auto-restart pid={r.get('pid')}")
        except Exception:
            pass  # сторож не роняет сервер


def conveyor_start(base: Path | None = None) -> dict:
    """POST /api/conveyor/start — кнопка «включить всё»: поднимает демона
    автоконвейера (бой: скан→JD→триаж→волны→чаты, цикл каждые 40 мин).
    Двойной старт отклоняем по живому pid из state-файла."""
    from core.procutil import pid_alive
    root = BASE if base is None else Path(base)
    st = conveyor_state()
    if st.get("running") and pid_alive(st.get("pid")):
        return {"started": False, "pid": st.get("pid"),
                "note": "уже работает"}
    out = root / "data" / "conveyor-loop.log"
    with out.open("a", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [sys.executable, str(root / "core" / "conveyor_loop.py")],
            cwd=str(root), stdout=log, stderr=subprocess.STDOUT)
    profile_admin._log_action(root, "conveyor", f"start pid={proc.pid}")
    return {"started": True, "pid": proc.pid}


def conveyor_stop(base: Path | None = None) -> dict:
    """POST /api/conveyor/stop — мягкий стоп: стоп-флаг, демон дочитывает
    текущий шаг (волна с паузами длинная) и сам гасит state. Мёртвый
    демон — просто честно говорим «не работал»."""
    from core.procutil import pid_alive
    root = BASE if base is None else Path(base)
    st = conveyor_state()
    if not st.get("running") or not pid_alive(st.get("pid")):
        return {"stopped": False, "note": "не работал"}
    flag = root / "data" / "conveyor-stop.flag"
    flag.write_text(str(st.get("pid")), encoding="utf-8")
    profile_admin._log_action(root, "conveyor",
                              f"stop-flag pid={st.get('pid')}")
    return {"stopped": True, "note": "останавливаем — текущий шаг "
                                     "дочитается и демон выйдет"}


def reply_drafts_payload(base: Path | None = None) -> list:
    """GET /api/reply-drafts — черновики ответов работодателям
    (lib/chat_reply: интент последнего сообщения → шаблон из
    engine-personal). Система готовит, человек отправляет — авто-
    отправка за отдельным тумблером (security-рулинг)."""
    from lib.chat_reply import drafts
    return drafts(chats_payload(base).get("chats") or [])


def chats_payload(base: Path | None = None) -> dict:
    """GET /api/chats — переговоры и чаты hh из data/reply-candidates.json
    (собирает core/chat_adapter.py в цикле демона). Только чтение."""
    root = BASE if base is None else Path(base)
    p = root / "data" / "reply-candidates.json"
    if not p.exists():
        return {"negotiations": [], "chats": []}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {"negotiations": [], "chats": []}
    if isinstance(d, list):  # легаси-формат
        d = {"chats": d}
    negs = d.get("negotiations") or []
    chats = d.get("chats") or []
    return {
        "negotiations": [{k: n.get(k) or "" for k in
                          ("vacancy_title", "company", "date_text",
                           "status_tag_text", "status", "has_chat_link")}
                         for n in negs],
        "chats": [{"company": c.get("company") or "",
                   "role": c.get("role") or "",
                   "text": c.get("text") or "",
                   "date": c.get("date") or ""} for c in chats],
    }


PUT_ROUTES = {
    "/api/profile/creds": put_profile_creds,
    "/api/profile/boards": put_profile_boards,
    "/api/profile/queries": put_profile_queries,
    "/api/profile/candidate": put_profile_candidate,
    "/api/profile/threshold": put_profile_threshold,
}


def ghosts_payload() -> dict:
    """Оба списка репост-кластеров (аудит B6): «clusters» — зеркальный
    проход (HOST_FOLDS, прежнее поле — совместимость), «title_clusters» —
    титульный без фолдов; scan-history читается один раз на запрос."""
    found = find_clusters()
    return {"clusters": found["clusters"],
            "title_clusters": found["title_clusters"]}


def build_routes() -> dict:
    return {
        "/api/profile": lambda q: profile_admin.read_profile(),
        "/api/jobs": lambda q: jobs_list(q),
        "/api/status-groups": lambda q: {"groups": STATUS_GROUPS},
        "/api/overview": lambda q: {
            "funnel": _or_empty(funnel), "velocity": _or_empty(velocity),
            "pipeline": pipeline_counts(), "scan": {
                "total": scan_stats()["total"],
                "statuses": scan_stats()["statuses"]},
            "triage": triage_counts(),
            "reports": len(report_summaries()),
            "followups_due": len(tracker.due_followups()),
            "ghost_clusters": len(find_clusters()["clusters"]),
            "today": today_counts(),
        },
        "/api/sources": lambda q: scan_stats(),
        "/api/scans": lambda q: {"by_day": scan_stats()["by_day"]},
        "/api/scores": lambda q: {"reports": report_summaries()},
        "/api/ghosts": lambda q: ghosts_payload(),
        "/api/followups": lambda q: {"due": tracker.due_followups()},
        "/api/events": lambda q: {"events": ledger_tail()},
        "/api/index/stats": lambda q: index_stats(),
        "/api/captcha-queue": lambda q: captcha_queue_payload(),
        "/api/conveyor-state": lambda q: conveyor_state(),
        "/api/chats": lambda q: chats_payload(),
        "/api/reply-drafts": lambda q: {"drafts": reply_drafts_payload()},
    }


class Handler(BaseHTTPRequestHandler):
    routes = build_routes()

    def _stream_events(self):
        """GET /api/stream — Server-Sent Events: живые обновления без
        поллинга фронта (директива «через сокет» — SSE: однонаправленный
        стрим поверх того же stdlib-сервера, WebSocket тут не нужен).
        Сервер дозорит файлы (state демона, журнал событий, индекс,
        переговоры) каждые 2 с; изменение → событие «refresh» со списком
        ИМЕННО изменившихся файлов и sig-отпечатком: фронт дедуплицирует
        по sig (реконнект не плодит события) и перечитывает только то,
        чей файл менялся. Клиент ушёл (BrokenPipe) или 10 мин — коннект
        закрыт, EventSource переподключится сам."""
        import time as _t
        self.send_response(200)
        self.send_header("Content-Type",
                         "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        watch = [BASE / "data" / n for n in
                 ("conveyor-state.json", "events.jsonl",
                  "reply-candidates.json", "index.db")]
        fp: dict[str, tuple] = {}
        loops = 0
        try:
            self.wfile.write(b": ops-stream\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return
        while loops < 300:  # ~10 мин, потом клиент сам переподключится
            try:
                changed = []
                for p in watch:
                    if not p.exists():
                        fp.pop(p.name, None)
                        continue
                    st = (p.stat().st_mtime_ns, p.stat().st_size)
                    if fp.get(p.name) != st:
                        fp[p.name] = st
                        changed.append(p.name)
                if changed:  # имя файла в событии: фронт решает, что чистить
                    payload = json.dumps(
                        {"type": "refresh", "changed": changed,
                         "sig": "|".join(f"{k}:{v}" for k, v in
                                         sorted(fp.items()))},
                        ensure_ascii=False)
                    self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                    self.wfile.flush()
                elif loops % 10 == 0:  # keepalive ~20 с
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                _t.sleep(2)
                loops += 1
            except (BrokenPipeError, ConnectionResetError, OSError):
                return  # клиент закрыл вкладку — тихо освобождаем тред

    def do_GET(self):
        u = urlsplit(self.path)
        path = u.path.rstrip("/") or "/"
        q = parse_qs(u.query)
        try:
            if not self._host_ok():  # DNS-rebinding: режем до любых роутов
                self._send(403, {"error": "Host не 127.0.0.1/localhost —"
                                         " запрос отклонён"})
                return
            if path == "/api/stream":
                self._stream_events()
                return
            fn = self.routes.get(path)
            if fn:
                warn = _ensure_index()  # ленивая свежесть перед /api/*
                body = fn(q)
                if warn and isinstance(body, dict):
                    body["index_warning"] = warn  # деградация, не падение
                self._send(200, body)
                return
            m = _JOB_ROUTE.match(path)
            if m:  # /api/job/<job_key> — параметрический роут витрины
                key = unquote(m.group(1))
                # fetch_jd — меняющее состояние действие (SSR-фетч борда
                # + запись в jds/): CSRF-гвард пуш-ревью. Браузер честного
                # UI шлёт Sec-Fetch-Site: same-origin и Origin из
                # ALLOWED_ORIGINS; <img>-стрелка чужого сайта — cross-site
                if _one(q, "fetch_jd") == "1" and not self._same_site():
                    self._send(403, {
                        "error": "fetch_jd отклонён: кросс-сайтовый "
                                 "запрос (CSRF-гвард)"})
                    return
                warn = _ensure_index()
                body = job_detail(key, q)
                if body is None:
                    self._send(404, {"error": f"нет вакансии {key}"})
                    return
                if warn:
                    body["index_warning"] = warn
                self._send(200, body)
                return
            code, payload, ctype, cache = static_response(path)
            if ctype is not None:  # собранный фронт: файл из dist
                self._send_file(code, payload, ctype, cache)
            else:
                self._send(code, payload)
        except Exception as e:  # дашборд не должен падать молча
            self._send(500, {"error": str(e)[:200]})

    def do_PUT(self):
        """Правки профиля (creds/boards/queries/candidate) и статусов
        заявок — меняют файлы на диске, поэтому ВСЕ PUT под CSRF-гвардом
        _same_site (как fetch_jd): кросс-сайтовая стрелка чужого сайта →
        403 до чтения тела. Host-гвард _host_ok — первый рубеж, как в GET."""
        if not self._host_ok():
            self._send(403, {"error": "Host не 127.0.0.1/localhost —"
                                      " запрос отклонён"})
            return
        path = urlsplit(self.path).path.rstrip("/") or "/"
        m = _JOB_STATUS_ROUTE.match(path)
        fn = None if m else PUT_ROUTES.get(path)
        if fn is None and m is None:
            self._send(404, {"error": f"нет роута {path}"})
            return
        if not self._same_site():
            self._send(403, {"error": "CSRF-гвард: кросс-сайтовый "
                                      "запрос отклонён"})
            return
        try:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            raw = self.rfile.read(length) if length > 0 else b""
            body = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(body, dict):
                raise ValueError("тело запроса — JSON-объект")
            if m:  # /api/job/<key>/status — параметрический роут
                res = put_job_status(unquote(m.group(1)), body)
                if res is None:
                    key = unquote(m.group(1))
                    self._send(404, {"error": f"нет вакансии {key}"})
                else:
                    self._send(200, res)
            else:
                self._send(200, fn(body))
        except ValueError as e:  # валидация/JSON → 400 (неизвестный ключ
            self._send(400, {"error": str(e)[:200]})  # и борд — здесь же)
        except Exception as e:  # прочее (диск/права) — не молча
            self._send(500, {"error": str(e)[:200]})

    def do_POST(self):
        """Такты пульта (POST /api/action/scan|liveness): subprocess ядра
        с rate-limit 1/мин. Гварды те же, что у PUT — Host первым рубежом,
        затем CSRF до чтения тела; тело не разбирается, но вычитывается
        (keep-alive). Неизвестное действие → 404, частый повтор → 429."""
        if not self._host_ok():
            self._send(403, {"error": "Host не 127.0.0.1/localhost —"
                                      " запрос отклонён"})
            return
        path = urlsplit(self.path).path.rstrip("/") or "/"
        m = _ACTION_ROUTE.match(path)
        cv = _CONVEYOR_ROUTE.match(path)
        if (m is None or unquote(m.group(1)) not in ACTIONS) and cv is None:
            self._send(404, {"error": f"нет роута {path}"})
            return
        if not self._same_site():
            self._send(403, {"error": "CSRF-гвард: кросс-сайтовый "
                                      "запрос отклонён"})
            return
        try:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > 0:
                self.rfile.read(length)
            if cv is not None:  # /api/conveyor/start|stop — кнопка «всё»
                fn = (conveyor_start if cv.group(1) == "start"
                      else conveyor_stop)
                now = time.monotonic()
                with _ACTION_LOCK:
                    if now - _ACTION_LAST.get("conveyor", 0.0) \
                            < ACTION_MIN_PAUSE:
                        raise RateLimited("конвейер: не чаще раза в минуту")
                    _ACTION_LAST["conveyor"] = now
                self._send(200, fn())
                return
            self._send(200, start_action(unquote(m.group(1))))
        except RateLimited as e:  # rate-limit → 429, не 400/500
            self._send(429, {"error": str(e)[:200]})
        except Exception as e:  # прочее (спавн/диск) — не молча
            self._send(500, {"error": str(e)[:200]})

    def do_OPTIONS(self):
        """CORS-предзапрос (аудит C-2): allowlist-источнику — эхо ACAO +
        разрешённые методы/заголовки (браузер иначе не пустит PUT/POST из
        vite preview); чужому Origin — 204 БЕЗ ACAO: сам ответ безвреден,
        а последующий кросс-сайтовый запрос браузер не пропустит."""
        origin = self.headers.get("Origin", "")
        self.send_response(204)
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods",
                             "GET, PUT, POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False,
                          default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type",
                         "application/json; charset=utf-8")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, code: int, body: bytes, ctype: str,
                   cache_control: str | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if cache_control:  # аудит C-13: ассеты immutable, html — no-cache
            self.send_header("Cache-Control", cache_control)
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _cors(self):
        """ACAO только для известных локальных источников (security-фикс
        пуш-ревью: '*' открывал API любому сайту в браузере). Dist
        раздаётся этим же сервером (same-origin, заголовок не нужен);
        dev/preview-порты vite — точечным эхом Origin."""
        origin = self.headers.get("Origin", "")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _same_site(self) -> bool:
        """Истинность источника запроса для меняющих состояние действий:
        Sec-Fetch-Site отсутствует (curl/CLI/тест-стаб) или same-origin/
        same-site; Origin, если браузер его прислал, — из ALLOWED_ORIGINS."""
        hs = getattr(self, "headers", None)
        if hs is None:
            return True
        sfs = (hs.get("Sec-Fetch-Site") or "").strip()
        if sfs and sfs not in ("same-origin", "same-site", "none"):
            return False
        origin = (hs.get("Origin") or "").strip()
        return not origin or origin in ALLOWED_ORIGINS

    def _host_ok(self) -> bool:
        """Host-гвард (анти DNS-rebinding, аудит C-3): страница атакующего
        с A-записью на 127.0.0.1 приходит с Host её домена — пропускаем
        только 127.0.0.1/localhost (порт любой: сервер можно поднять и не
        на 8765). Отсутствующий Host (HTTP/1.0/CLI-стаб) — пропускаем:
        ребайндинг живёт только в браузере, а тот Host шлёт всегда."""
        hs = getattr(self, "headers", None)
        if hs is None:
            return True
        host = (hs.get("Host") or "").strip().lower()
        if not host:
            return True
        hostname = host.rsplit(":", 1)[0]  # [::1]:8765 → не пропустится
        return hostname in ("127.0.0.1", "localhost")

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
    import threading
    threading.Thread(target=_watchdog_loop, daemon=True,
                      name="conveyor-watchdog").start()
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
