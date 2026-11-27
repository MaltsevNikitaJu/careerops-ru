# Витрина карточек — план внедрения

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Шаги — чекбоксами.

**Goal:** Страница `#/jobs` с карточками всех вакансий индекса (фильтры/поиск/пагинация) и детальный просмотр с JD по требованию.

**Architecture:** read-only из index.db через два новых эндпоинта dashboard_api; фронт — страница существующего дашборда; fetch_jd пишет только в jds/ существующим форматом evaluate.

**Tech Stack:** stdlib http.server + sqlite (готово), React без новых зависимостей.

**Spec:** docs/superpowers/specs/2026-11-28-vitrina-cards-design.md (контракты данных — там, применять дословно).

## Global Constraints

- Read-only кроме fetch_jd → jds/ (существующий формат sha16; индекс подхватит сам).
- Короткоживущие SQLite-соединения (паттерн Task 2 sqlite-index).
- SQL только параметризованный; q-поиск — FTS если включён, иначе LIKE по title+raw.
- Чистый клон без index.db: эндпоинты не падают (ensure_fresh создаст пустую базу).
- Фронт: темы light/dark из theme.css, токены, никаких новых зависимостей, personal-данных нет.
- Полный validate зелёный (новые секции 41).

## Task 1: API — /api/jobs и /api/job/<key> + fetch_jd

**Files:** Modify core/dashboard_api.py, core/evaluate.py (вынос fetch-JD в переиспользуемое), validate.py (секция 41)

- [ ] Секция 41 RED: fixture-база (tmp, через reindex.rebuild(sources=…)): /api/jobs фильтры portal/status/score_min/q/sort/page + total; /api/job/key: поля+jd_text+timeline; fetch_jd=1 с замоканным SSR (monkeypatch вынесенной функции) пишет jds/{sha16} и возвращает текст
- [ ] Реализация: роуты в существующем стиле; query-парсинг строгий (неизвестные параметры игнор); timeline — ledger-строки по tracker_num либо hh:vid/rabota:vid маркеру
- [ ] GREEN; полный validate зелёный; коммит core/dashboard_api.py core/evaluate.py validate.py

## Task 2: Фронт — страница карточек и деталь

**Files:** Create dashboard/src/jobs/JobsPage.jsx, dashboard/src/jobs/jobs.css; Modify dashboard/src/App.jsx (роуты #/jobs, #/job/:key + ссылки «Вакансии» в topbar всех страниц)

- [ ] JobsPage: фильтр-бар (борд/статус/скор-мин/поиск/сортировка), сетка карточек (плотная: титул, компания, чип борда, зарплата, posted, статус-бейдж, скор-чип при наличии), пагинация (~24/стр), пустое состояние с подсказкой
- [ ] Деталь #/job/:key: полноэкранный слой — шапка (титул/компания/зарплата/борд/даты/ссылка «открыть на борде»), таймлайн статусов, JD (или кнопка «Подтянуть описание» → fetch_jd=1 с индикатором), Machine Summary (если есть), klавиша Esc закрывает
- [ ] Дизайн: density-over-decoration, цвет=информация (статус/скор), monospace для vid/ключей, hover-фокус, тёплые пустые состояния; никаких градиентов/мmarketing-карточек
- [ ] Смоук: npm run dev → страница рендерится на боевых данных (DOM-чек в отчёте); коммит

## Task 3: Проверка контроллером

- [ ] Полный validate ×2; браузер: скрины light/dark списка и детали, поиск «Vue» через FTS на боевых 501; DOM-диагностика переполнений
- [ ] Карта: rm-cards → сделано (мини-коммит); пуш-гейт → push feature/cards-vitrina
