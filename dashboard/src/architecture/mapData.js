// ============================================================================
// mapData.js — ЕДИНСТВЕННЫЙ источник правды страницы «Карта архитектуры».
// Здесь живёт всё содержимое: блоки, потоки, циклы, швы, дорожная карта,
// журнал решений. Обновляем руками по ходу стратегических сессий.
// Страница читает только этот файл. Версию поднимаем при каждой правке.
// ============================================================================

export const META = {
  version: 12,
  updated: '2026-11-30',
  note: 'В main; обновляется по ходу сессий.',
}

// ---- Слои (ряды схемы). order = сверху вниз -------------------------------
export const LAYERS = [
  { id: 'src', rail: 'БОРДЫ', title: 'Внешние источники' },
  { id: 'L1', rail: 'L1', title: 'Ингест' },
  { id: 'L2', rail: 'L2', title: 'Проверка актуальности и детект повторов' },
  { id: 'L3', rail: 'L3', title: 'Оценка (LLM-режимы)' },
  { id: 'L4', rail: 'L4', title: 'Гейты' },
  { id: 'EXT', rail: 'EXT', title: 'Движок (engine/)' },
  { id: 'L5', rail: 'L5', title: 'Трекер' },
  { id: 'L6', rail: 'L6', title: 'Наблюдение' },
  { id: 'CV', rail: 'CV', title: 'CV-контур' },
  { id: 'AN', rail: 'AN', title: 'Аналитика' },
  { id: 'MON', rail: 'MON', title: 'Монитор' },
]

// ---- Состояния -------------------------------------------------------------
export const STATES = {
  live: { label: 'живой', tone: 'good' },       // работает сейчас
  ready: { label: 'готов', tone: 'info' },      // построен, ждёт своего такта
  off: { label: 'выключен', tone: 'muted' },    // сознательно отключён
  external: { label: 'внешний', tone: 'warn' }, // вне git — локальные данные
  wait: { label: 'ждёт', tone: 'warn' },        // механизм готов, не подключён
}

