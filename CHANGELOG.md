# Changelog

Формат: Keep a Changelog, версии SemVer. Альфа-серия 0.x — интерфейсы
могут меняться без предупреждения.

## [0.6.1-alpha] — 2026-12-05 (день второй)

### Добавлено
- **Ранг-гвард «одна компания — один ранг»** (lib/rank_gate.py):
  не откликаемся в одну компанию на разноранговые позиции (джун +
  сеньор — рекрутерам не нравится). Источник — индекс (карточки с
  applied_at: компания+титул; трекер от гейт-раннера компанию не
  пишет). Правило пермиссивное: ранг неясен/совпадает → идём;
  конфликт → гейт отклоняет (hh) / волна исключает (rabota).
  Ранги: intern/junior/middle/senior/lead по RU+EN маркерам титула,
  компании нормализуются (ООО/АО/кавычки — наружу)

## [0.6.0-alpha] — 2026-12-01

Автоконвейер с кнопкой + доказательная база на мониторе (директива
«доведи проект до конца, чтобы работал целиком»).

### Добавлено
- **core/conveyor_loop.py — демон автоконвейера**: циклы скан → JD →
  триаж → волны (БОЙ) → сбор чатов hh, пауза 40 мин между циклами;
  стоп-правила: капча-очередь hh ≥ 15 → hh-волна скипается (rabota
  идёт), живой .lock-chat → скип; state в data/conveyor-state.json
  (сердцебиение на каждом шаге). Боевой прогон: 3 отклика за первый
  час (hh 12:55 + rabota 13:04, 13:07)
- **Кнопка «Включить конвейер»** на мониторе: POST /api/conveyor/
  start|stop (CSRF + rate-limit 1/мин), мягкий стоп — флагом, текущий
  шаг дочитывается; живой статус с пульсом: режим, цикл, отклики,
  текущий шаг (баннер «Режим стройки» больше не врёт — его заменил
  честный статус)
- **Письма в карточке**: engine/hh_worker персистит отправленное
  сопроводительное в data/letters/hh-{vid}.md → секция «Сопроводительное
  (ушло работодателю)» в детали вакансии
- **«Переговоры hh» на мониторе**: сводка (собеседования/ответы/офферы/
  отказы) + последние 10 из 140 переговоров (GET /api/chats ←
  reply-candidates.json, собирается демоном на шаге 6/6)
- **Порог отбора в профиле**: карточка с полем 3.5–4.5 и шкалой (PUT
  /api/profile/threshold → profile.yml score_thresholds.apply);
  lib/score_action теперь ЧИТАЕТ пороги из конфига (раньше — хардкод),
  применяется со следующей волны
- **Витрина v3**: быстрые чипы групп статусов (отклик — зелёный,
  ждёт — янтарный), поиск матчит номер hh и компанию (находка дня:
  отклик был, поиск по vid его не находил)
- **core/procutil.py**: безопасный зонд живости pid для Windows —
  os.kill(pid, 0) там НЕ зонд (CTRL_C_EVENT: из чужой консоли лжёт
  «мёртв», из своей может послать Ctrl+C). OpenProcess+
  GetExitCodeProcess, fail-closed на ACCESS_DENIED. Внедрён в locks/
  wave/conveyor/dashboard_api

### Исправлено
- Волны больше не считают «гейт отклонил» при dry-флаге argparse
  (ворвалось в 0.5.0); демон считает отклики из правильного
  events.jsonl
- e2e «статус-группа» переведён с селекта на чипы (17/17)

## [0.5.0-alpha] — 2026-11-30

Боевой цикл одной кнопкой + дизайн-система v2 «спокойная диспетчерская»
(ветка dev/design-v2, не сливается до ревью).

### Добавлено
- **core/auto_triage.py**: авто-скоринг без LLM — ключевые слова стека
  из профиля (Vue +1.2, Bitrix +1.0, Java −1.5, QA −2.0, менторство
  −2.5), база 3.0, кламп [0,5]; пишет в триаж-лог; запускать ПОСЛЕ
  reindex (reindex перезатирает скоры)
- **core/fetch_jds.py**: батч-загрузка описаний через SSR (requests,
  без браузера), приоритет hh → habr → прочие, вежливая пауза 1.5 c
- **core/full_cycle.py**: полный такт конвейера одной командой —
  scan → fetch_jds → auto_triage → wave dry, отчёт по шагам
- **POST /api/action/fetch_jds|auto_triage|wave_dry** + кнопки в
  «Пульте действий» монитора (всего 5 тактов)
