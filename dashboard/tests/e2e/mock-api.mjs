// mock-api.mjs — контракт-верный мок core/dashboard_api.py для e2e-смоука
// витрины. Node stdlib (http), без серверных зависимостей: тесты фронтенда
// не зависят от Python, боевого index.db и сети.
//
// Контракт — ДОСЛОВНО core/dashboard_api.py: поля items = JOBS_COLS
// (job_key/url/title/company/portal/posted/first_seen/status/score/
// decision/tracker_num/hh_id) + has_jd + has_report; {total, items};
// фильтры portal/status-группа/score_min/q/sort/page (страница 24);
// группы статусов — реестр STATUS_GROUPS; деталь = колонки + jd_text +
// report{num,score,decision} + timeline[{date,from,to,source}] +
// jd_fetched + questions (hh-виджет анкеты, разведка 28.11 — кладётся
// в боевой API доработкой движка);
// ?fetch_jd=1 → 403 CSRF-гвард. Профиль (#/profile):
// GET /api/profile — canned-данные (все значения выдуманные),
// PUT /api/profile/{creds,boards,queries,candidate} и
// PUT /api/job/<key>/status → всегда 403 CSRF-гвард
// (canned-кейс, см. ниже). Пульт (#/): GET /api/captcha-queue —
// очередь waiting_human; POST /api/action/{scan,liveness} — canned
// {started, pid}. CORS не нужен: в e2e фронт
// ходит через vite-прокси (same-origin).
//
// Осознанные отличия от боевого API (только внутри canned-логики):
//  - q ищется подстрокой (без регистра) по title+jd_text; боевой делает
//    FTS-префикс-токены + LIKE по титулу — на однословных латинских
//    тестовых запросах поведение совпадает;
//  - ?fetch_jd=1 отвечает 403 всегда: canned-кейс «внятная ошибка» —
//    в e2e браузер честный same-origin и реальный гвард бы пропустил;
//  - профильные PUT отвечают 403 всегда — тот же canned-кейс CSRF: e2e
//    проверяет внятную инлайн-ошибку фронтенда, а не запись в конфиги.
//
// Запуск: E2E_API_PORT=8799 node tests/e2e/mock-api.mjs (порт из env;
// в e2e его поднимает webServer из playwright.config.mjs).
import http from 'node:http'

const PORT = Number(process.env.E2E_API_PORT || 8799)
const JOBS_PAGE = 24  // как JOBS_PAGE в dashboard_api.py

// Реестр групп статусов — зеркало STATUS_GROUPS из core/dashboard_api.py
// (сверка фронта: /api/status-groups).
const STATUS_GROUPS = {
  'новая': ['added', 'pending'],
  'оценена': ['evaluated', 'processed'],
  'отклик': ['applied'],
  'ответ': ['responded', 'offer', 'hired'],
  'ждёт': ['speculative', 'assessment', 'interview'],
  'закрыта': ['rejected', 'discarded', 'skip', 'skipped_title',
    'skipped_dup', 'skipped_expired', 'skipped_location', 'skipped_age',
    'skipped_salary', 'skipped_content', 'skipped_no_apply'],
}