// ---- Узлы ------------------------------------------------------------------
// kind: board | module | store | external
// row: id слоя; desc — что делает; files — реальные пути (для панели)
// writes/reads — данные; questions — открытые вопросы; seams — связи с швами
export const NODES = [
  // БОРДЫ
  { id: 'hh', row: 'src', kind: 'board', title: 'hh.ru', mono: 'RSS ×4 запроса',
    state: 'live',
    desc: 'Главный борд. API закрыт с 15.12.2025, читаем RSS-ленту поиска: frontend vue / typescript / bitrix php / fullstack удаленно.',
    files: ['providers/hh.py'] },
  { id: 'rabota', row: 'src', kind: 'board', title: 'rabota.ru', mono: 'api-web',
    state: 'live',
    desc: 'Прямой requests без браузера: search_with_similar + x-token. Поле salary_title, response≠null → флаг already_responded.',
    files: ['providers/rabota.py'] },
  { id: 'hirehi', row: 'src', kind: 'board', title: 'hirehi', mono: 'публичный API',
    state: 'live',
    desc: 'Домен .ru, прямой requests. Проверка актуальности через api/jobs status:active.' },
  { id: 'habr', row: 'src', kind: 'board', title: 'Хабр.Карьера', mono: 'SSR',
    state: 'live',
    desc: 'SSR-страницы career.habr.com/vacancies: 16 карточек/стр. predicted-salary отличаем от объявленной.' },
  { id: 'vakradar', row: 'src', kind: 'board', title: 'vakradar', mono: 'браузер',
    state: 'live',
    desc: 'Анти-бот JS-challenge проходится кнопкой «Продолжить» → 29–88 карточек с hh_id (зеркало hh).' },
  { id: 'dreamjob', row: 'src', kind: 'board', title: 'dreamjob', mono: 'hh-зеркало',
    state: 'off',
    desc: 'Разведан: span.pressence_counter data-id = hh_id. Выключен: без фильтров выдача нерелевантная (продавцы, билайн). Включим после подбора параметров.' },

  // L1 ИНГЕСТ
  { id: 'providers', row: 'L1', kind: 'module', title: 'Провайдеры', mono: 'providers/*.py',
    state: 'live',
    desc: 'Реестр PORTALS (алфавитный, pkgutil). Каждый провайдер нормализует выдачу в единый Job-контракт. dreamjob закрыт enabled-гейтом.',
    files: ['providers/__init__.py', 'providers/hh.py', 'providers/rabota.py', 'providers/hirehi.py', 'providers/habr.py', 'providers/vakradar.py', 'providers/dreamjob.py'],
    writes: ['Job-поток → scan'] },
  { id: 'scan', row: 'L1', kind: 'module', title: 'Сканер', mono: 'core/scan.py',
    state: 'live',
    desc: 'Сердце ингеста: blacklist-маски → дедуп hh:{id} глобальный (зеркала схлопываются) + SimHash (fingerprint.py) → запись в инбокс и историю.',
    files: ['core/scan.py', 'core/fingerprint.py', 'core/job.py'],
    writes: ['pipeline.md', 'scan-history.tsv'], reads: ['blacklist.md'] },
  { id: 'pipeline', row: 'L1', kind: 'store', title: 'pipeline.md', mono: 'data/pipeline.md',
    state: 'live',
    desc: 'Инбокс: секции «Ожидает» / «Обработано», счётчики динамические — см. /api/index/stats. Строки тонкие: компания и зарплата часто «-» — полная информация появляется только после оценки.',
    seams: ['s-thin'] },
  { id: 'scanhist', row: 'L1', kind: 'store', title: 'scan-history.tsv', mono: 'data/scan-history.tsv',
    state: 'live',
    desc: 'Append-only история сканов: 863 строки, статусы добавления, OBSERVATIONAL-пометки. Питает детект повторов и графики ингеста.' },

  // L2 LIVENESS
  { id: 'liveness', row: 'L2', kind: 'module', title: 'Свип проверки актуальности', mono: 'core/check_liveness.py',
    state: 'live',
    desc: 'Каскад classify_html: 404/410 → истекла; 403/бот-стена → неясно (не «закрыто»!); HARD по h1, SOFT по телу с клаузным гвардом «до/после/если/когда». JS-словари вырезаются — грабля hh «неактуальные» в i18n. Зонды без браузера: hirehi-API, hh/rabota/habr SSR.',
    files: ['core/check_liveness.py', 'core/liveness.py'],
    writes: ['liveness-checks.tsv (побеждает поздняя запись)', 'pipeline.md (истекла → Обработано)'] },
  { id: 'browser', row: 'L2', kind: 'module', title: 'Браузерный слой', mono: 'core/browser.py',
    state: 'ready',
    desc: 'Чистый Playwright-профиль для источников, не читаемых requests: vakradar (JS-challenge), dreamjob. Отдельная папка профиля, не боевая сессия hh.' },
  { id: 'reposts', row: 'L2', kind: 'module', title: 'Детект повторов', mono: 'core/detect_reposts.py',
    state: 'live',
    desc: 'Кластеры репостов: normalized_company + сет слов тайтла + HOST_FOLDS (vakradar→hh) + окно 90д + спан ≥1д. Cross-board сигнал считается ПОСЛЕ фолда зеркал. Ориентир, не приказ.',
    reads: ['scan-history.tsv'] },
  { id: 'livenesschecks', row: 'L2', kind: 'store', title: 'liveness-checks.tsv', mono: 'data/liveness-checks.tsv',
    state: 'live',
    desc: 'Результаты зондов, побеждает поздняя запись. gate_runner сверяется здесь перед откликом.' },

  // L3 ОЦЕНКА
  { id: 'evaluate', row: 'L3', kind: 'module', title: 'Раннер оценки', mono: 'core/evaluate.py',
    state: 'live',
    desc: 'Два режима: triage-пачки (быстрый фильтр 35/25/25/15) и pack — полная оценка по промпту oferta_ru (блоки A–G, двухпроходно: важность требований ДО чтения CV). JD архивируется из SSR-страницы.',
    files: ['core/evaluate.py', 'core/make_brief.py'],
    writes: ['triage-log.tsv', 'reports/*.md', 'jds/{sha16}.md', 'modes/_brief.md'] },
  { id: 'modes', row: 'L3', kind: 'module', title: 'Режимы-промпты', mono: 'modes/*.md',
    state: 'live',
    desc: 'Промпты = «мозг» оценки: triage.md, oferta_ru.md (гейты blacklist/dealbreaker/агентство, итог оценки YAML, Блок H письмо при ≥4.5), cover_ru, interview_prep. LLM генерит только текст — разметку и данные пишет Python.' },
  { id: 'score', row: 'L3', kind: 'module', title: 'Пороги', mono: 'lib/score_action.py',
    state: 'live',
    desc: 'Единственное место порогов: ≥4.5 — обязательный отклик · 4.0 — откликнуться · 3.5 — под сомнением · 3.0 — пропустить. hard_stop форсирует пропуск; suspicious добавляет research_first («сначала изучить»), не меняя число.' },
  { id: 'triagelog', row: 'L3', kind: 'store', title: 'triage-log.tsv', mono: 'data/triage-log.tsv',
    state: 'live',
    desc: 'Вердикты триажа: PASS / MARGINAL / FAIL. 20 боевых записей: отсечены преподаватели, QA, teamlead, Java, Aston-маски.' },
  { id: 'reports', row: 'L3', kind: 'store', title: 'reports/', mono: 'reports/NNN-*.md',
    state: 'live',
    desc: 'Полные отчёты оценки с итогом оценки (YAML). gate_runner берёт из них скор-банд и решение. Пока 2 шт (4.6 — обязательный отклик, 4.4 — откликнуться).' },
  { id: 'jds', row: 'L3', kind: 'store', title: 'jds/', mono: 'jds/{sha16}.md',
    state: 'live',
    desc: 'Архив JD-текстов (verbatim), имя = sha256(url)[:16]. Канон для оценки и будущего слоя обогащения карточек.',
    seams: ['s-thin'] },

  // L4 ГЕЙТЫ
  { id: 'gates', row: 'L4', kind: 'module', title: 'Гейт-раннер', mono: 'core/gate_runner.py',
    state: 'ready',
    desc: 'Лестница перед сабмитом: blacklist → liveness → dealbreaker → скор-банд (из итога оценки / триажа) → факт-гвард письма → движок (dry по умолчанию, --live для боя) → трекер. Dry-прогон end-to-end доказан: 4.6 → письмо прошло → dry_ok.',
    reads: ['reports', 'liveness-checks.tsv', 'blacklist.md', 'pipeline.md'],
    seams: ['s-role', 's-cold'] },
  { id: 'facts', row: 'L4', kind: 'module', title: 'Факт-гвард', mono: 'core/verify_facts.py',
    state: 'ready',
    desc: 'Письмо не уйдёт с фактом вне канона: RU METRIC_NOUNS явными формами, проценты в сыром тексте, запрет-фразы «старт сразу», работодатели из белого списка cv-facts.json. Боевой тест: честное письмо проходит, выдумка — блок.' },
  { id: 'outreach', row: 'L4', kind: 'store', title: 'outreach-queue/', mono: 'data/outreach-queue/',
    state: 'wait',
    desc: 'Очередь контактов из interview-prep (contact_bridge). Движок заберёт при включённом конвейере.' },

  // EXT — движок откликов (engine/ этого репо)
  { id: 'engine', row: 'EXT', kind: 'module', title: 'Движок откликов', mono: 'engine/ (воркеры)',
    state: 'live',
    desc: '«Руки» системы — engine/ этого репо. hh_worker (1 вакансия = 1 процесс, автомат, капча-детект), rabota_respond (API с пречеком), hirehi_extract. gate_runner зовёт воркеров напрямую; результат отклика — через core/tracker.py.',
    files: ['engine/hh_worker.py', 'engine/rabota_respond.py', 'engine/hirehi_extract.py'],
    seams: ['s-engine'] },
  { id: 'profiles', row: 'EXT', kind: 'store', title: 'profiles/', mono: 'profiles/browser-profile-*',
    state: 'external',
    desc: 'profiles/ в корне репо (вне git) — боевые сессии бордов, на новую машину копируются вручную. Локи (профиль = один процесс), капча-очередь ждёт ручного прохода владельца.' },
  { id: 'events', row: 'EXT', kind: 'store', title: 'events.jsonl', mono: 'data/events.jsonl',
    state: 'live',
    desc: 'Движок пишет events.jsonl — внутренний журнал воркеров; отклик проводится через core/tracker.py (единственный писатель трекера). Двойной правды об откликах больше нет.',
    files: ['engine/core/events.py'],
    seams: ['s-engine'] },
  { id: 'chats', row: 'EXT', kind: 'module', title: 'Чат-адаптер', mono: 'core/chat_adapter.py',
    state: 'wait',
    desc: 'core/chat_adapter.py (в репо): читает переписку hh, кладёт ответы форматом ручной вставки в reply-candidates.json. Механизм готов, ждёт включения наблюдения.',
    files: ['core/chat_adapter.py'],
    seams: ['s-cold'] },

  // L5 ТРЕКЕР
  { id: 'tracker', row: 'L5', kind: 'module', title: 'Трекер', mono: 'core/tracker.py',
    state: 'ready',
    desc: 'Канонический писатель: add_row / set_status (только канонические статусы) + строка журнала переходов + пин напоминания при отправке (идемпотентно) + due_followups. Append-only, правды не теряем.',
    files: ['core/tracker.py', 'templates/states.yml'] },
  { id: 'applications', row: 'L5', kind: 'store', title: 'applications.md', mono: 'data/applications.md',
    state: 'live',
    desc: 'Трекер заявок. Импорт истории ноября выполнен (core/import_history.py): 239 записей в applications.md/status-log.tsv — витрина показывает их карточками-сиротами.' },
  { id: 'ledger', row: 'L5', kind: 'store', title: 'status-log.tsv', mono: 'data/status-log.tsv',
    state: 'ready',
    desc: 'Append-only журнал переходов статусов. Единственный источник для аналитики (воронка, скорость, калибровка).' },
  { id: 'followups', row: 'L5', kind: 'store', title: 'follow-ups.md', mono: 'data/follow-ups.md',
    state: 'ready',
    desc: 'Пины напоминаний со сроками. Каденция из profile.yml: 7/7/2+1/3+1.' },

  // L6 НАБЛЮДЕНИЕ
  { id: 'replywatch', row: 'L6', kind: 'module', title: 'Наблюдение за ответами', mono: 'core/reply_watch.py',
    state: 'ready',
    desc: 'Классификатор ответов работодателей (RU): Noise→Rejected→Offer→Interview→NeedAction→Auto→Responded. Вопросы «Был ли? / Интересует ли?» = need_action. Проверен на 7 реальных чатах ноября.',
    reads: ['reply-candidates.json'] },
  { id: 'sweep', row: 'L6', kind: 'module', title: 'Свип напоминаний', mono: 'core/followup_sweep.py',
    state: 'ready',
    desc: 'Просроченные пины → черновики писем в output/ с тоном по статусу: благодарность / напоминание / первый пинг.' },
  { id: 'emaild', row: 'L6', kind: 'module', title: 'Email-черновики', mono: 'core/email_draft.py',
    state: 'ready',
    desc: '5 типов черновиков: application / followup / process_stuck / confirm_time / noshow. Только файлы, отправки нет.' },
  { id: 'rejlat', row: 'L6', kind: 'module', title: 'Задержка отказов', mono: 'core/rejection_latency.py',
    state: 'ready',
    desc: '>30 дней молчания → предложение в blacklist. Замыкает цикл: плохие каналы отрезают сами себя.' },
  { id: 'candidates', row: 'L6', kind: 'store', title: 'reply-candidates.json', mono: 'data/reply-candidates.json',
    state: 'wait',
    desc: 'Вход reply_watch: формат ручной вставки из чат-адаптера. Ручная вставка тоже работает (--apply).' },
  { id: 'blacklist', row: 'L6', kind: 'store', title: 'blacklist.md', mono: 'data/blacklist.md',
    state: 'live',
    desc: 'Aston-сеть + 5 regex-масок. Питается от задержки отказов и решений Никиты. Читается на L1 (маски скана) и L4 (гейт).' },

  // CV-КОНТУР
  { id: 'cv', row: 'CV', kind: 'store', title: 'cv.md', mono: 'cv.md',
    state: 'live',
    desc: 'Мастер-канон фактов. Источник _brief.md, факт-гарда, STAR-банка, PDF. Осталось: даты Waterius/ТюмГМУ, образование.' },
  { id: 'buildcv', row: 'CV', kind: 'module', title: 'CV→PDF', mono: 'core/build_cv.py + generate_pdf.py',
    state: 'ready',
    desc: 'cv.md → payload → ATS-HTML → PDF (1 стр). Вёрстка проверяется детерминированным check_layout.py (переполнение, пустые секции) — vision не дожидаемся.' },
  { id: 'cover', row: 'CV', kind: 'module', title: 'Сопроводительные письма', mono: 'core/cover_draft.py',
    state: 'ready',
    desc: '4 промпта (why/problem/approach/tone), бюджет 350–420 слов, замена длинных тире с отчётом, факт-гвард.' },
  { id: 'story', row: 'CV', kind: 'module', title: 'STAR-банк', mono: 'core/story_bank.py',
    state: 'ready',
    desc: '8 заготовок из cv.md, происхождение вопросов — Блок F отчётов. Гвард цифр: только факты из канона.' },
  { id: 'prep', row: 'CV', kind: 'module', title: 'Подготовка к интервью', mono: 'core/interview_prep.py',
    state: 'ready',
    desc: 'Pack N: пробелы отчёта → прогноз вопросов интервью. Собеседование готовится автоматически.' },
  { id: 'bridge', row: 'CV', kind: 'module', title: 'Контакт-мост', mono: 'core/contact_bridge.py',
    state: 'wait',
    desc: 'Из подготовленного → outreach-queue для движка. Мост между CV-контуром и боевым откликом.' },

  // АНАЛИТИКА
  { id: 'stats', row: 'AN', kind: 'module', title: 'Воронка и скорость', mono: 'core/stats.py',
    state: 'ready',
    desc: 'Воронка за всё время макс-рангом из журнала переходов + скорость медианами с цензурированием ещё ждущих (медиана только n≥3). Честная статистика.' },
  { id: 'calibrate', row: 'AN', kind: 'module', title: 'Калибровка скора', mono: 'core/calibrate.py',
    state: 'ready',
    desc: 'Полосы скора против доли собеседований, n<5 скрыты, вердикт: разделяет / плоско / перевёрнуто. Числа для решений, не приказы — пороги не трогает.' },
  { id: 'patterns', row: 'AN', kind: 'module', title: 'Паттерны', mono: 'core/analyze_patterns.py',
    state: 'ready',
    desc: 'Срезы по источникам (мёртвый канал: ≥5 строк и 100% негатива) и скор-полосам.' },

  // МОНИТОР
  { id: 'api', row: 'MON', kind: 'module', title: 'Локальный API', mono: 'core/dashboard_api.py',
    state: 'live',
    desc: 'Stdlib http.server, 127.0.0.1:8765. Читает боевые TSV/MD; 10 GET + 3 PUT (CSRF-гвард: конфиги профиля через канонических врайтеров) + dist-раздача — собранный dashboard/dist отдаётся как статика (Node только для разработки).',
    seams: ['s-role'] },
  { id: 'ui', row: 'MON', kind: 'module', title: 'React-дашборд', mono: 'dashboard/ (Vite)',
    state: 'live',
    desc: 'Монитор конвейера: KPI, воронка, источники, скоры, ингест, таблицы; витрина #/jobs, профиль #/profile. Эта страница — его часть: карта архитектуры и дорожная карта. В main.' },
]