- **Дизайн-система v2** (описание — `dashboard/DESIGN.md`):
  IBM Plex Sans/Mono с кириллицей self-hosted (@fontsource, без
  внешних запросов), общая оболочка Shell.jsx (вордмарк · нав · тема —
  тема теперь в одном месте вместо четырёх копий), конвейерная лента
  стадий со счётчиками вместо плиток KPI, главная кнопка такта
  залитая, колодцы для инпутов, стоп-тон для ошибок, press-состояния
  120 мс, `--ease-out`, валидированные рампы (ordinal ΔL ≥ 0.06,
  светлый конец ≥ 2:1)
- Скиллы дизайна из интернета подключены к процессу:
  frontend-design + dataviz (встроенные), interface-design,
  emil-design-eng, better-typography, better-colors, baseline-ui,
  web-design-guidelines (каталог ui-skills.com, выписки в
  data/design-skills/, gitignored)

### Исправлено
- **gate_runner --dry**: флаг не принимался argparse → exit 2 → волна
  считала «гейт отклонил» вместо dry_ok (поймано боевой волной)
- **chat_adapter**: 3 бага зондов negotiations — innerText null в
  headless (→ textContent-фолбэк), rowOf брал SECTION вместо
  negotiations-item (зонд переписан на итерацию по data-qa), статус-теги
  «отказ»/«просмотрен»/«не выбран» не мапились
- e2e-тест «темы» адаптирован под Shell (17/17 зелёные)

## [0.4.0-alpha] — 2026-11-29

Сайт = пульт: не только смотришь, но и управляешь (спека
docs/superpowers/specs/2026-11-29-pult-design.md).

### Добавлено
- **PUT /api/profile/candidate** {field, value}: whitelist из 6 полей —
  name/city/salary_floor/remote_only → profile.yml (merge ветки),
  tg/phone → engine-personal.yml answers (анкета откликов); гварды —
  CSRF, число/bool по типу; who в GET /api/profile отдаёт обновляемые
  поля (tg/phone с фолбэком на profile.yml)
- **PUT /api/job/<key>/status** {status, note}: канонический писатель
  tracker.set_status (source='ui'); заявки нет — строка создаётся
  add_row'ом с URL-маркером; статус только из states.yml; индекс не
  пересобирается — ленивая свежесть ближайшего GET
- **POST /api/action/scan|liveness**: такты отдельным процессом
  (Popen, stdout → data/action-<имя>.log), rate-limit 1/мин на
  действие (429), запуск в журнале profile-actions.log; гварды
  Host+CSRF, OPTIONS теперь разрешает POST
- **GET /api/captcha-queue**: events.jsonl waiting_human('hh') —
  только чтение, [{vid, status, title, ts}]
- UI: секция «Данные кандидата» в #/profile (форма + одна кнопка,
  PUT только по изменившимся полям), «Управление статусом» в
  #/job/:key (селект — зеркало states.yml + заметка, карточка
  перечитывается после успеха), панель «Пульт действий» + «Ждут
  тебя: N» на мониторе; e2e-пульт (+3 сценария, 17 всего);
  validate-секция 46

## [0.3.0-alpha] — 2026-11-28

### Добавлено
- **Страница профиля #/profile**: креды бордов (маскировка в GET,
  значения только через PUT, пустое = удалить с подтверждением),
  борды вкл/выкл и запросы поиска hh/rabota (yaml атомарно,
  журнал действий), «кто я» (просмотр profile.yml, резюме маскированы)
- Скан И волны читают реестр boards — выключенный борд нигде не работает
- hh.queries конфигурируются (дефолт — прежние 4); API-роуты
  GET/3×PUT под CSRF-гвардом; e2e профиля (+2 сценария, 14 всего);
  validate-секция 44

### Изменено
- rabota-запросы: пустая строка '' (широкая неотфильтрованная выдача)
  удалена осознанно — осталось 7 прицельных срезов; UI профиля не
  принимает пустые строки

## [0.2.1-alpha] — 2026-11-28

### Добавлено
- E2E-автотесты интерфейса: Playwright-смоук (12 сценариев — фильтры,
  группы статусов, поиск, деталь, deep-link, зарплаты, сироты, CSRF-403,
  темы, консоль) на контракт-верном мок-API; `npm run test:e2e`

### Безопасность
- CORS: точечный allowlist вместо `*` (звёздочка открывала локальный
  API любому сайту в браузере); CSRF-гвард fetch_jd (Sec-Fetch-Site +
  Origin), кросс-сайтовые запросы — 403; секция validate 43

## [0.2.0-alpha] — 2026-11-28

Движок откликов в репо, SQLite-индекс, витрина карточек, человеческий язык
интерфейса. Всё — с ревью каждой задачи и боевыми прогонами.

