# SQLite-индекс — план внедрения

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development (или executing-plans). Шаги — чекбоксами.

**Goal:** Быстрый производный индекс `data/index.db` поверх файлового канона для карточек/фильтров/поиска — врайтеры не меняются, дрейф невозможен архитектурно (ленивый reindex по mtime).

**Architecture:** files (canon) → core/reindex.py (полная пересборка) → SQLite → dashboard_api (ленивая проверка свежести перед чтением). FTS5 с зондом, LIKE-fallback. Плюс: dashboard_api раздаёт собранный dashboard/dist (другу достаточно Python).

**Tech Stack:** stdlib sqlite3 (Python 3.14+), ноль новых зависимостей.

**Spec:** решение зафиксировано в карте архитектуры v2 (dashboard/src/architecture/mapData.js, DECISIONS 2026-11-27) + журнал этой сессии.

## Global Constraints

- Файлы — канон; индекс ВСЕГДА пересобираем из файлов (удаление index.db безопасно).
- Врайтеры (scan/tracker/evaluate/check_liveness) НЕ трогаем.
- data/index.db — gitignored (data/ уже в .gitignore).
- Чистый клон: reindex не падает без data-файлов (пустая база), API работает.
- Никаких личных данных в коде/схеме (аудит прежний).
- Полный `python validate.py` зелёный перед сдачей (включая новый секции).

## Task 1: core/reindex.py — схема и пересборка

**Files:** Create `core/reindex.py`; Test: validate.py (секция 39 t_reindex)

**Interfaces:**
- `DB_PATH = ROOT/data/index.db` (через core/store.py ROOT или свой BASE)
- `SOURCES: dict[str, Path]` — pipeline.md, scan-history.tsv, triage-log.tsv, liveness-checks.tsv, applications.md, status-log.tsv, reports/, jds/
- `rebuild(db_path: Path = DB_PATH) -> dict` — полная пересборка (DELETE + INSERT в транзакции); возвращает статистику {jobs, jd_texts, events, reports, fts: bool}
- `staleness(db_path: Path = DB_PATH) -> list[str]` — имена источников, чей mtime новее meta.build_stamp
- `ensure_fresh(db_path: Path = DB_PATH) -> bool` — True если пересобрал
- Схема: `jobs(job_key TEXT PK, url, title, company, portal, posted, first_seen, salary TEXT, status, score REAL, decision, tracker_num, hh_id)`, `jd_texts(job_key PK, raw TEXT)`, `jd_fts` (FTS5, content=jd_texts) ЕСЛИ зонд прошёл — иначе meta.like_fallback=1, поиск через LIKE, `events(num, date, from_st, to_st, source)`, `reports(num PK, slug, date, score, decision, file)`, `meta(key, value)` + build_stamp/исходные mtimes
- Парсеры переиспользуют существующие: core/store.py (ScanHistory, Pipeline), core/tracker.py (_load_rows), отчёты — как dashboard_api.report_summaries() (вынеси в переиспользуемую функцию или импортируй)
- CLI: `python core/reindex.py [--db PATH]` — пересборка + печать статистики

- [ ] Секция 39 (RED): на синтетических fixture-файлах (tmp-каталог с мини pipeline/tracker/report) — rebuild даёт ожидаемые строки (jobs с hh:vid ключом, score из Machine Summary, events из ledger); повторный rebuild — идемпотентен (счётчики и контрольная сумма содержимого равны); пустой набор файлов — не падает
- [ ] Реализация, GREEN
- [ ] Коммит `core/reindex.py validate.py`

## Task 2: API-ленивость + dist-раздача

**Files:** Modify `core/dashboard_api.py`; Test: validate.py (секция 40 t_index_api)

**Interfaces:**
- При старте и перед обработкой /api/*: `reindex.ensure_fresh()` (дёшево при свежей — только mtime-проверка)
- GET / → раздаёт `dashboard/dist/index.html` (и статику dist/) ЕСЛИ собрано; иначе прежнее поведение + подсказка «собери: cd dashboard && npm run build»
- /api/index/stats — статистика индекса (jobs/jd/fts) для диагностики

- [ ] Секция 40 (RED): ensure_fresh возвращает True при протухшем mtime (tmp-фикстура); после rebuild — False; dist-гейт: без dist/ — подсказка (проверь чтением кода/вызовом), с dist/ — отдаёт index.html (tmp-каталог с файлом)
- [ ] Реализация, GREEN; смоук: python core/dashboard_api.py стартует (запусти и заверши)
- [ ] Коммит

## Task 3: Финал

- [ ] Полный validate ×2 зелёный
- [ ] Реальный прогон: python core/reindex.py на боевых данных (621+ вакансий) — статистика в отчёт
- [ ] Карта: rm-db описание дополнить «выполнено», version bump — отдельный мини-коммит
- [ ] Пуш-гейт: t_push_audit + ручной греп → push feature/sqlite-index

## Review Focus (тесты уже в задачах)

1. Дрейф: mtime-механика ловит КАЖДЫЙ источник (включая jds/ newest file)
2. Чистый клон без data/: API жив, reindex не падает
3. FTS5-зонд: отсутствие модуля не роняет поиск
4. Транзакционность rebuild: падение посреди не оставляет полубазу (пересборка в one transaction / temp+rename)
