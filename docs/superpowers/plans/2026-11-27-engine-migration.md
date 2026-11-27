# Миграция движка откликов в careerops-ru — план внедрения

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Перенести движок откликов из `F:/pythonTrain/job-hunt/assistant/rebuild/` в `engine/` этого репо, сделать трекер единственной правдой об откликах и обеспечить запуск всего с одного корня — без единого байта персональных данных в публичном git.

**Architecture:** Слои сохранены: `engine/` — «тупые исполнители» (JSON на stdout + exit-код, 1 вакансия = 1 процесс), `core/` — решения, волны и трекер. Конфиг движка разрезан: политика коммитится (`config/engine.yml`), личное и секреты — вне git с шаблонами в `examples/`.

**Tech Stack:** Python 3.14+ (финальное ревью: `os.kill(pid, 0)` — проба живости только с 3.14; на ≤3.13 Windows fail-open; stdlib + pyyaml + requests; playwright — опционально для живых сессий). Тестовый раннер — `validate.py` (паттерн проекта, без pytest).

**Spec:** `docs/superpowers/specs/2026-11-27-engine-migration-design.md`

## Global Constraints

- Репо **публичный**: телефон, tg-ник, имя, ID резюме (8+ hex), x-token, cookie — только в gitignored-файлах. Каждый коммит проходит греп-аудит (Task 1 определяет паттерны, Task 13 — финальный гейт).
- Старая папка `F:/pythonTrain/job-hunt/` — **read-only**: копируем, не правим, не удаляем. После миграции сверить mtimes.
- Exit-коды воркеров hh (не менять): `0 applied | 1 not_applied | 2 captcha | 3 login_dead | 4 anti_ai | 5 blocked | 6 already | 7 invalid`.
- 1 вакансия = 1 subprocess-воркер (правило №7 спеки движка).
- `core/tracker.py` — единственный писатель `applications.md` / `status-log.tsv`. `events.jsonl` — внутренний журнал движка, формат строк не меняется.
- Все пути в engine/ — от корня репо через bootstrap, никаких абсолютных путей и `F:/`.
- validate.py-секции обязаны проходить на **чистом клоне** (без profiles/, без personal-конфигов): живых сессий в тестах нет.
- Канонический журнал истории — `F:/pythonTrain/job-hunt/assistant/data/events.jsonl` (276 строк). `rebuild/data/events.jsonl` — 2-строчный selftest с фейковым vid 999001, НЕ копируется.
- Директива на время миграции: старые волны в job-hunt не гоняем; на катауте (Task 13) — дельта-синк журнала и профилей, если старая папка всё же использовалась.

## Review Focus

1. **Утечка персональных данных в коммит** (телефон/tg/резюме-ID/x-token в engine/ или examples/) → `t_no_personal` (Task 1) грепает все tracked-файлы; `t_push_audit` (Task 13) грепает диффы каждого коммита ветки.
2. **Чистый клон падает вместо подсказки** (нет engine-personal.yml / profile.yml) → `personal_missing()` (Task 2) возвращает список; воркеры при отсутствии личного конфига печатают «заполни из examples/» и выходят кодом 8, а не traceback → проверяется в `t_engine_workers` (Task 6).
3. **Потеря ноябрьской истории** (events.jsonl не скопирован или перезаписан) → шаг копирования (Task 9) со сверкой числа строк до/после; `import_history` идемпотентен (Task 12, повторный прогон — 0 новых строк).
4. **Двойной отклик** (волна не знает истории) → `wave` фильтрует кандидатов через `Events.is_done` до запуска gate_runner → тест `t_wave_pools` (Task 10) на фикстуре с уже-откликнутым vid.
5. **Лок-файлы: гонка или вечная блокировка** → `t_engine_locks` (Task 3): второй acquire = отказ; протухший PID-лок = перезапись. Волна держит лок на весь цикл (Task 10).

---

### Task 1: Конфиг-каркас и защитный аудит

**Files:**
- Create: `config/engine.yml`, `examples/engine.yml`, `examples/engine-personal.yml`
- Create (локально, вне git): `config/engine-personal.yml`
- Modify: `.gitignore`, `validate.py`
- Modify (локально, вне git): `config/profile.yml`, `config/secrets.yml`