// Canned-витрина: 30 позиций, все компании выдуманные. Специальные
// кейсы (см. jobs.spec.mjs): hh:101 — JD+отчёт+максимальный скор;
// hh:102 — без JD, но с url (цель fetch_jd-403); rabota:601 —
// dict-repr зарплаты; trk:204 — сирота трекера без url.
// Поля в скобках — только для деталей (_jd/_report/_timeline), в
// /api/jobs не попадают.
const SPECS = [
  // --- hh (17) ---
  ['hh:101', 'Zephyr Backend Developer (Go)', 'Zephyrdata Labs', 'hh', '2026-11-22', 'evaluated', 4.6, 'strong_apply', 117, '101', '250 000 – 300 000 ₽', 'https://hh.ru/vacancy/101', true,
    [{ num: 41, score: 4.6, decision: 'strong_apply' }],
    [{ date: '2026-11-10', from: '-', to: 'speculative', source: 'import' }],
    'URL: https://hh.ru/vacancy/101\nТитул: Zephyr Backend Developer (Go)\nДата: 2026-11-22\n--- JD вербатим ---\nПлатформа Zephyrdata: бэкенд на Go, высокая нагрузка, микросервисы.\n\nЧто делать: проектирование сервисов на Go, код-ревью, участие в архитектуре.\n\nСтек: Go, PostgreSQL, Kafka, Kubernetes.'],
  ['hh:102', 'DevOps инженер (SRE)', 'Oblachnye Sistemy', 'hh', '2026-11-24', 'added', null, '', '', '102', '', 'https://hh.ru/vacancy/102', false, [], [], null],
  ['hh:103', 'Frontend-разработчик React', 'Kvantsoft', 'hh', '2026-11-21', 'added', null, '', '', '103', '180 000 – 220 000 ₽', 'https://hh.ru/vacancy/103', false, [], [], null],
  ['hh:104', 'Python-разработчик (Django)', 'Teplitsa Digital', 'hh', '2026-11-20', 'pending', null, '', '', '104', '', 'https://hh.ru/vacancy/104', false, [], [], null],
  ['hh:105', 'Data Engineer', 'Severny Potok', 'hh', '2026-11-19', 'evaluated', 4.1, 'apply', '', '105', '', 'https://hh.ru/vacancy/105', false,
    [{ num: 40, score: 4.1, decision: 'apply' }], [], null],
  ['hh:106', 'Аналитик BI', 'Meridian Retail', 'hh', '2026-11-18', 'evaluated', 3.2, 'skip', '', '106', '', 'https://hh.ru/vacancy/106', false,
    [{ num: 39, score: 3.2, decision: 'skip' }], [], null],
  ['hh:107', 'Java-разработчик', 'Baltiysky Koder', 'hh', '2026-11-17', 'processed', null, '', '', '107', '', 'https://hh.ru/vacancy/107', false, [], [], null],
  ['hh:108', 'Тестировщик QA', 'Probachek Lab', 'hh', '2026-11-11', 'processed', null, '', '', '108', '', 'https://hh.ru/vacancy/108', false, [], [], null],
  ['hh:109', 'Мобильный разработчик (Kotlin)', 'Sotovy Gorod', 'hh', '2026-11-16', 'skipped_title', null, '', '', '109', '', 'https://hh.ru/vacancy/109', false, [], [], null],
  ['hh:110', 'Руководитель разработки', 'Uprava Tech', 'hh', '2026-11-14', 'responded', null, '', 113, '110', '', 'https://hh.ru/vacancy/110', false, [],
    [{ date: '2026-11-12', from: '-', to: 'applied', source: 'import' },
      { date: '2026-11-14', from: 'applied', to: 'responded', source: 'chat' }], null],
  ['hh:111', 'Веб-разработчик (PHP)', 'Stary Skript', 'hh', '2026-11-13', 'skipped_expired', null, '', '', '111', '', 'https://hh.ru/vacancy/111', false, [], [], null],
  ['hh:112', 'Системный аналитик', 'Grafos Logika', 'hh', '2026-11-12', 'speculative', null, '', 114, '112', '', 'https://hh.ru/vacancy/112', false, [],
    [{ date: '2026-11-12', from: '-', to: 'speculative', source: 'manual' }], null],
  ['hh:113', 'Инженер по нагрузке', 'Nagruzka Pro', 'hh', '2026-11-11', 'interview', null, '', 115, '113', '', 'https://hh.ru/vacancy/113', false, [],
    [{ date: '2026-11-10', from: '-', to: 'applied', source: 'wave' },
      { date: '2026-11-11', from: 'applied', to: 'interview', source: 'chat' }], null],
  ['hh:114', 'Разработчик C++', 'Sterzhen Code', 'hh', '2026-11-10', 'skipped_salary', null, '', '', '114', '', 'https://hh.ru/vacancy/114', false, [], [], null],
  ['hh:115', 'Product-менеджер', 'Vektor Produkt', 'hh', '2026-11-09', 'pending', null, '', '', '115', '', 'https://hh.ru/vacancy/115', false, [], [], null],
  ['hh:116', 'Верстальщик', 'Maket Master', 'hh', '2026-11-08', 'added', null, '', '', '116', '', 'https://hh.ru/vacancy/116', false, [], [], null],
  ['hh:117', 'Teamlead Python', 'Siniy KIT', 'hh', '2026-11-23', 'applied', null, '', 118, '117', '300 000 – 350 000 ₽', 'https://hh.ru/vacancy/117', false, [],
    [{ date: '2026-11-22', from: '-', to: 'applied', source: 'wave' }], null],
  // --- rabota (8); зарплата — сырой dict-repr, как кладёт rabota-скан ---
  ['rabota:601', 'Аналитик данных', 'Чистые Данные', 'rabota', '2026-11-23', 'added', null, '', '', '', "{'from': 120000, 'to': 160000, 'currency': 'руб./мес.', 'pay_type': 'month'}", 'https://rabota.ru/vacancy/601', false, [], [], null],
  ['rabota:602', 'Менеджер по продажам', 'Теплый Звонок', 'rabota', '2026-11-21', 'added', null, '', '', '', "{'from': 80000, 'currency': 'руб./мес.', 'pay_type': 'month'}", 'https://rabota.ru/vacancy/602', false, [], [], null],
  ['rabota:603', 'Бухгалтер', 'Счетоводъ', 'rabota', '2026-11-20', 'skipped_title', null, '', '', '', '', 'https://rabota.ru/vacancy/603', false, [], [], null],
  ['rabota:604', 'Кладовщик', 'Логистика Плюс', 'rabota', '2026-11-19', 'added', null, '', '', '', '', 'https://rabota.ru/vacancy/604', false, [], [], null],
  ['rabota:605', 'Курьер', 'Быстрая Нога', 'rabota', '2026-11-18', 'skipped_expired', null, '', '', '', '', 'https://rabota.ru/vacancy/605', false, [], [], null],
  ['rabota:606', 'Оператор call-центра', 'Голос Сети', 'rabota', '2026-11-17', 'added', null, '', '', '', "{'to': 45000, 'currency': 'руб./мес.', 'pay_type': 'month'}", 'https://rabota.ru/vacancy/606', false, [], [], null],
  ['rabota:607', 'Администратор', 'Резиденция Дом', 'rabota', '2026-11-16', 'rejected', null, '', '', '', '', 'https://rabota.ru/vacancy/607', false, [], [], null],
  ['rabota:608', 'Секретарь', 'Приёмная 21', 'rabota', '2026-11-14', 'skipped_salary', null, '', '', '', '', 'https://rabota.ru/vacancy/608', false, [], [], null],
  // --- hirehi (4) ---
  ['hirehi:501', 'Golang Developer', 'Hirewell Systems', 'hirehi', '2026-11-22', 'evaluated', 3.8, 'maybe', '', '501', '', 'https://hirehi.ru/v/501', false,
    [{ num: 42, score: 3.8, decision: 'maybe' }], [], null],
  ['hirehi:502', 'Rust Developer', 'Ferrum Soft', 'hirehi', '2026-11-20', 'added', null, '', '', '502', '', 'https://hirehi.ru/v/502', false, [], [], null],
  ['hirehi:503', 'ML-инженер', 'Нейрокуб', 'hirehi', '2026-11-18', 'assessment', null, '', 119, '503', '', 'https://hirehi.ru/v/503', false, [],
    [{ date: '2026-11-17', from: '-', to: 'applied', source: 'wave' },
      { date: '2026-11-18', from: 'applied', to: 'assessment', source: 'chat' }], null],
  ['hirehi:504', 'Видеомонтажёр', 'Kadr Studio', 'hirehi', '2026-11-16', 'skipped_content', null, '', '', '504', '', 'https://hirehi.ru/v/504', false, [], [], null],
  // --- сирота трекера: без url, без борда, без JD ---
  ['trk:204', 'Инженер-стажёр', 'Старый Трекер', '', '2026-10-05', 'applied', null, '', 204, '', '', '', false, [],
    [{ date: '2026-10-05', from: '-', to: 'applied', source: 'import' }], null],
]