// ---- Рёбра (главный поток; полные reads/writes — в панелях узлов) -----------
// kind: data (сплошная) | control (пунктир) | external (янтарный пунктир)
export const EDGES = [
  { from: 'hh', to: 'providers' }, { from: 'rabota', to: 'providers' },
  { from: 'hirehi', to: 'providers' }, { from: 'habr', to: 'providers' },
  { from: 'vakradar', to: 'providers' }, { from: 'dreamjob', to: 'providers', kind: 'control' },
  { from: 'providers', to: 'scan' },
  { from: 'scan', to: 'pipeline' }, { from: 'scan', to: 'scanhist' },
  { from: 'blacklist', to: 'scan', kind: 'control', label: 'маски' },
  { from: 'pipeline', to: 'liveness' },
  { from: 'liveness', to: 'livenesschecks' },
  { from: 'liveness', to: 'pipeline', kind: 'control', label: 'истекла → Обработано' },
  { from: 'scanhist', to: 'reposts', label: 'история' },
  { from: 'pipeline', to: 'evaluate', label: 'пачки ожидающих' },
  { from: 'evaluate', to: 'triagelog' }, { from: 'evaluate', to: 'reports' },
  { from: 'evaluate', to: 'jds', label: 'SSR JD' },
  { from: 'evaluate', to: 'score', kind: 'control', label: 'вердикт → порог' },
  { from: 'reports', to: 'gates', label: 'итог оценки' },
  { from: 'livenesschecks', to: 'gates', kind: 'control' },
  { from: 'gates', to: 'facts', label: 'письмо' },
  { from: 'facts', to: 'engine', kind: 'external', label: 'dry / --live' },
  { from: 'engine', to: 'tracker', kind: 'external', label: 'результат' },
  { from: 'bridge', to: 'outreach', kind: 'control' },
  { from: 'outreach', to: 'engine', kind: 'external' },
  { from: 'chats', to: 'candidates', kind: 'external', label: 'чат-адаптер' },
  { from: 'candidates', to: 'replywatch' },
  { from: 'replywatch', to: 'tracker', kind: 'control', label: 'set_status' },
  { from: 'tracker', to: 'applications' }, { from: 'tracker', to: 'ledger' },
  { from: 'tracker', to: 'followups', label: 'пин при отправке' },
  { from: 'followups', to: 'sweep', label: 'срок' },
  { from: 'sweep', to: 'emaild' },
  { from: 'ledger', to: 'rejlat' },
  { from: 'rejlat', to: 'blacklist', kind: 'control', label: '>30д' },
  { from: 'ledger', to: 'stats' }, { from: 'ledger', to: 'calibrate' },
  { from: 'scanhist', to: 'patterns' },
  { from: 'stats', to: 'api' }, { from: 'reposts', to: 'api' },
  { from: 'api', to: 'ui' },
  { from: 'cv', to: 'buildcv' }, { from: 'cv', to: 'cover' },
  { from: 'cv', to: 'story' }, { from: 'reports', to: 'story', label: 'Блок F' },
  { from: 'story', to: 'prep' }, { from: 'prep', to: 'bridge' },
]

