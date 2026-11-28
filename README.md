# careerops-ru

[![Version](https://img.shields.io/badge/version-0.3.1--alpha-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Русскоязычная надстройка с веб-сервисом для поиска работы: скан бордов,
скоринг вакансий против CV до отклика, факт-гвард писем, трекер заявок и
локальный React-дашборд. Самостоятельная Python-реализация идей и флоу
открытого проекта **[career-ops](https://github.com/career-ops-hq/career-ops)**
(MIT), переписанная под RU-сегмент рынка труда — см. [«Происхождение»](#происхождение).

> ⚠️ **Альфа 0.3.1.** Интерфейсы меняются без предупреждения. Всё
> отправляемое (отклики, письма) прогоняется через dry-режим и
> факт-гварды, но используйте на свой риск и уважайте правила джоб-бордов.

## Что это и зачем

Философия унаследована от оригинала: **фильтр, а не спрей**. Каждая
вакансия проходит конвейер слоёв, и до отклика доходит меньшинство:

```
L0 источники → L1 ингест+дедуп → L2 оценка (LLM-режимы) → L3 гейты+пороги
→ L4 движок отклика (dry по умолчанию) → L5 трекер → L6 аналитика
```

| Слой | Что делает |
|---|---|
| Ингест | hh (RSS), rabota.ru (api-web), hirehi, Хабр.Карьера, vakradar; дедуп `hh:{id}` + SimHash |
| Liveness | 404/hard-soft expired с клаузным гардом/бот-стена — мёртвых не откликаем |
| Ghost-детект | кластеры репостов по работодателю+титулу, межбордовые флаги |
| Оценка | two-pass Importance (важность требований ДО чтения CV), вердикты A–G, пороги 4.5/4.0/3.5/3.0 |
| Факт-гвард | метрики/работодатели/проценты в письмах обязаны быть в cv-каноне |
| Трекер | append-only ledger, follow-up-пины, reply-watch, honest-аналитика (цензурирование, медианы n≥3) |
| CV-пайплайн | cv.md → ATS-HTML → PDF (page-budget), cover-генератор на 4 промптах, STAR-банк |
| Монитор | локальный API (stdlib) + React-дашборд с графиками |

Ключевой принцип двухслойности: **LLM никогда не генерит разметку и не
правит данные** — промпты в `modes/*.md` оценивают и пишут тексты,
детерминированный Python решает, собирает и блокирует.

## Установка

Зависимости: Python **3.14+** (семантика `os.kill(pid, 0)` на Windows —
от неё зависит fail-closed проба локов движка; на ≤3.13 она молча
ломается), `requests`, `pyyaml`, `playwright`
(для vakradar и PDF); Node 20+ — только для дашборда.

```bash
git clone https://github.com/MaltsevNikitaJu/careerops-ru
cd careerops-ru

python -m pip install requests pyyaml playwright
python -m playwright install chromium

# развернуть рабочие файлы из шаблонов (конфиги, data/, заголовки TSV)
python core/init_workspace.py
```

Затем заполнить своими данными (всё это вне git):

- `config/profile.yml` — профиль кандидата, пороги, каденция follow-up;
- `config/secrets.yml` — токены бордов (шаблон `examples/secrets.example.yml`);
- `cv.md` — канон фактов опыта (формат — `examples/cv.example.md`);
- `data/blacklist.md` — компании/паттерны, с которыми не работаем.

Проверка фундамента: `python validate.py` (44+ секций тестов).

### Веб-дашборд

```bash
python core/dashboard_api.py        # локальный API, http://127.0.0.1:8765
cd dashboard && npm install && npm run dev   # http://localhost:5180
```

Либо всё сразу с одного места: `run.bat` (проверит python/модули,
подскажет про волны и поднимет API).

E2E-смоук витрины (Playwright на мок-API — без Python и боевых данных):
`cd dashboard && npm install && npx playwright install chromium && npm run test:e2e`.

### Движок откликов

Движок живёт в `engine/` (воркеры hh/rabota/hirehi, 1 вакансия = 1
процесс); волны и решения — в `core/`. Запуск:

```bash
python core/wave.py 5 --dry   # волна hh: 5 вакансий без сабмита (пауз нет)
python core/wave.py 5         # боевая волна hh (паузы 8–12/25–35 мин)
python core/wave.py --status  # капча-очередь hh (waiting_human), без лока
python core/wave_rabota.py 5  # волна rabota: good_re-фильтр, скор N/A в трекер
python core/chat_adapter.py   # чаты hh → data/reply-candidates.json
python core/import_history.py --dry-run   # импорт старой истории откликов
```

Единственный писатель трекера — `core/tracker.py`; `data/events.jsonl` —
внутренний журнал воркеров. Личное (ответы анкет, письма, токены,
hex-id резюме) — в `config/engine-personal.yml` + `config/profile.yml`
+ `config/secrets.yml`, всё вне git; для чистого клона — шаблон
`examples/engine-personal.yml` (без него воркеры выходят кодом 8 с
подсказкой, а не traceback). Боевые браузерные профили лежат в
`profiles/` (вне git) — на новую машину копируются вручную.

## Интерфейс

Дашборд — несколько экранов (hash-роутинг):

- **`#/jobs` — витрина вакансий**: карточки из индекса с фильтрами
  (борд, группа статуса, скор-полоса), FTS-поиск, сортировка,
  пагинация; в детали — таймлайн, JD по требованию (`fetch_jd`
  подтягивает текст в `jds/`), итог оценки, ссылка на борд.
- **`#/profile` — профиль**: креды бордов (в GET маскированы, правка
  через PUT под CSRF-гвардом), реестр бордов вкл/выкл (гейтит скан
  и волны), запросы поиска hh/rabota, блок «кто я» (просмотр
  `profile.yml`).
- **`#/arch` — карта архитектуры**: интерактивная схема слоёв, рабочие
  циклы, швы, дорожная карта и журнал решений.

Режим «только Python»: API раздаёт собранный `dashboard/dist` — для
пользования достаточно Python; Node нужен только для разработки
интерфейса (`cd dashboard && npm run build`).

## Безопасность данных

- Персональные данные (профиль, CV, токены, cookie-сессии, история
  откликов, отчёты, JD-архивы) **не попадают в репозиторий** — см.
  `.gitignore`; шаблоны без данных лежат в `examples/`.
- Секреты читаются через `core/secrets.py`: переменная окружения или
  `config/secrets.yml` (локальный, вне git).
- API дашборда слушает только 127.0.0.1. Боевые TSV/MD только читает;
  пишет ограниченно: конфиги профиля (PUT `/api/profile/*` под
  CSRF-гвардом через канонических врайтеров) и кэш JD в `jds/` —
  только по явному `fetch_jd=1`.

## Версии и откаты

- SemVer + [CHANGELOG.md](CHANGELOG.md); релизы тегами `vX.Y.Z`.
- Откат: `git checkout vX.Y.Z` (или `git revert` для точечных правок).

## Происхождение

Проект — независимая реализация на Python, вдохновлённая открытым
[career-ops](https://github.com/career-ops-hq/career-ops) (MIT):
позаимствованы идеи и механики (скоринг вакансий против CV, two-pass
Importance, факт-гвард писем, liveness-проверки, ghost-детект,
interview-prep). Исходный код оригинала не включён; отличия — RU-борды
вместо западных ATS, конвейер с автоматическим откликом вместо
«человек жмёт Submit», веб-монитор на React. Спасибо авторам career-ops
 за методологию.

## Лицензия

[MIT](LICENSE) © 2026 Nikita Maltsev. Атрибуция career-ops — в тексте
лицензии и секцией выше.