// Развёртка в items: публичные поля — в порядке JOBS_COLS, приватные
// (_jd/_report/_timeline/_questions) — только для /api/job/:key.
const ITEMS = SPECS.map(([job_key, title, company, portal, posted, status,
  score, decision, tracker, hh_id, salary, url, has_jd, report, timeline,
  jd]) => ({
  job_key, url, title, company, portal, posted,
  first_seen: posted, salary, status, score, decision,
  tracker_num: tracker, hh_id, has_jd, has_report: report.length > 0,
  _jd: jd, _report: report.length ? report[0] : null, _timeline: timeline,
}))

// Дополя контракта (разведка board-intel 28.11; в боевой API их кладёт
// доработка движка): questions — в деталь hh-вакансии (виджет анкеты
// vacancy-response-question_*); «[грейд: …]» в description — hirehi;
// location с «удалённо» — remote-маркер карточки. Мок должен покрывать
// новые поля, иначе фронтовый рендер этих бейджей не проверяется.
const EXTRA = {
  'hh:101': { _questions: ['Готовы ли к релокации?',
    'Формат работы: удалённо, офис или гибрид?',
    'Укажите желаемую зарплату'] },
  'hirehi:501': { description: '[грейд: senior] Golang-разработчик' },
  'rabota:601': { location: 'удалённо' },
}
for (const it of ITEMS) Object.assign(it, EXTRA[it.job_key] || {})

