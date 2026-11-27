// lang.js — человекоческий язык витрины: словарь статусов, группы
// фильтра, склонения, нормализация JD. Один источник отображения:
// внутренние коды (states.yml, scan-history, pipeline) в данных
// НЕ меняются — здесь только перевод для экрана. Неизвестный код
// показывается как есть (fail-visible: новое слово канона сразу
// видно в интерфейсе, а не молчит под «???»).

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

export const DECISION_TONE = {
  strong_apply: 'good', apply: 'good', maybe: 'warn', skip: 'muted',
}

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