// ---- Рабочие циклы (подсветка) --------------------------------------------
export const CYCLES = [
  { id: 'scan', title: 'Скан-такт', desc: 'борды → провайдеры → скан → инбокс; свип проверки актуальности чистит мёртвое, детект повторов мечет репосты',
    nodes: ['hh', 'rabota', 'hirehi', 'habr', 'vakradar', 'providers', 'scan', 'pipeline', 'scanhist', 'liveness', 'livenesschecks', 'reposts', 'blacklist'] },
  { id: 'evaluate', title: 'Оценка', desc: 'пачки ожидающих → триаж → полные отчёты с JD-архивом → пороги',
    nodes: ['pipeline', 'evaluate', 'modes', 'score', 'triagelog', 'reports', 'jds'] },
  { id: 'combat', title: 'Боевой отклик', desc: 'отчёт → гейты → факт-гвард → движок (прогон/бой) → трекер + пин',
    nodes: ['reports', 'gates', 'facts', 'outreach', 'engine', 'tracker', 'applications', 'ledger', 'followups'] },
  { id: 'observe', title: 'Наблюдение', desc: 'чаты → классификация → статус → свип напоминаний и письма → задержка отказов → blacklist',
    nodes: ['chats', 'candidates', 'replywatch', 'tracker', 'ledger', 'followups', 'sweep', 'emaild', 'rejlat', 'blacklist'] },
  { id: 'cv', title: 'CV-контур', desc: 'канон фактов → PDF / сопроводительные / STAR-банк / подготовка к интервью → контакт-мост → очередь движка',
    nodes: ['cv', 'buildcv', 'cover', 'story', 'prep', 'bridge', 'outreach', 'reports'] },
]

