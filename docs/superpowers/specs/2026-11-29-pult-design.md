# Дизайн: пульт управления (полноценный) — 29.11

## Замысел

Сайт = ПУЛЬТ: не только смотришь, но и управляешь. Профиль уже умеет
креды/борды/запросы. Добавляем управление вакансиями и кандидатом.

## Что добавляем

### 1. Редактирование профиля кандидата (#/profile)

PUT /api/profile/candidate {field, value}:
- name, city, salary_floor, remote_only, tg, phone
- Эти поля живут в config/profile.yml → config/engine-personal.yml
- Гвард: валидация формата (город — строка, флор — число, remote_only — bool)
- В UI: форма с инпутами + «Сохранить» по полю

### 2. Управление статусами вакансий (#/jobs → деталь)

PUT /api/job/<key>/status {status, note}:
- Меняет статус заявки через core/tracker.py (канонический писатель)
- Валидный статус из states.yml
- В UI: селект статуса в детали + кнопка «Обновить»
- Таймлайн обновляется

### 3. Запуск тактов (кнопки на мониторе)

POST /api/action/scan {} → subprocess core/scan.py
POST /api/action/liveness {} → subprocess core/check_liveness.py
POST /api/action/wave_dry {board: 'hh'|'rabota'} → subprocess core/wave.py --dry
- Ответ: {started: true, pid: N}
- В UI: кнопки «Сканировать», «Проверить актуальность», «Пробная волна»
- Безопасность: POST-only + CSRF-гвард + rate-limit (не чаще 1/мин)

### 4. Капча-очередь на экране

GET /api/captcha-queue → events.jsonl waiting_human (уже есть в wave --status)
- В UI: панель на мониторе «Ждут тебя: N вакансий»
- Клик → список с vid + кнопка «Открыть на hh»

## Что НЕ делаем в этой волне

- Боевые волны из UI (POST /api/action/wave_live) — отдельная волна, после обкатки dry
- Автофетч JD при открытии — только по кнопке (текущее поведение)
- Автосохранение статусов — только по кнопке «Обновить»

## Безопасность

- Все POST/PUT: CSRF-гвард (_same_site) + Host-гвард
- PUT статусов: только канонические статусы из states.yml
- POST тактов: rate-limit 1/мин per action, логирование в profile-actions.log
- Креды: только PUT (никогда не читаются обратно)
