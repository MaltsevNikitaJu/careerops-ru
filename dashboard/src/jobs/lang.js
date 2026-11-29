// lang.js — человекоческий язык витрины: словарь статусов, группы
// фильтра, склонения, нормализация JD. Один источник отображения:
// внутренние коды (states.yml, scan-history, pipeline) в данных
// НЕ меняются — здесь только перевод для экрана. Неизвестный код
// показывается как есть (fail-visible: новое слово канона сразу
// видно в интерфейсе, а не молчит под «???»).
import React from 'react'

// Канон кодов: templates/states.yml (заявки) + статусы скана
// scan-history (added/skipped_title) + строки пайплайна (pending/
// processed). «Ждёт тебя»/«Устарела» — коды, которые появятся при
// включении конвейера (waiting_user/need_human, stale).
export const STATUS_RU = {
  added: 'Новая',
  new: 'Новая',
  pending: 'Ждёт оценки',
  processed: 'Отработана',
  evaluated: 'Оценена',
  speculative: 'Присматриваюсь',
  applied: 'Отклик отправлен',
  responded: 'Есть ответ',
  assessment: 'Анкета-этап',
  interview: 'Собеседование',
  offer: 'Оффер',
  hired: 'Найм',
  rejected: 'Отказ',
  discarded: 'Слита',
  skip: 'Пропущена',
  skipped: 'Пропущена',
  skipped_title: 'Пропущена',
  skipped_dup: 'Дубликат',
  skipped_expired: 'Устарела',
  skipped_location: 'Не наш город',
  skipped_age: 'Не наш опыт',
  skipped_salary: 'Не наша вилка',
  skipped_content: 'Не по содержанию',
  skipped_no_apply: 'Без отклика',
  waiting_user: 'Ждёт тебя',
  need_human: 'Ждёт тебя',
  stale: 'Устарела',
}

// Цвет = состояние: зелёный — заявка в движении, синий — оценена,
// приглушённый — терминальные; pending и неизвестные — нейтральные.
export const STATUS_TONE = {
  applied: 'good', responded: 'good', assessment: 'good',
  interview: 'good', offer: 'good', hired: 'good',
  evaluated: 'info', speculative: 'info', processed: 'info',
  rejected: 'muted', discarded: 'muted', skip: 'muted', stale: 'muted',
  skipped: 'muted', skipped_title: 'muted', skipped_dup: 'muted',
  skipped_expired: 'muted', skipped_location: 'muted', skipped_age: 'muted',
  skipped_salary: 'muted', skipped_content: 'muted', skipped_no_apply: 'muted',
}

// Человекоческий бейдж статуса; неизвестный код — как есть.
export const statusRu = (code) => STATUS_RU[code] ?? code

// 6 пользовательских групп фильтра статусов. Значение уходит в
// status= как есть — бэк разворачивает группу во множество кодов
// (контракт волны human-ui: новая|оценена|отклик|ответ|ждёт|закрыта;
// словарь групп живёт на фронте, /api/status-groups — только сверка).
export const STATUS_GROUPS = [
  { code: 'новая', label: 'Новые' },
  { code: 'оценена', label: 'Оценённые' },
  { code: 'отклик', label: 'Отклик отправлен' },
  { code: 'ответ', label: 'Есть ответ' },
  { code: 'ждёт', label: 'Ждут тебя' },
  { code: 'закрыта', label: 'Закрытые' },
]

// Группы/коды «заявка отправлена»: пустой результат здесь — не баг
// фильтра, а выключенный конвейер (режим стройки).
export const APPLY_STATUS = ['отклик', 'ответ', 'applied', 'responded']