const publicItem = (it) => {
  const { _jd, _report, _timeline, _questions, ...pub } = it
  return pub
}

// Витрина: {total, items} — фильтры как jobs_list боевого API.
function jobsList(sp) {
  let rows = ITEMS.slice()
  const portal = sp.get('portal') || ''
  if (portal) rows = rows.filter((r) => r.portal === portal)
  const status = sp.get('status') || ''
  if (status) {
    // список через запятую (view «Отклики») — объединение групп,
    // зеркало core/dashboard_api.jobs_query
    const codes = []
    for (const part of status.split(',')) {
      const p = part.trim()
      if (!p) continue
      if (STATUS_GROUPS[p]) codes.push(...STATUS_GROUPS[p])
      else codes.push(p)
    }
    rows = codes.length
      ? rows.filter((r) => codes.includes(r.status))
      : rows
  }
  const smRaw = (sp.get('score_min') || '').trim()
  if (smRaw) {
    const sm = Number(smRaw)
    if (Number.isFinite(sm)) {
      rows = rows.filter((r) => r.score != null && r.score >= sm)
    }
  }
  const qText = (sp.get('q') || '').trim().toLowerCase()
  if (qText) {
    rows = rows.filter((r) => r.title.toLowerCase().includes(qText)
      || String(r._jd || '').toLowerCase().includes(qText))
  }
  const sort = sp.get('sort') || 'posted'
  // свежесть = posted, пустой posted → first_seen (аудит B5 боевого API,
  // COALESCE(NULLIF(posted,''), first_seen)) — мок держит тот же контракт
  const fresh = (r) => r.posted || r.first_seen || ''
  rows.sort(sort === 'score'
    ? (a, b) => (b.score ?? -Infinity) - (a.score ?? -Infinity)
      || fresh(b).localeCompare(fresh(a)) || a.job_key.localeCompare(b.job_key)
    : (a, b) => fresh(b).localeCompare(fresh(a))
      || a.job_key.localeCompare(b.job_key))
  const page = Math.min(Math.max(1, parseInt(sp.get('page') || '1', 10) || 1),
    100000)
  return {
    total: rows.length,
    items: rows.slice((page - 1) * JOBS_PAGE, page * JOBS_PAGE)
      .map(publicItem),
  }
}

// Деталь: карточка целиком; None-кейс → null (роут ответит 404).
function jobDetail(key) {
  const it = ITEMS.find((r) => r.job_key === key)
  if (!it) return null
  return { ...publicItem(it), jd_text: it._jd, jd_fetched: false,
    report: it._report, timeline: it._timeline,
    questions: it._questions ?? null }
}

