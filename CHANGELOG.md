# Changelog

Формат: Keep a Changelog, версии SemVer. Альфа-серия 0.x — интерфейсы
могут меняться без предупреждения.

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

[0.1.0-alpha]: https://github.com/MaltsevNikitaJu/careerops-ru/releases/tag/v0.1.0-alpha