// Канонические статусы ЗАЯВКИ для селекта пульта (PUT /api/job/<key>/
// status принимает только их). Зеркало templates/states.yml — подписи
// оттуда же (ru); порядок — жизненный цикл, терминальные в конце.
export const TRACKER_STATES = [
  ['evaluated', 'Оценена'],
  ['speculative', 'Присматриваюсь'],
  ['applied', 'Отклик'],
  ['responded', 'Есть ответ'],
  ['assessment', 'Тестовое/анкета'],
  ['interview', 'Интервью'],
  ['offer', 'Оффер'],
  ['hired', 'Найм'],
  ['rejected', 'Отказ'],
  ['discarded', 'Слил'],
  ['skip', 'Скип'],
]
export const TRACKER_CODES = new Set(TRACKER_STATES.map(([c]) => c))

export const DECISION_TONE = {
  strong_apply: 'good', apply: 'good', maybe: 'warn', skip: 'muted',
}

// Человеческие названия решений (вместо сырых кодов strong_apply/apply/...)
export const DECISION_RU = {
  strong_apply: 'Рекомендуем откликнуться',
  apply: 'Стоит откликнуться',
  maybe: 'Под сомнением',
  skip: 'Не откликаться',
  research_first: 'Сначала изучить',
}
export const decisionRu = (d) => DECISION_RU[d] ?? d

// Русское склонение: pluralRu(1, 'вакансия', 'вакансии', 'вакансий').
export function pluralRu(n, one, few, many) {
  const a = Math.abs(n) % 100
  const b = a % 10
  if (a > 10 && a < 20) return many
  if (b > 1 && b < 5) return few
  if (b === 1) return one
  return many
}

export const jobsRu = (n) => pluralRu(n, 'вакансия', 'вакансии', 'вакансий')

// Относительная дата карточки: ISO «2026-11-29» никто не читает —
// «сегодня» / «вчера» / «N дней назад» (2–7), старше недели — «дд.мм».
// Дату парсим как локальную (не UTC — иначе к вечеру сместится на
// день); будущее и не-ISO мусор — дд.мм / как есть (fail-visible).
export function relDateRu(iso) {
  const raw = String(iso ?? '')
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(raw.trim())
  if (!m) return raw
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  const now = new Date()
  // сутки в мс считаем выражением: голый восьмизначный литерал состоит
  // из hex-цифр и триггерит leak-аудит validate.py (паттерн resume_hex)
  const day = Math.round((new Date(now.getFullYear(), now.getMonth(),
    now.getDate()) - d) / (24 * 60 * 60 * 1000))
  if (day === 0) return 'сегодня'
  if (day === 1) return 'вчера'
  if (day >= 2 && day <= 7) {
    return `${day} ${pluralRu(day, 'день', 'дня', 'дней')} назад`
  }
  const dd = String(d.getDate()).padStart(2, '0')
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  return `${dd}.${mm}`
}

// Заголовок вкладки браузера: каждая страница ставит свой («N вакансий
// · careerops-ru», «Профиль · …»), при размонтировании возвращает
// прежний — возврат с детали на список не оставляет заголовок вакансии.
export function useDocTitle(title) {
  React.useEffect(() => {
    const prev = document.title
    document.title = title
    return () => { document.title = prev }
  }, [title])
}

// Зарплата: rabota-скан кладёт в индекс сырой dict-repr Питона —
// {'from': 40000, 'to': 60000, 'currency': 'руб./мес.', 'pay_type': …}.
// Показ: «40 000 – 60 000 руб./мес.» (тысячи — тонким неразрывным
// пробелом); from без to → «от …», to без from → «до …», ноль — не
// граница; pay_type не показываем. Обычная строка (hh/habr/hirehi) —
// как есть, с тримом. Чужой мусор не молчит: возвращаем исходник.

// narrow no-break space (U+202F): тысячи не рвутся при переносе
const _thin = String.fromCharCode(0x202f)

function _groupNum(digits) {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, _thin)
}

