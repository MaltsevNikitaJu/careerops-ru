# Режим oferta_ru — полная оценка A–G (+H при ≥4.5)

Читаешь: этот файл + `modes/_brief.md` + `cv.md` + JD вакансии
(раннер подаёт `jds/{hash}.txt` — вербатим, он же архив).

## Дух оценки

Скорая оценка против совпадение с карьерой, НЕ количество кейвордов.
Глобальный балл 1–5 — целостное суждение, НЕ среднее. Пороги — только
в `lib/score_action.py` (4.5/4.0/3.5/3.0), ты их не пересчитываешь.
Асимметрия: ложное «не откликаться» дороже ложного «пойдём смотреть» —
догадка (inferred) не бывает критичной.

## Порядок

**Гейты (до блока A):**
0. liveness: раннер уже отсеял мёртвых; JD на руках = прошли
1. blacklist: маски data/blacklist.md по компании/титулу → стоп-вопрос
2. dealbreaker: Hard DQ из брифа → SKIP с причиной
3. агентство: «наш клиент» без имени компании → пометь, спросить

### Блок A — Сводка роли
Таблица: архетип / домен / грейд / удалёнка / формат. Гео-мISMATCH:
локация в шапке vs текст JD противоречит → одна флаг-строка с цитатой.
Звонки/офис без удалёнки = hard blocker.

### Блок B — Match с CV (ядро; TWO-PASS, строго)
**Pass 1 (до чтения cv.md!):** таблица требований ТОЛЬКО из JD:
| Требование | Importance | JD-сигнал |
Importance — 5 полос: critical/high/meaningful/preferred/low_signal ×
тир доказательства: **stated** (must-have, дословная цитата), **structural**
(секция «Требования» vs «Желательно», повторяемость), **inferred** (рыночная
догадка — НЕ может быть critical/high, не попадает в hard_stops).
Бюджет 12 строк; сортировка важность↓, внутри полосы unmet раньше met.
**Pass 2 (теперь cv.md):** добавь колонки Match (✅ Strong/⚠️ Partial/❌ Gap)
и Evidence (цитата из cv.md). Importance НЕ пересматривается — что написал
в Pass 1, то свято. На каждый ❌/⚠️ у critical/high — interview-risk + mitigation.

### Блок C — Уровень и стратегия
Грейд-матч (джуниор-мид-сеньор против 2.5 года). Даунлевел: «продать не лгa».

### Блок D — Комп
`advertised_comp` = дословная цифра JD или null (никогда оценка).
Классификация типа компании → надёжность цифр. Нет цифры — 2 строки, всё.

### Блок E — Культурные сигналы
Из JD: процессы (спринты/ревью), стиль текста, red flags токсичности.
Против culture_screen из брифа.

### Блок F — STAR-истории (6–10)
Какие истории из cv.md закрывают вопросы этой вакансии
(S/T/A/R + Reflection). Плюс — в story-bank позже.

### Блок G — Легитимность объявления (ghost-детект)
Вердикт: **High Confidence / Proceed with Caution / Suspicious**.
Сигналы: свежесть (posted: из pipeline), качество текста, репосты
(данные раннера из detect_reposts), наш скам-паттерн:
Aston-сеть / крипто-обёртки / «инвестиции» / сбор данных без компании /
зарплата сильно выше рынка. Suspicious → «Research first», скор НЕ меняет.
Никогда не ставь Suspicious без конкретного сигнала.

### Вердикт
`## Verdict` — одно предложение-лид. `## Score: X.X/5` + rationale по
5 измерениям (Match CV, North Star, Comp, Culture, Red flags).
`## Machine Summary` YAML последним:

```yaml
score: 4.2
decision: apply          # strong_apply|apply|maybe|skip
legitimacy: high_confidence
advertised_comp: "150 000–180 000 ₽"   # или null
requirement_importance:
  - {req: Vue 3, importance: critical, tier: stated, match: strong}
  - {req: React, importance: meaningful, tier: structural, match: gap}
score_evidence: {match_cv: supported, north_star: supported, comp: partial}
gaps: [React, GraphQL]
positioning_band: mid
```

### Блок H (только score ≥4.5)
Черновики: письмо отклика (новый тон: просто, неформально, без «старт
сразу», с реальным названием вакансии), ответы на типовые вопросы формы.

## Куда писать

`reports/{NNN}-{company-slug}-{date}.md` — номер из раннера, JD-архив
уже в jds/. Раннер уносит Machine Summary в трекер.