**Interfaces:**
- Produces: `config/engine.yml` со схемой: `pacing: {hh_pause_min, hh_pause_max, hh_long_after, hh_long_min, hh_long_max, rabota_pause: [int,int], hirehi_extract}`, `limits: {hh_per_wave, rabota_per_wave}`, `scam_title_re: [str]`, `skip_context_re: [str]`, `anti_ai_re: [str]`, `radio_pref_re: [str]`, `kz_markers: [str]`, `rabota_good_re: [str]`, `rabota: {queries: [str]}` — точные значения переносятся из `F:/pythonTrain/job-hunt/assistant/rebuild/core/config.yaml`, КРОМЕ candidate-блока, `rabota.resume_id`, `rabota.x_token`.
- Produces: `config/engine-personal.yml` (локально): `answers: {tg, city, salary, format, phone, experience, why}` (значения из старого config.yaml + hh_worker.ANSWERS), `letters: {paras: {bitrix,php,vue,react,node,python,full,front}, closers: [str]}` (из старого letters.py), `hirehi_letter: str` (из hirehi_worker.py). В `examples/` — те же ключи с плейсхолдерами `ПРИМЕР_...`.
- Produces: `profile.yml` дополнить `hh_resume_front: <hex>`, `hh_resume_full: <hex>` (значения из старого config.yaml); `secrets.yml` — ключ `rabota_x_token` (проверить существующий).
- Produces: `.gitignore` += `profiles/`, `config/engine-personal.yml`, `output/screenshots/`.
- Produces (validate.py): секция `t_engine_config` и `t_no_personal`; паттерны аудита как константа `PERSONAL_PATTERNS: list[tuple[str, str]]` (имя, regex): телефон `\+7[\s\d()-]{10,}`, tg-ник `@maltse[v]\w*`, hex-ID резюме `\b[0-9a-f]{38,}\b`, токен `x_token['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9]{24,}`, имя+фамилия `Мал[ь]цев` (два последних — литералы ника/фамилии; в доке и в validate.py пишутся через char-class/конкатенацию, чтобы аудит не трипгерил сам себя). Функция `tracked_files() -> list[Path]` через `git ls-files`.

- [ ] **Step 1: Добавить в validate.py секцию t_engine_config (падающую)**

Проверки: engine.yml парсится yaml; все ключи схемы выше присутствуют; в файле НЕТ ключей `candidate`, `resume_id`, `x_token` (assert not in text).

- [ ] **Step 2: Добавить секцию t_no_personal (падающую)**

`PERSONAL_PATTERNS`; для каждого tracked-файла (`git ls-files`) с расширениями .py/.yml/.md/.js/.jsx читаем текст и asserting ни один паттерн не матчится. Секция даёт осмысленный список (файл, паттерн).

- [ ] **Step 3: Запустить `python validate.py` — обе секции FAIL (файлов нет)**

- [ ] **Step 4: Создать конфиги и examples, обновить .gitignore, заполнить локальные personal/profile/secrets из старого config.yaml**

- [ ] **Step 5: `python validate.py` — обе секции PASS**

- [ ] **Step 6: Коммит (явные пути, никогда `git add .`)**

```bash
git add config/engine.yml examples/engine.yml examples/engine-personal.yml .gitignore validate.py
git status --short   # убедиться: engine-personal.yml НЕ в списке на коммит
git commit -m "engine: конфиг-каркас (политика коммитится, личное вне git) + аудит-гварды"
```

---

### Task 2: engine/core/bootstrap.py — пути и конфиг

**Files:**
- Create: `engine/__init__.py` (пустой), `engine/core/__init__.py` (пустой), `engine/core/bootstrap.py`
- Test: `validate.py` (секция `t_engine_bootstrap`)

**Interfaces:**
- Produces: `ROOT: Path` (корень репо = `Path(__file__).resolve().parents[2]`)
- Produces: `PROFILE_HH/PROFILE_RABOTA/PROFILE_HIREHI/PROFILE_SCAN: Path` = `ROOT/profiles/browser-profile-hh|-rabota|-hirehi|scan`; `EVENTS_PATH = ROOT/data/events.jsonl`; `SCREENSHOTS = ROOT/output/screenshots`
- Produces: `load_engine_config() -> dict` — merge: engine.yml (основа) + engine-personal.yml (ключ `personal`, если файл есть) + из profile.yml ключи `hh_resume_front/full` + из secrets ключ `rabota_x_token` (если есть). Отсутствующие файлы не падают.
- Produces: `personal_missing() -> list[str]` — имена отсутствующих из `['config/engine-personal.yml', 'config/profile.yml', 'config/secrets.yml']`.