// ---- Стратегические швы -----------------------------------------------------
export const SEAMS = [
  { id: 's-engine', title: 'Мозг без рук в одном репо',
    desc: 'Движок откликов живёт в старом проекте, путь захардкожен. Двойная правда об откликах: наш status-log.tsv против events.jsonl движка. РЕШЕНО 27.11: движок переезжает в careerops-ru (engine/), канонический писатель откликов — core/tracker.py, боевые профили локально вне git, старая папка остаётся архивом.' },
  { id: 's-db', title: 'Нет БД',
    desc: 'Канон — файлы (md/tsv). Для карточек с фильтрами и поиском по 600+ строкам уже тесно. РЕШЕНО 27.11: SQLite как производный индекс (core/reindex.py → data/index.db), врайтеры не меняются, ленивый reindex по mtime из API, sqlite3 из стандриба — ноль новых обязательных зависимостей.' },
  { id: 's-thin', title: 'Тонкие строки инбокса',
    desc: 'Компания и зарплата в pipeline.md часто «-», полная информация появляется только после оценки (jds/). Карточкам нужен слой обогащения: JD по требованию (SSR-fetch → jds/) — механика в evaluate.py уже есть.' },
  { id: 's-role', title: 'API только читает',
    desc: 'Витрина или пульт? Витрина: фильтры и чтение, риск ноль. Пульт: решения в UI → запись в файлы → конфликты с врайтерами движка, локи, и кнопки, за которыми реальный сабмит. Определяет всю архитектуру API.' },
  { id: 's-cold', title: 'Ни одного боевого такта',
    desc: 'Конвейер отключён директивой стройки: трекер пуст, наблюдение не подключено, синхронизация с движком не проверена. Первое включение — первое реальное напряжение всех слоёв сразу.' },
]

