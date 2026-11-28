# Страница профиля — дизайн + план

Дата: 2026-11-28 · Ветка: feature/profile-page (от main) · Спека: карта v5+ (rm-profile), пульт-принцип (решение 28.11)

## Дизайн (кратко)

Три зоны на `#/profile`, данные — ТОЛЬКО конфиги, новая логики записи не рождается:

1. **Креды бордов**: токены API-бордов → `config/secrets.yml` (gitignored). GET возвращает
   маскированные значения (последние 4 символа), PUT заменяет целиком — полное значение
   никогда не возвращается на страницу. Сессии бордов живут в профилях браузера — UI
   показывает только их наличие (файл существует), не трогает.
2. **Где ищем**: борды вкл/выкл → `engine.yml: boards:` (скан и волны читают реестр);
   запросы поиска → `engine.yml: hh.queries` (сейчас зашиты в провайдере) и
   `rabota.queries` (уже есть). Права: yaml-структура переписывается целиком с
   автогенерированной шапкой-комментарием (исходные комментарии — в git-истории;
   осознанный компромисс волны).
3. **Кто я**: read-only просмотр profile.yml — имя/город/флор/удалёнка/пороги/каденция,
   ID резюме (маскированно: первые 6 симв), наличие cv.md.

**Безопасность**: все PUT — под CSRF-гвардом `_same_site` (как fetch_jd), чужой Origin → 403.
Значения кредов проходят только через память запроса → secrets.yml; в индекс/git не попадают
(аудит прежний + маска в GET). Журнал действий: каждая PUT пишет строку в ledger-стиле
`data/profile-actions.log` (append-only, gitignored).

## Контракт API

- `GET /api/profile` → `{who: {name, city, salary_floor, remote_only, thresholds,
  cadence, resumes: {front_masked, full_masked}, cv_exists}, creds: [{key, label,
  masked, set}], boards: [{id, label, enabled, source}], queries: {hh: [...],
  rabota: [...]}}`
- `PUT /api/profile/creds` `{key, value}` → `{ok, masked}`; пустой value → удаление ключа
- `PUT /api/profile/boards` `{id, enabled}` → `{ok}`
- `PUT /api/profile/queries` `{board: 'hh'|'rabota', queries: [str]}` → `{ok}`
- Все PUT: не-сайт-источник → 403 `{"error": "CSRF-гвард"}`; неизвестные ключи → 400.

## Задачи

### T1 (бэк): core/profile_admin.py + роуты + чтение конфига сканом
- `core/profile_admin.py`: read_profile() (маскировка creds/resumes), put_cred/put_board/
  put_queries с валидацией, yaml-запись engine.yml/secrets.yml (merge по ключам,
  шапка-комментарий), журнал profile-actions.log; известные креды: rabota_x_token
  (реестр CRED_LABELS, расширяем).
- Роуты в dashboard_api (GET + 3 PUT с _same_site-гвардом).
- scan.py: PORTALS-реестр уважает engine.yml `boards:` (default true); providers/hh.py:
  queries из engine.yml `hh.queries` (default — текущие 4).
- validate секция 44: tmp-ROOT фикстуры — GET маскирует/не отдаёт значения, PUT creds
  обновляет файл и журнал, boards-переключатель меняет реестр скана, queries едут в
  провайдер, CSRF 403, чистый клон: GET с дефолтами.
- Только core/, validate.py; git запрещён; validate ×2 GREEN.

### T2 (фронт): dashboard/src/profile/ + роут #/profile
- ProfilePage: три секции卡片ами; креды — инпут с маской + «заменить» + пустое значение
  = удалить; борды — переключатели с подписями; запросы — textarea (строка = запрос) с
  сохранением; кто-я — плитки; ошибки/успех инлайн; токены темы; нав-ссылка «Профиль»
  (все topbar); Esc-независимо (обычная страница).
- e2e: +2 теста (профиль грузится с моком; PUT creds 403 при CSRF-имитации не роняет UI)
  — мок-эндпоинты дополнить.

### T3 (контроллер): личный прогон (смоук PUT на tmp-конфигах → откат), e2e ×2,
validate ×2, ревью волны, карта v9 (rm-profile done), CHANGELOG, merge → push main.