- [ ] **Step 1: Секция t_engine_bootstrap (падающая):** ROOT существует и содержит `core/` и `engine/`; `load_engine_config()['pacing']['hh_pause_min']` существует; на чистом клоне без personal `personal_missing()` возвращает непустой список, а `load_engine_config()` не бросает.
- [ ] **Step 2: FAIL-прогон**
- [ ] **Step 3: Реализовать bootstrap.py**
- [ ] **Step 4: PASS-прогон**
- [ ] **Step 5: Коммит** `git add engine/__init__.py engine/core/__init__.py engine/core/bootstrap.py validate.py`

---

### Task 2b: Усиление leak-аудита (по security-ревью)

Порядок: исполняется сразу после Task 2, до Task 3. Источник: автоматическое security-ревью коммита Task 1 (3 × MEDIUM по самому реестру аудита) + Minor (d) из ревью Task 1.

**Files:**
- Modify: `validate.py` (PERSONAL_PATTERNS, AUDIT_EXTS → NOSCAN-механизм, t_no_personal; новая секция `t_audit_registry`)

**Interfaces:**
- Consumes: `tracked_files()` (Task 1).
- Produces: `NOSCAN_SUFFIXES = {.png,.jpg,.jpeg,.gif,.ico,.woff,.woff2,.ttf,.eot,.otf,.webp,.pdf}`, `NOSCAN_FILES = {"dashboard/package-lock.json"}` (sha512-хеши); аудит — ВСЕ остальные tracked-файлы, чтение errors='replace'.
- Produces: PERSONAL_PATTERNS += `("hh_cookie", r"hh_cookie['\"]?\s*[:=]\s*['\"]?\S{16,}")`, `("cookie_hdr", r"(?i)cookie:\s*\S{16,}")`, `("bearer", r"(?i)bearer\s+[A-Za-z0-9._-]{20,}")`, `("generic_secret", r"(?i)\b(secret|token|password|api_?key)\b\s*[:=]\s*['\"]?[A-Za-z0-9_+-]{24,}")`; phone → `r"(?:\+7|\b8)[\s\d().-]{10,}"`; resume_hex → `r"\b[0-9a-fA-F]{8,}\b"` (+ при легитимных 8+ hex в tracked-файлах — точечный `ALLOW_HEX` список с комментарием-обоснованием).
- Produces: placeholder-allowlist — матч игнорируется, если строка содержит `EXAMPLE|PLACEHOLDER|ПРИМЕР|XXX` (константа `PLACEHOLDER_RE`).
- Инвариант: ни один паттерн не матчит собственный исходник validate.py (конкатенации литералов при необходимости).

- [ ] **Step 1: Секция t_audit_registry (падающая):** для каждой пары (паттерн, синтетическая утечка) — детект в tmp-файле (UTF-8): телефон `+7 9xx…` и `8 9xx…`, hex 38 нижний/верхний регистр, cookie:, Bearer, token:>24, hh_cookie; НЕ детектит: `+7 XXX XXX-XX-XX`, CSS `#2a78d6`, 7-символьный sha, `EXAMPLE_TOKEN_PLACEHOLDER`.
- [ ] **Step 2: FAIL-прогон** → **Step 3: Реализация (реестр + NOSCAN + allowlist + самонесовпадение)** → **Step 4: Полный validate.py зелёный на реальном дереве (0 false positive)** → **Step 5: Коммит** `git add validate.py`

---

### Task 3: events.py + locks.py

**Files:**
- Create: `engine/core/events.py`, `engine/core/locks.py` (порт из `F:/pythonTrain/job-hunt/assistant/rebuild/core/` с заменой хвоста `__main__`-блоков на работу через bootstrap-пути)
- Test: `validate.py` (`t_engine_events`, `t_engine_locks`)

**Interfaces:**
- Produces: `class Events(path: Path)`: `append(platform, vid, event, status=None, **kw)` (assert status в STATUSES), `status_of(platform, vid) -> str|None`, `is_done(platform, vid) -> bool`, `waiting_human(platform=None) -> list[dict]` — порт без изменений логики.
- Produces: `class ProfileLock(profile_dir: Path, name="main")`: `acquire() -> bool`, `release()`, контекстный менеджер (занят → sys.exit(9)); протухший PID-лок перезаписывается — порт без изменений.