// Монитор: минимум по контракту build_routes (каждый эндпоинт, который
// тянет useApi монитора, — иначе Promise.all уронит страницу в err).
const REPORTS = [
  { num: 41, slug: 'zephyr-backend-go', score: 4.6, decision: 'strong_apply', date: '2026-11-22', file: '041-zephyr-backend-go.md' },
  { num: 42, slug: 'hirewell-golang', score: 3.8, decision: 'maybe', date: '2026-11-22', file: '042-hirewell-golang.md' },
  { num: 40, slug: 'severny-data-engineer', score: 4.1, decision: 'apply', date: '2026-11-19', file: '040-severny-data-engineer.md' },
  { num: 39, slug: 'meridian-bi', score: 3.2, decision: 'skip', date: '2026-11-18', file: '039-meridian-bi.md' },
]
const BY_DAY = [
  { date: '2026-11-24', count: 3 }, { date: '2026-11-23', count: 4 },
  { date: '2026-11-22', count: 5 }, { date: '2026-11-21', count: 3 },
  { date: '2026-11-20', count: 4 }, { date: '2026-11-19', count: 6 },
]
const ROUTES = {
  '/api/jobs': (sp) => jobsList(sp),
  '/api/conveyor-state': () => ({ running: false, note: 'мок: демон не запускался' }),
  '/api/chats': () => ({ negotiations: [], chats: [] }),
  '/api/stream': null,  // SSE: специальный ответ ниже
  '/api/status-groups': () => ({ groups: STATUS_GROUPS }),
  '/api/overview': () => ({
    funnel: { evaluated: 4, applied: 2, responded: 1, interview: 1, offer: 0 },
    velocity: { added_7d: 9, evaluated_7d: 2 },
    pipeline: { pending: 2, processed: 2 },
    scan: { total: 31, statuses: { added: 8, pending: 2, evaluated: 4,
      processed: 2, applied: 2, responded: 1 } },
    triage: { total: 5, verdicts: { go: 3, hold: 2 } },
    reports: REPORTS.length,
    followups_due: 1,
    ghost_clusters: 1,
  }),
  '/api/sources': () => ({ total: 31, portals: {
    hh: { total: 17, added: 3, pending: 2, evaluated: 4, processed: 2,
      skipped_title: 1, skipped_expired: 1, skipped_salary: 1,
      responded: 1, speculative: 1, interview: 1, applied: 1 },
    rabota: { total: 8, added: 4, skipped_title: 1, skipped_expired: 1,
      rejected: 1, skipped_salary: 1 },
    hirehi: { total: 4, evaluated: 1, added: 1, assessment: 1,
      skipped_content: 1 },
  }, statuses: { added: 8, pending: 2, evaluated: 4, processed: 2,
    applied: 2, responded: 1 }, by_day: BY_DAY }),
  '/api/scans': () => ({ by_day: BY_DAY }),
  '/api/scores': () => ({ reports: REPORTS }),
  '/api/ghosts': () => ({ clusters: [
    { company: 'Чистые Данные', title: 'Аналитик данных',
      urls: ['https://rabota.ru/vacancy/601', 'https://rabota.ru/vacancy/777'],
      span_days: 12 },
  ] }),
  '/api/followups': () => ({ due: [
    { num: 117, due: '2026-11-26', raw: 'закрепиться после отклика' },
  ] }),
  '/api/events': () => ({ events: [
    { num: '118', date: '2026-11-22', from: '', to: 'applied', source: 'wave' },
    { num: '115', date: '2026-11-11', from: 'applied', to: 'interview', source: 'chat' },
  ] }),
  '/api/index/stats': () => ({ jobs: 30, jd_texts: 1, events: 6,
    reports: REPORTS.length, fts: true, build_stamp: 'e2e-mock' }),
  // Капча-очередь (пульт, спека 2026-11-29): waiting_human hh — две
  // выдуманные вакансии, у одной титула нет (fail-visible фронта)
  '/api/captcha-queue': () => ({ queue: [
    { vid: '556001', status: 'captcha',
      title: 'Frontend-разработчик (Vue)', ts: '2026-11-28 10:00:00' },
    { vid: '556002', status: 'need_human', title: '',
      ts: '2026-11-28 11:30:00' },
  ] }),
  // Профиль (#/profile): контракт specs/2026-11-28-profile-page.md
  // + пульт кандидата (2026-11-29: tg/phone в who). Все значения
  // выдуманные (мок = код, персональных данных нет): один кред задан
  // (маска), один нет; борды hh/rabota из конфига, hirehi — дефолт
  // выключен; запросы по два на борд.
  '/api/profile': () => PROFILE,
}