// ---- Дорожная карта ---------------------------------------------------------
// status: inwork | discuss | open | queued | done
export const ROADMAP = [
  { id: 'rm-lang', status: 'done', title: 'Человеческий язык интерфейса',
    desc: 'Аудит 28.11: экран говорит системным жаргоном — статусы added/pending/evaluated в фильтрах и бейджах, «витрина индекса · read-only», «Machine Summary», «Воронка (ever)», hex-ключи на карточках. Фикс: единый словарь перевода + 6 пользовательских групп статусов (Новая/Оценена/Отклик отправлен/Есть ответ/Ждёт тебя/Закрыта) поверх внутренних; внутренние коды остаются в файлах. Данные не меняются — только отображение.',
    seam: null },
  { id: 'rm-jd-view', status: 'done', title: 'Вакансии: чистый текст описаний',
    desc: 'Аудит 28.11: подтянутые JD — сырой слепок страницы (пустые прогоны строк, мусор навигации). Два слоя: нормализация при показе (абзацы, схлопывание) — быстро; умное извлечение (контейнер описания, не весь body) — правильно, связано с обогащением.',
    seam: 's-thin' },
  { id: 'rm-ux-fixes', status: 'done', title: 'UX-чистка витрины и монитора',
    desc: 'Аудит 28.11: быстрые клики пагинации теряют страницы (кнопка не блокируется при загрузке); пустой статус-фильтр без объяснения (конвейер выключен — скажи это); подписи монитора по-русски (Pending/Processed/Ghost-кластеры → человек); «всего 501 вакансия» словом.',
    seam: null },
  { id: 'rm-tests-ui', status: 'done', title: 'E2E-автотесты интерфейса',
    desc: 'Директива Никиты «обложить автотестами»: validate.py покрывает бэк-контракты (41 секция), UI голый. Предложение: Playwright-смоук (npm test:e2e) — карточки грузятся/фильтры меняют total/поиск/деталь open-close/deep-link/темы; fixture-API на тестовом порту, без боевых данных; запуск по команде и перед релизами.',
    seam: null },
  { id: 'rm-profile', status: 'done', title: 'Страница профиля',
    desc: 'Идея Никиты: креды сайтов + настройка где ведём поиск. Три зоны: креды бордов (только в gitignored secrets.yml — честный компромисс локального инструмента; сессии и так в профилях браузера), борды вкл/выкл и запросы (engine.yml/profile.yml через канонических врайтеров), «кто я» (резюме/контакты — просмотр). Ложится в пульт-принцип: UI дирижирует конфигами.',
    seam: null },
  { id: 'rm-map', status: 'inwork', title: 'Интерактивная карта архитектуры',
    desc: 'Эта страница: схема «как есть», циклы, швы, журнал решений. Инструмент стратегических сессий.',
    seam: null },
  { id: 'rm-role', status: 'done', title: 'Витрина или пульт',
    desc: 'РЕШЕНО 28.11: ПУЛЬТ. Интерфейс управляет, а не только показывает. Архитектурная форма: API — тонкий дирижёр СУЩЕСТВУЮЩИХ канонических врайтеров и CLI-тактов (tracker.set_status, scan/wave как subprocess), новая логика записи не рождается; каждое действие пульта — в append-only журнал; боевые сабмиты за явным тумблером с подтверждением. Обоснование Никиты: горизонтальное и вертикальное расширение функционала.',
    seam: 's-role' },
  { id: 'rm-db', status: 'done', title: 'Выбор БД и реализация индекса',
    desc: 'ВЫПОЛНЕНО 28.11 (ветка feature/sqlite-index): SQLite как производный индекс — core/reindex.py (транзакционная пересборка tmp+os.replace, staleness по mtime всех источников, FTS5 с зондом и LIKE-fallback), API лениво следит за свежестью (Lock + retry WinError 5, короткоживущие соединения), GET / раздаёт dashboard/dist (другу достаточно Python). Боевой прогон: 501 вакансия, fts=true. Врайтеры не тронуты; удаление index.db безопасно.',
    seam: 's-db' },
  { id: 'rm-cards', status: 'done', title: 'Карточки вакансий (витрина v1)',
    desc: 'ВЫПОЛНЕНО 28.11 (ветка feature/cards-vitrina): страница #/jobs — фильтры (борд/статус/скор), FTS-поиск, сортировка, пагинация 24/стр; детальный слой: шапка/таймлайн/JD/итог оценки/ссылка на борд; обогащение по требованию (fetch_jd → jds/ → индекс видит и не перекачивает). Боевой прогон: 501 позиция, живой фетч с борда доказан. Дальше: человеческий язык, чистый JD-текст, UX-чистка (аудит 28.11).',
    seam: 's-thin' },
  { id: 'rm-enrich', status: 'done', title: 'Слой обогащения карточек',
    desc: 'ВЫПОЛНЕНО 28.11 в составе rm-cards: fetch_jd по требованию — кнопка «Подтянуть описание» и ?fetch_jd=1 в API тянут JD в jds/, индекс подхватывает и не перекачивает. Остаток в backlog: автофетч при открытии карточки, обогащение компании/зарплаты.',
    seam: 's-thin' },
  { id: 'rm-tests', status: 'open', title: 'Тест-стратегия',
    desc: 'Все решения и действия — под тестами. Сейчас validate.py (44 секции) + e2e-смоук Playwright. Развилка: расширять validate.py или переезжать на pytest + фронт-тесты (vitest) для UI.',
    seam: null },
  { id: 'rm-engine', status: 'done', title: 'Движок: переезд в careerops-ru',
    desc: 'ВЫПОЛНЕНО 27.11 (ветка feature/engine-migration): rebuild/ из job-hunt портирован в engine/; правда об откликах унифицирована — движок вызывает core/tracker.py (единственный писатель), events.jsonl — внутренний журнал воркеров; боевые профили в profiles/ вне git; история ноябрьских откликов импортирована в трекер; запуск с одного места (run.bat).',
    seam: 's-engine' },
  { id: 'rm-conveyor', status: 'queued', title: 'Включение конвейера',
    desc: 'Боевой прогон: такты скан→оценка→гейты→отклики. После UI-цикла и решения по движку.',
    seam: 's-cold' },
  { id: 'rm-chat', status: 'queued', title: 'Подключение чат-адаптера',
    desc: 'read_chats → reply-candidates.json → reply_watch --apply. Замыкает наблюдение. БЛОКИРУЮЩЕЕ до первого боевого --apply: точный нормализованный матч компании + перстрочное подтверждение (security-рулипг 10 — fuzzy-префикс ловит чужие строки трекера).',
    seam: 's-cold' },
]