- [ ] **Step 1: t_engine_events (падающая):** на tmp-файле — append со статусом → status_of/is_done; append applied → is_done True; кривая строка JSON в файле не валит status_of.
- [ ] **Step 2: t_engine_locks (падающая):** tmp-каталог — acquire→True; повторный acquire→False; лок с мёртвым PID (например 999999) → acquire→True.
- [ ] **Step 3: FAIL-прогон обеих**
- [ ] **Step 4: Порт модулей (правки только путей в `__main__`-блоках)**
- [ ] **Step 5: PASS-прогон**
- [ ] **Step 6: Коммит** `git add engine/core/events.py engine/core/locks.py validate.py`

---

### Task 4: engine/core/letters.py

**Files:**
- Create: `engine/core/letters.py` (порт; PARAS/CLOSERS убраны из кода)
- Test: `validate.py` (`t_engine_letters`)

**Interfaces:**
- Produces: `build(title: str, seed: int = 0, texts: dict | None = None) -> str` — texts = `{"paras": {...}, "closers": [...]}`; при `texts=None` берёт из `load_engine_config()['personal']['letters']`; если personal отсутствует → возвращает `""` (письмо отключено). Гвард названия (порез <4 симв / литералы «вакансия») сохранён из порта.

- [ ] **Step 1: t_engine_letters (падающая):** с внедрёнными texts: `build("Frontend (Vue)")` содержит «Frontend (Vue)» и параграф; `build("ва")` → `""`; `build("")` → `""`; разные seed → разные closers; без texts на чистом клоне → `""`.
- [ ] **Step 2: FAIL-прогон**
- [ ] **Step 3: Порт с инжекцией texts**
- [ ] **Step 4: PASS-прогон**
- [ ] **Step 5: Коммит** `git add engine/core/letters.py validate.py`

---

### Task 5: engine/core/detectors.py

**Files:**
- Create: `engine/core/detectors.py` (порт; CONFIG → bootstrap.load_engine_config)
- Test: `validate.py` (`t_engine_detectors`)

**Interfaces:**
- Produces: `JS_STATE: str`, `JS_OPEN/JS_PICK_RESUME/JS_PICK_RESUME_OPTION/JS_LETTER/JS_TASKS/JS_BOXES/JS_OVERLAYS/JS_SUBMIT: str`, `state(pg) -> dict`, `in_negotiations(pg, vid) -> str` — порт без изменения JS-логики; regex-альтернации (`_ANTI`, `_PREF`) собираются из engine.yml.

- [ ] **Step 1: t_engine_detectors (падающая):** каждый JS_* и JS_STATE — синтаксически валиден (запись во tmp .js обёрткой `const f = <JS>;` + `node --check`); `radio_pref_re` и `anti_ai_re` из engine.yml компилируются в re; JS_STATE содержит эскейпнутую альтернацию anti_ai.
- [ ] **Step 2: FAIL-прогон**
- [ ] **Step 3: Порт**
- [ ] **Step 4: PASS-прогон**
- [ ] **Step 5: Коммит** `git add engine/core/detectors.py validate.py`

---

### Task 6: engine/hh_worker.py

**Files:**
- Create: `engine/hh_worker.py` (порт)
- Test: `validate.py` (`t_engine_workers`, часть hh)

**Interfaces:**
- Consumes: bootstrap (PROFILE_HH, EVENTS_PATH, SCREENSHOTS, load_engine_config), events.Events, letters.build, detectors.
- Produces: CLI `python engine/hh_worker.py <vid> [--full] [--dry]`; exit-коды — таблица из Global Constraints; JSON-эмит на stdout, лог — stderr. ANSWERS собирается из personal-конфига; при `personal_missing()` ≠ [] — печать «заполни config из examples/engine-personal.yml» и exit 8.

- [ ] **Step 1: t_engine_workers hh-часть (падающая):** модуль импортируется (importlib из пути); `--help` → exit 0; в исходнике файла нет литералов телефона/tg (PERSONAL_PATTERNS по этому файлу); симуляция personal_missing — функция `require_personal()` возвращает список и воркер не стартует (проверяется вызовом внутренней функции с подменённым конфигом).
- [ ] **Step 2: FAIL-прогон**
- [ ] **Step 3: Порт: пути → bootstrap, ANSWERS → конфиг, resume_id → hh_resume_front/full**
- [ ] **Step 4: PASS-прогон**
- [ ] **Step 5: Коммит** `git add engine/hh_worker.py validate.py`