### Добавлено
- **engine/**: боевой движок из job-hunt — hh_worker (автомат состояний,
  1 вакансия = 1 процесс), rabota_respond, hirehi_extract, core (events/
  locks/letters/detectors/bootstrap); конфиг разрезан (engine.yml —
  политика, personal/secrets вне git); волны core/wave + wave_rabota
  (пул из pipeline, лок профиля, стопы); чат-адаптер; импорт истории
  (239 ноябрьских откликов); профили и events.jsonl развёрнуты локально
- **SQLite-индекс**: core/reindex.py — транзакционная пересборка канона
  (tmp+os.replace), staleness по mtime, FTS5-зонд + LIKE-fallback;
  API лениво следит за свежестью (Lock, retry WinError 5); GET /
  раздаёт собранный dashboard/dist
- **Витрина #/jobs**: карточки с фильтрами (6 групп статусов), FTS-поиск,
  сортировка, пагинация; деталь: таймлайн/JD (fetch по требованию →
  jds/)/итог оценки; карточки-сироты трекера — история видна
- **Человеческий язык**: словарь статусов, formatSalary (rabota
  dict-repr → «120 000 – 150 000 руб./мес.»), JD абзацами, русский
  монитор, пейджер без глотания кликов
- **Карта архитектуры** (#/arch): интерактивная схема, дорожная карта,
  журнал решений
- Планка Python 3.14+ (os.kill-семантика локов); leak-аудит
  (NOSCAN-инверсия, cookie/bearer/generic-secret, quotepath-фикс);
  security-фиксы: locks fail-closed, симметрия локов wave↔chat,
  exit-9-стоп; validate.py 23 → 42 секции

## [0.1.0-alpha] — 2026-11-27

Первый публичный срез: полный конвейер в dry-режиме + веб-монитор.

### Добавлено
- Ингест L0-L1: провайдеры hh (RSS), rabota.ru (api-web/v5), hirehi,
  Хабр.Карьера (SSR), vakradar (Playwright+challenge); дедуп по
  hh:{vacancy_id} + SimHash 64-бит; scan-history 17 колонок.
- Liveness-каскад: 404/h1-hard/soft с клаузным гардом/бот-стена,
  liveness-checks.tsv newer-wins.
- Детектор ghost-репостов: кластеры по сету слов тайтла + работодатель,
  межбордовые флаги (HOST_FOLDS).
- Оценка L2-L3: two-pass Importance (важность до чтения CV), режимы
  modes/triage.md + modes/oferta_ru.md, пороги 4.5/4.0/3.5/3.0 только
  в lib/score_action.py, Machine Summary YAML в отчётах.
- Факт-гвард писем: метрики/работодатели/проценты обязаны жить в
  cv-источниках; запрет-фразы тона.
- Трекер L5: append-only ledger, канон-статусы, follow-up-пины
  (идемпотентные), reply-watch классификатор, followup-sweep.
- Аналитика L6: воронка ever, velocity с цензурированием, калибровка
  полос (n<5 скрыта), ADVISORY ONLY.
- Движок L4: лестница гейтов → rebuild боевого движка в dry.
- CV-пайплайн: cv.md → payload → ATS-HTML → PDF (page-budget),
  нормализация типографики, nowrap-дефисы, check_layout (детерминированная
  проверка вёрстки).
- Cover-генератор: 4 промпта (why/problem/approach/tone), бюджет
  350-420 слов, em-dash замены с отчётом, факт-гвард.
- STAR-банк историй: seeds из cv.md, Provenance (спрос из отчётов),
  гвард цифр; interview-prep пакет по отчёту.
- Контакт-мост: cover/followup → data/outreach-queue/ для движка.
- Веб-монитор: core/dashboard_api.py (stdlib, 7 роутов) + React-дашборд
  (Vite + Recharts): KPI, воронка, источники, скоры vs пороги, ингест
  по дням, таблицы; темы светлая/тёмная.
- validate.py: 23 секции-теста фундамента и слоёв.
- Безопасность: секреты в core/secrets.py (env / config/secrets.yml),
  персональные данные и боевые данные вне git (.gitignore),
  init_workspace.py для развёртывания чистого клона.

[0.3.0-alpha]: https://github.com/MaltsevNikitaJu/careerops-ru/releases/tag/v0.3.0-alpha
[0.2.1-alpha]: https://github.com/MaltsevNikitaJu/careerops-ru/releases/tag/v0.2.1-alpha
[0.2.0-alpha]: https://github.com/MaltsevNikitaJu/careerops-ru/releases/tag/v0.2.0-alpha
[0.1.0-alpha]: https://github.com/MaltsevNikitaJu/careerops-ru/releases/tag/v0.1.0-alpha