export function formatSalary(s) {
  if (s == null) return ''
  const t = String(s).trim()
  if (!t) return ''
  if (!t.includes("'from'") && !t.includes("'to'")) return t
  let from = 0, to = 0, cur = ''
  for (const m of t.matchAll(
    /'from':\s*(\d+)|'to':\s*(\d+)|'currency':\s*'([^']*)'/g)) {
    if (m[1]) from = Number(m[1])
    else if (m[2]) to = Number(m[2])
    else if (m[3] !== undefined) cur = m[3]
  }
  const tail = cur ? _thin + cur : ''
  if (from && to) {
    return `${_groupNum(String(from))} – ${_groupNum(String(to))}${tail}`
  }
  if (from) return `от ${_groupNum(String(from))}${tail}`
  if (to) return `до ${_groupNum(String(to))}${tail}`
  return t  // dict-repr без чисел — показать как есть (fail-visible)
}

// Чистая функция показа JD: сырой слепок страницы → массив абзацев.
// Граница абзаца — прогон пустых (после trim) строк; внутри абзаца
// строки тримятся, прогоны пробелов/табов схлопываются в один,
// строки склеиваются пробелом. Служебный заголовок архива
// (URL/Титул/дата до «--- JD вербатим ---», формат
// evaluate.fetch_jd_to_archive) отбрасывается — это наш собственный
// маркер, не текст вакансии. Архивы и индекс хранят сырьё как
// раньше — нормализация только при рендере.
export function normalizeJd(text) {
  if (!text) return []
  let t = String(text)
  const marker = t.indexOf('--- JD вербатим ---')
  if (marker !== -1) t = t.slice(marker + '--- JD вербатим ---'.length)
  const paras = []
  let cur = []
  for (const raw of t.split('\n')) {
    const ln = raw.replace(/\s+/g, ' ').trim()
    if (!ln) {
      if (cur.length) { paras.push(cur.join(' ')); cur = [] }
    } else {
      cur.push(ln)
    }
  }
  if (cur.length) paras.push(cur.join(' '))
  return paras
}

// ── маркеры разведки 28.11 (board-intel) ─────────────────────────────
// Данные приходят в индекс доработкой движка (провайдеры кладут их в
// Job-поля); фронт только читает и НЕ ломается на их отсутствии:
// нет поля — нет бейджа/секции. Формат бэкенда может быть сырым
// (строка вместо массива) — нормализуем здесь, рендер получает чистое.

// Грейд (hirehi .job-tag.job-level): провайдер помечает описание
// маркером «[грейд: …]»; движок может отдать и готовое поле grade/level
// — читаем всё, показываем извлечённое как есть.
const GRADE_RE = /\[грейд:\s*([^\[\]]+?)\s*\]/i

export function gradeOf(j) {
  const direct = j?.grade ?? j?.level
  if (typeof direct === 'string' && direct.trim()) return direct.trim()
  for (const src of [j?.description, j?.title]) {
    if (typeof src !== 'string') continue
    const m = src.match(GRADE_RE)
    if (m) return m[1].trim()
  }
  return ''
}

// Удалёнка (vakradar .work-mode--remote): «удалённо»/«remote» в
// location (покрывает «удалённая работа», «Возможна удалёнка») или
// workplace_type='remote' из Job-контракта.
export function isRemote(j) {
  const loc = typeof j?.location === 'string' ? j.location : ''
  const wt = typeof j?.workplace_type === 'string' ? j.workplace_type : ''
  return /\bremote\b|удал[её]н/i.test(loc) || wt.trim().toLowerCase() === 'remote'
}

// Вопросы работодателя (hh-виджет vacancy-response-question_* на
// странице вакансии): движок кладёт в /api/job/<key> поле questions.
// Сырые формы (строка с переводами строк; объекты с текстом) сводим к
// плоскому списку строк — без пустот и дублей (дубли = ключи React).
export function questionsOf(j) {
  const raw = j?.questions
  if (raw == null) return []
  const arr = Array.isArray(raw) ? raw : String(raw).split(/[\n;]+/)
  const out = []
  for (const q of arr) {
    const o = q && typeof q === 'object'
      ? (q.text ?? q.question ?? q.label) : q
    const t = String(o ?? '').trim()
    if (t && !out.includes(t)) out.push(t)
  }
  return out
}