---

### Task 7: engine/rabota_respond.py

**Files:**
- Create: `engine/rabota_respond.py` (новый, из порта rabota_worker.py — только отклик)
- Test: `validate.py` (`t_engine_workers`, часть rabota: `classify`)

**Interfaces:**
- Produces: `classify(http_status: int, error_code: str | None) -> str` — чистая функция: `200→applied`, `RESPONSE_ALREADY_SENT→already`, `VACANCY_NOT_FOUND→not_found`, `401→login_dead`, `429→rate_limited`, прочее `→unknown`.
- Produces: CLI `python engine/rabota_respond.py <vid> [--dry]` — сессия (me.json 401 → exit 3), create.json (cookie-авторизация, БЕЗ x_token), 429 → бэкофф 10–30с и один ретрай, events.append по итогам, JSON-эмит + exit-код (applied 0, already 6, login_dead 3, not_applied 1). resume_id из profile.yml (`rabota_resume_id`).
- Consumes: bootstrap (PROFILE_RABOTA, EVENTS_PATH), events.Events.

- [ ] **Step 1: t_engine_workers rabota-часть (падающая):** classify на всех пяти кейсах; `--help` → 0; импорт; в файле нет x_token-литерала.
- [ ] **Step 2: FAIL-прогон**
- [ ] **Step 3: Реализация (create-механика переносится из старого rabota_worker wave-цикла)**
- [ ] **Step 4: PASS-прогон**
- [ ] **Step 5: Коммит** `git add engine/rabota_respond.py validate.py`

---

### Task 8: engine/hirehi_extract.py

**Files:**
- Create: `engine/hirehi_extract.py` (порт hirehi_worker.py)
- Test: `validate.py` (`t_engine_workers`, часть hirehi)

**Interfaces:**
- Produces: CLI `python engine/hirehi_extract.py <url>` → JSON `{status, hh_id?, url?}`; профиль → PROFILE_HIREHI; вшитое письмо → `personal.hirehi_letter`.

- [ ] **Step 1: t_engine_workers hirehi-часть (падающая):** импорт; `--help` → 0; письмо не вшито в код (в файле нет строки «2,5 года»).
- [ ] **Step 2: FAIL-прогон** → **Step 3: Порт** → **Step 4: PASS** → **Step 5: Коммит** `git add engine/hirehi_extract.py validate.py`

---

### Task 9: Локальный путь гейтов + profiles/ + журнал

**Files:**
- Modify: `core/gate_runner.py:30` (`REBUILD = BASE / "engine" / "hh_worker.py"`), `core/browser.py` (путь профиля → `ROOT/profiles/scan`)
- Create: локально `profiles/browser-profile-hh|-rabota|-hirehi|scan/`, `data/events.jsonl` (копии из старой папки; НЕ коммитить — gitignored)
- Test: `validate.py` (`t_paths_local`)

**Interfaces:**
- Produces: копия профилей и журнала выполняется bash-скриптом в шаге (cp -r), число строк events.jsonl до/после сверяется; старая папка не изменяется (find -newer проверка в шаге).

- [ ] **Step 1: t_paths_local (падающая):** `gate_runner.REBUILD` = путь внутри репо и файл существует; профиль из `core/browser.py` лежит под `profiles/`; при отсутствии profiles/ секция SKIP с пометкой (чистый клон), но на развернутой машине — PASS.
- [ ] **Step 2: FAIL-прогон** → **Step 3: Правки gate_runner/browser.py + копирование: cp -r старых `assistant/browser-profile{-rabota,-hirehi}` → `profiles/`, `assistant/browser-profile` → `profiles/scan`, `assistant/data/events.jsonl` → `data/` (сверка wc -l до/после = 276; selftest-журнал из rebuild/data/ НЕ трогаем; find старой папки -newer маркера = пусто)** → **Step 4: PASS** → **Step 5: Коммит** `git add core/gate_runner.py core/browser.py validate.py` (копии не добавлять!)

---

### Task 10: core/wave.py — волна hh

**Files:**
- Create: `core/wave.py`
- Test: `validate.py` (`t_wave_pools`, часть hh)