const PROFILE = {
  who: {
    name: 'Алекс Конвейер', city: 'Москва', salary_floor: 100000,
    remote_only: true, tg: '@alex_conv', phone: '+7 XXX XXX-XX-XX',
    thresholds: { strong_apply: 4.5, apply: 4.0, maybe: 3.0,
      triage_pass: 3.5 },
    cadence: { applied_first: 7, applied_subsequent: 7, applied_max: 2,
      responded_initial: 1 },
    resumes: { front_masked: 'a1b2c3…', full_masked: 'd4e5f6…' },
    cv_exists: true,
  },
  creds: [
    { key: 'rabota_x_token', label: 'rabota.ru · X-токен',
      masked: '…9f2a', set: true },
    { key: 'hirehi_token', label: 'hirehi · API-токен',
      masked: '', set: false },
  ],
  boards: [
    { id: 'hh', label: 'hh.ru', enabled: true, source: 'engine.yml' },
    { id: 'rabota', label: 'rabota.ru', enabled: true, source: 'default' },
    { id: 'hirehi', label: 'hirehi', enabled: true, source: 'default' },
  ],
  queries: {
    hh: ['frontend разработчик', 'vue typescript'],
    rabota: ['разработчик удаленно', 'frontend удаленно'],
  },
}

// Профильные PUT + PUT-статус заявки: canned-кейс CSRF-гварда (как
// ?fetch_jd=1) — всегда 403, тело запроса не разбирается и никуда
// не пишется.
const PUT_ROUTES = new Set(['/api/profile/creds', '/api/profile/boards',
  '/api/profile/queries', '/api/profile/candidate'])
const PUT_JOB_STATUS = /^\/api\/job\/[^/]+\/status$/

// POST-такты пульта (scan/liveness): canned-успех {started, pid} —
// e2e проверяет «запущено»-инлайн фронта, реальный спавн не нужен;
// прочие POST → 404 (как боевой do_POST на неизвестное действие)
const POST_ACTIONS = new Set(['/api/action/scan', '/api/action/liveness'])

const send = (res, code, obj) => {
  const body = JSON.stringify(obj)
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(body) })
  res.end(body)
}

const server = http.createServer((req, res) => {
  const u = new URL(req.url, `http://127.0.0.1:${PORT}`)
  const path = u.pathname.replace(/\/+$/, '') || '/'
  if (req.method === 'PUT') {
    // слить тело, не рвать keep-alive; canned-гвард — см. PUT_ROUTES
    req.resume()
    if (PUT_ROUTES.has(path) || PUT_JOB_STATUS.test(path)) {
      send(res, 403,
        { error: 'CSRF-гвард: кросс-сайтовый запрос отклонён' })
    } else {
      send(res, 405, { error: `метод ${req.method} не поддерживается` })
    }
    return
  }
  if (path === '/api/stream') {
    res.writeHead(200, { 'Content-Type': 'text/event-stream; charset=utf-8',
      'Cache-Control': 'no-cache' })
    res.write(': mock-stream\n\n')
    res.end()
    return
  }
  if (req.method === 'POST') {
    req.resume()
    if (POST_ACTIONS.has(path)) {
      send(res, 200, { started: true, pid: 4321 })
    } else {
      send(res, 404, { error: `нет роута ${path}` })
    }
    return
  }
  if (req.method !== 'GET') {
    send(res, 405, { error: `метод ${req.method} не поддерживается` })
    return
  }
  const fn = ROUTES[path]
  if (fn) {
    send(res, 200, fn(u.searchParams))
    return
  }
  const m = path.match(/^\/api\/job\/(.+)$/)
  if (m) {
    const key = decodeURIComponent(m[1])
    // CSRF-гвард: canned-кейс 403 (см. шапку) — проверяем внятную
    // ошибку фронтенда, не боевой SSR-фетч.
    if ((u.searchParams.get('fetch_jd') || '').trim() === '1') {
      send(res, 403, { error: 'fetch_jd отклонён: кросс-сайтовый запрос (CSRF-гвард)' })
      return
    }
    const body = jobDetail(key)
    if (body === null) {
      send(res, 404, { error: `нет вакансии ${key}` })
      return
    }
    send(res, 200, body)
    return
  }
  // Фронт в e2e живёт отдельно (vite :5199) — статику мок не раздаёт.
  send(res, 404, { error: `нет роута ${path}` })
})

server.listen(PORT, '127.0.0.1',
  () => console.log(`e2e mock API → http://127.0.0.1:${PORT}/api/overview`))