export const ROADMAP_STATUS = {
  inwork: { label: 'в работе', tone: 'info' },
  discuss: { label: 'обсуждаем', tone: 'warn' },
  open: { label: 'открыто', tone: 'warn' },
  queued: { label: 'в очереди', tone: 'muted' },
  done: { label: 'сделано', tone: 'good' },
}

// ---- Журнал решений (append-only, датой назад) ------------------------------
export const DECISIONS = [
  { date: '2026-11-30', text: 'ДИЗАЙН-СИСТЕМА V2 «СПОКОЙНАЯ ДИСПЕТЧЕРСКАЯ» (ветка dev/design-v2, до ревью Никиты не сливается): собрана по интернет-скиллам дизайна (frontend-design, dataviz, interface-design, emil-design-eng, better-typography/colors, baseline-ui, web-design-guidelines — каталог ui-skills.com). IBM Plex Sans/Mono с кириллицей self-hosted, общая оболочка Shell.jsx (тема в одном месте вместо четырёх копий), конвейерная лента стадий вместо плиток KPI, тёмная тема выбранная-не-отражённая, рампы валидированы скриптом. Правила — dashboard/DESIGN.md.' },
  { date: '2026-11-30', text: 'БОЕВОЙ ЦИКЛ ОДНОЙ КНОПКОЙ: авто-триаж без LLM (ключевые слова стека из профиля), батч-загрузка JD через SSR, full_cycle.py (scan → JD → триаж → волна dry), кнопки тактов в пульте (5 шт). Боевые прогоны поймали: gate_runner --dry не принимался argparse, chat_adapter зонды negotiations (innerText headless, rowOf-контейнер, статус-теги) — всё исправлено. v0.5.0-alpha.' },
  { date: '2026-11-28', text: 'СТРАНИЦА ПРОФИЛЯ ЗАВЕРШЕНА: креды (маскировка+PUT+журнал), борды вкл/выкл (скан И волны гейтятся), запросы hh/rabota конфигурируются, «кто я». Ревью Needs-fixes → 4 Important закрыты (гейт волн, пример, честный конфиг, контрактный мок). v0.3.0-alpha.' },
  { date: '2026-11-28', text: 'E2E-АВТОТЕСТЫ ИНТЕРФЕЙСА ЗАВЕРШЕНЫ: Playwright-смоук (12 сценариев) на контракт-верном мок-API — фильтры/группы/поиск/деталь/deep-link/зарплаты/сирота/CSRF-403/темы/консоль; npm run test:e2e; бэк покрыт 43 секциями validate. Ревью Approved (мок зеркалит API поле-в-поле, ноль sleep).' },
  { date: '2026-11-28', text: 'ВОЛНА «ЧЕЛОВЕЧЕСКОЕ ЛИЦО» ЗАВЕРШЕНА: словарь статусов + 6 групп (бэк-реестр + фронт-словарь), зарплаты-форматтер (dict-repr rabota → человек), JD абзацами, пейджер без глотания кликов, русский монитор; БОНУС по личному аудиту: карточки-сироты истории (239 ноябрьских откликов видны витрине) + реальный импорт истории выполнен. Ревью Approved, два минора закрыты сразу.' },
  { date: '2026-11-28', text: 'ВИТРИНА КАРТОЧЕК ЗАВЕРШЕНА: порционный подход Никиты (витрина → пульт-слои). Страница #/jobs на индексе, JD по требованию, ревью-фикс: jds-скан в индексе. Личный аудит контроллера добавил 5 пунктов дорожной карты (язык/JD-текст/UX/E2E-тесты/профиль). Следующая порция — на выбор Никиты.' },
  { date: '2026-11-28', text: 'ИНТЕРФЕЙС = ПУЛЬТ (решение Никиты): управление, а не только чтение — ради горизонтального/вертикального расширения. Форма: API дирижирует существующими врайтерами/CLI (новой логики записи нет), журнал действий пульта append-only, боевые сабмиты за тумблером с подтверждением.' },
  { date: '2026-11-28', text: 'SQLite-индекс реализован: производный от файлового канона (reindex по mtime из API, транзакционно и атомарно), FTS5-зонд с LIKE-fallback, dist-раздача через dashboard_api — Node больше не нужен для использования. Боевой прогон: 501 вакансия. Следующий фронт — карточки вакансий в UI.' },
  { date: '2026-11-27', text: 'Движок мигрирован (ветка feature/engine-migration): rebuild/ из job-hunt портирован в engine/ этого репо; трекер core/tracker.py — единственный писатель откликов; боевые профили в profiles/ вне git; история ноябрьских откликов импортирована в трекер. Запуск с одного места: run.bat.' },
  { date: '2026-11-27', text: 'БД: SQLite как производный индекс поверх файлового канона (core/reindex.py → data/index.db, ленивый reindex по mtime). Ноль новых обязательных зависимостей — sqlite3 в стандрибе Python; портируемость: другу достаточно Python + requests/pyyaml. Дополнение: dashboard_api раздаёт собранный dashboard/dist — Node нужен только для разработки интерфейса.' },
  { date: '2026-11-27', text: 'Движок: консолидация в careerops-ru (директива «всё в одном месте, запуск с одного корня»): rebuild/ → engine/, боевые профили локально вне git, канонический писатель откликов — core/tracker.py, история ноября импортируется, старая папка job-hunt остаётся нетронутым архивом.' },
  { date: '2026-11-27', text: 'Следующий фронт — веб-интерфейс: карточки вакансий, тесты, БД. Ветка feature/ui-vacancy-cards создана.' },
  { date: '2026-11-27', text: 'Порядок работ: сначала архитектура и стратегия (схемы, рассуждения), код продукта не пишем. Интерактивная карта — инструмент обсуждения, живёт в дашборде без коммита до готовности.' },
]