**Interfaces:**
- Consumes: `Events.is_done` (Task 3), `ProfileLock` (Task 3), `engine.yml` pacing/limits, gate_runner как subprocess.
- Produces: `parse_pending(root: Path, host_filter: str) -> list[dict]` — строки Pending из `data/pipeline.md` с URL данного хоста → `[{vid|url, title}]` (для hh vid = цифры из `/vacancy/(\d+)`).
- Produces: CLI `python core/wave.py [N] [--dry]`: лок на `profiles/browser-profile-hh` (имя "wave") → кандидаты = parse_pending(hh) минус `Events.is_done('hh', vid)` → для каждого `subprocess python core/gate_runner.py <vid> (--live|--dry)` → счёт applied; пауза `pacing.hh_*` только после applied (длинная после каждого `hh_long_after`-го); `login_dead` → стоп волны; `--status` печатает waiting_human — это единственная поверхность капча-очереди после смерти старого оркестратора (дашборд-роут — в роадмапе после UI).
- Письма волн: короткие обкатанные письма движка (letters + personal-тексты, гвард названия) — факты в них канонизированы в cv-каноне; полноценный факт-гард в live-путь волн (`--letter` + verify_facts) — пункт роадмапа «письма волн через cover_draft», не этой миграцией.

- [ ] **Step 1: t_wave_pools hh (падающая):** на tmp-pipeline.md (3 строки: 2 hh + 1 rabota) — parse_pending(host hh) даёт 2 записи с vid и title; vid из уже-открытого Events-журнала отфильтрован функцией фильтра `exclude_done(candidates, events)`.
- [ ] **Step 2: FAIL** → **Step 3: Реализация** → **Step 4: PASS** → **Step 5: Коммит** `git add core/wave.py validate.py`

---

### Task 11: core/wave_rabota.py — волна rabota

**Files:**
- Create: `core/wave_rabota.py`
- Test: `validate.py` (`t_wave_pools`, часть rabota)

**Interfaces:**
- Consumes: parse_pending (Task 10), rabota_respond как subprocess (Task 7), tracker.add_row/set_status, ProfileLock на PROFILE_RABOTA, pacing.rabota_pause.
- Produces: CLI `python core/wave_rabota.py [N] [--dry]`: кандидаты = parse_pending(rabota.ru) с критерием допуска — позитивный фильтр `rabota_good_re` по титулу (боевой фильтр ноября; триаж/скоринг на rabota пока не работает — triage-log пуст, расширение оценки на rabota — отдельный пункт роадмапа после включения конвейера), минус scam-маски, минус `Events.is_done('rabota', vid)`; на `applied` → `tracker.add_row(company, role, score='N/A', source='wave_rabota', notes=f'rabota:{vid}')` + `set_status(applied)`; `already` → только events, без трекер-дубля (idempotency: перед add_row проверять notes `rabota:{vid}` в существующих строках).

- [ ] **Step 1: t_wave_pools rabota (падающая):** parse_pending(host rabota.ru) на той же фикстуре даёт 1 запись с url; маппер результата `tracker_action(status) -> 'add'|'skip'|'stop'` — pure-функция: applied→add, already→skip, login_dead→stop.
- [ ] **Step 2: FAIL** → **Step 3: Реализация** → **Step 4: PASS** → **Step 5: Коммит** `git add core/wave_rabota.py validate.py`

---

### Task 12: chat_adapter + import_history

**Files:**
- Create: `core/chat_adapter.py`, `core/import_history.py`
- Test: `validate.py` (`t_import_history`, `t_engine_workers`-смок chat_adapter)

**Interfaces:**
- chat_adapter: `run(headless: bool = True) -> Path` — браузер PROFILE_HH: negotiations-текст (порт check_negotiations) + чаты (порт read_chats, обработка cookie-баннеров) → парсинг «компания/роль/последнее сообщение/дата» → дописывает (не перезаписывает) список в `data/reply-candidates.json` (paste-формат этапа 5); скрины → output/screenshots/. **Лок-дисциплина: неблокирующий `ProfileLock(PROFILE_HH, "chat")` — если лок держит волна, печатаем «профиль занят волной» и выходим кодом 9 без запуска второго chromium** (урок 06.11: параллельный chromium на persistent-профиле убивает сессию). Импорт-смок: модуль импортируется, `--help` → 0.
- import_history: `map_row(csv_row: dict) -> dict` — статусы через константу `IMPORT_STATUS_MAP: dict[str, str]`: канон-алиасы states.yml как есть + разрешение немапящихся (решение строителя, оригинал сохраняется в notes): `no_answer→applied`, `просмотрен→applied`, `в работе→applied`, `скрининг_пройден→assessment`, `закрыто/закрыта→rejected`, `отозван!→discarded`, `пуш→applied`, `живой!→responded`, `приглашение!→interview`, `отклик?→applied`, `урок/блокер/инфра/pending/пусто→applied`; каждая строка получает notes `import_status=<оригинал>`. Score не-формата `X/5` → `'N/A'`. CLI `python core/import_history.py [--dry-run] [--csv PATH] [--from-events PATH]`: csv (default = старый tracker.csv, hh-история) + events-режим (rabota-ноябрь: строки `platform=rabota, status=applied` из канонического events.jsonl → tracker-строки `source=import-events`, score N/A — без них аналитика теряет целую платформу); пишет через tracker.add_row + set_status(source='import'); идемпотентен: пропуск vid, уже упомянутого в notes `hh:{vid}` / `rabota:{vid}`.

- [ ] **Step 1: t_import_history (падающая):** map_row синтетической фикстуры (формат колонок как в старом CSV: vacancy_id,date,company,position,salary,score,link,status,notes) → company/role верно, статус `отклик` → `applied`, `скрининг_пройден` → `assessment`, `приглашение!` → `interview`, оригинал в notes `import_status=`; score `23` → `N/A`; двойной прогон добавителя на одном трекере → второй раз 0 новых строк; events-фикстура (2 строки rabota applied) → 2 tracker-строки source=import-events.
- [ ] **Step 2: FAIL** → **Step 3: Реализация обоих модулей** → **Step 4: PASS + ручной dry-run импорта: `python core/import_history.py --dry-run` печатает ~243 замапленных строк** → **Step 5: Коммит** `git add core/chat_adapter.py core/import_history.py validate.py`

---

### Task 13: Запуск с одного места, доки, финальный аудит и пуш

**Files:**
- Create: `run.bat`, `АРХИТЕКТУРА.md` (правка секции движка), `README.md` (правка запуска), карта: `dashboard/src/architecture/mapData.js` (EXT-зона → внутренние узлы; коммит в ветку карты отдельным шагом после мерджа — здесь только заметка)
- Test: `validate.py` (`t_push_audit`), полный прогон всех секций

**Interfaces:**
- run.bat: проверка `python --version`, подсказка про `pip install requests pyyaml`, запуск `python core\dashboard_api.py`.
- t_push_audit: для каждого коммита `git rev-list main..HEAD` → `git show <sha>` дифф грепается на PERSONAL_PATTERNS; пусто = PASS.

- [ ] **Step 1: t_push_audit (падающая — секций нет)** → **Step 2: FAIL** → **Step 3: run.bat + правки README/АРХИТЕКТУРА + секция t_push_audit** → **Step 4: полный `python validate.py` — все секции зелёные**
- [ ] **Step 5: Ручной гейт перед пушем:** `git log --stat main..HEAD` глазами (никаких profiles/, events.jsonl, personal-файлов); `git show <каждый sha> | grep -E '<PERSONAL_PATTERNS>'` — пусто.
- [ ] **Step 6: Катаут-дельта-синк:** если старая папка использовалась после Task 9 — докопировать новые строки `assistant/data/events.jsonl` поверх и обновить профили, если сессии менялись; сверка wc -l.
- [ ] **Step 7: Push и smoke-задание Никите:** `python engine/hh_worker.py <vid> --dry` на живой сессии (единственный живой тест, вне validate.py).

---

## Само-ревью плана (выполнено)

- Покрытие спеки: все 12 пунктов «Порядок работ» из дизайна легли в Tasks 1–13 (пункт 12 карты — заметка в Task 13, отдельная ветка). Анти-цели отражены в Global Constraints.
- Пропорция: план короче суммы переносимого кода; тела функций не транскрибируются — только сигнатуры и тесты.
- Типы: `parse_pending(root, host_filter)` используется в Task 10 и 11 одинаково; `classify` определён в Task 7 до использования; PERSONAL_PATTERNS определён в Task 1 и переиспользуется в 6 и 13.
