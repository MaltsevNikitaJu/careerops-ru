import React from 'react'
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, Cell, AreaChart, Area, ReferenceLine, LabelList,
} from 'recharts'
import { useApi, post, get } from './api.js'
import ArchitectureMap from './architecture/ArchitectureMap.jsx'
import JobsPage from './jobs/JobsPage.jsx'
import JobDetail from './jobs/JobDetail.jsx'
import ProfilePage from './profile/ProfilePage.jsx'
import Shell, { LiveTick } from './Shell.jsx'
import { statusRu, decisionRu, useDocTitle } from './jobs/lang.js'

// Живой опрос с грейсфул-фолбеком: роута может не быть (старый API/мок) —
// отсутствие не должно ронять страницу. Возвращает [data, refresh].
// Подписка на живой канал адресная: files — какие изменения мне важны
// (например, conveyor-state.json для статуса демона); чужие файлы
// перечитку не запускают — страницу не дёргаем без причины.
function usePoll(path, ms, files = null) {
  const [d, setD] = React.useState(null)
  const alive = React.useRef(true)
  const live = React.useContext(LiveTick)
  const tick = React.useCallback(() => get(path)
    .then((r) => alive.current && setD(r))
    .catch(() => alive.current && setD(undefined)), [path])
  React.useEffect(() => {
    alive.current = true
    tick()
    const t = setInterval(tick, ms)
    return () => { alive.current = false; clearInterval(t) }
  }, [tick, ms])
  const relevant = !files || (live.changed ?? []).some((f) =>
    files.includes(f))
  React.useEffect(() => {
    if (live.n > 0 && relevant) tick()
  }, [live.n])
  return [d, tick]
}

function useHashRoute() {
  const [h, setH] = React.useState(() => window.location.hash)
  React.useEffect(() => {
    const f = () => setH(window.location.hash)
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])
  return h
}

const STAGES = [
  ['evaluated', 'оценены'],
  ['applied', 'отклики'],
  ['responded', 'ответы'],
  ['interview', 'собеседования'],
  ['offer', 'офферы'],
]
const PORTAL_NAMES = {
  hh: 'hh.ru', rabota: 'rabota.ru', hirehi: 'hirehi', habr: 'Хабр.Карьера',
  vakradar: 'vakradar', dreamjob: 'dreamjob',
}
const THRESHOLDS = [
  [4.5, 'strong_apply'], [4.0, 'apply'], [3.5, 'maybe'], [3.0, 'skip'],
]

function Tip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tip">
      <div className="t-label">{label ?? payload[0].payload.name}</div>
      {payload.map((p) => (
        <div key={p.dataKey}>{p.name}: <b>{p.value}</b></div>
      ))}
    </div>
  )
}

// Конвейерная лента — подпись монитора: стадии процесса со счётчиками,
// соединённые потоком. Заменяет v1-плитки (те же числа, но теперь они
// рассказывают путь вакансии, а не лежат рядом). Числа — пропорциональные
// (крупный одиночный размер), ru-разрядка.
const fmt = (n) => (n ?? 0).toLocaleString('ru-RU')

function Conveyor({ ov }) {
  const stages = [
    ['Скан', fmt(ov?.scan?.total), 'база скана'],
    ['Инбокс', fmt(ov?.pipeline?.pending), 'ждут оценки'],
    ['Прошли', fmt(ov?.pipeline?.processed), 'конвейер'],
    ['Триаж', fmt(ov?.triage?.total ?? 0), 'вердиктов'],
    ['Отчёты', fmt(ov?.reports), 'полная оценка'],
  ]
  return (
    <section className="conveyor" aria-label="Конвейер по стадиям">
      {stages.map(([label, value, note], i) => (
        <React.Fragment key={label}>
          {i > 0 && <span className="cnv-link" aria-hidden="true" />}
          <div className="cnv-node">
            <span className="cnv-label">{label}</span>
            <span className="cnv-value">{value}</span>
            <span className="cnv-note">{note}</span>
          </div>
        </React.Fragment>
      ))}
      <div className="cnv-tail">
        <div className="cnv-mini">
          <b>{fmt(ov?.ghost_clusters)}</b>
          <span>повторы вакансий</span>
        </div>
        <div className="cnv-mini">
          <b>{fmt(ov?.followups_due)}</b>
          <span>напоминания</span>
        </div>
      </div>
    </section>
  )
}

function FunnelCard({ f }) {
  const data = STAGES.map(([k, ru]) => ({ name: ru, v: f?.[k] ?? 0 }))
  const ord = ['var(--ordinal-1)', 'var(--ordinal-2)', 'var(--ordinal-3)',
    'var(--ordinal-4)', 'var(--ordinal-5)']
  return (
    <div className="card">
      <h2>Воронка (за всё время)</h2>
      <p className="sub">максимальная стадия по заявке; конвейер
        выключен на время стройки — нули честные</p>
      <ResponsiveContainer width="100%" height={190}>
        <BarChart data={data} layout="vertical" margin={{
          top: 0, right: 44, bottom: 0, left: 0 }}>
          <XAxis type="number" hide
            domain={[0, (max) => Math.max(max || 0, 5)]} />
          <YAxis type="category" dataKey="name" width={78} axisLine={false}
            tickLine={false} tick={{ fill: 'var(--text-secondary)',
              fontSize: 12.5 }} />
          <Tooltip content={<Tip />} cursor={{ fill:
            'var(--series-1-wash)' }} />
          <Bar dataKey="v" name="заявок" barSize={18} minPointSize={3}
            radius={[0, 4, 4, 0]}>
            {data.map((_, i) => <Cell key={i} fill={ord[i]} />)}
            <LabelList dataKey="v" position="right" style={{
              fill: 'var(--text-secondary)', fontSize: 12 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function SourcesCard({ s }) {
  const rows = Object.entries(s?.portals ?? {})
    .map(([p, c]) => ({ name: PORTAL_NAMES[p] ?? p, v: c.total ?? 0,
      alive: c.added ?? 0 }))
    .sort((a, b) => b.v - a.v)
  return (
    <div className="card">
      <h2>Источники</h2>
      <p className="sub">всего записей в истории сканирования по борду;
        в скобках — живые (добавлено)</p>
      <ResponsiveContainer width="100%" height={190}>
        <BarChart data={rows} layout="vertical" margin={{
          top: 0, right: 44, bottom: 0, left: 0 }}>
          <XAxis type="number" hide
            domain={[0, (max) => Math.max(max || 0, 1)]} />
          <YAxis type="category" dataKey="name" width={104} axisLine={false}
            tickLine={false} tick={{ fill: 'var(--text-secondary)',
              fontSize: 12.5 }} />
          <Tooltip content={<Tip />} cursor={{ fill:
            'var(--series-1-wash)' }} />
          <Bar dataKey="v" name="записей" fill="var(--series-1)"
            barSize={16} radius={[0, 4, 4, 0]}>
            <LabelList dataKey="v" position="right" style={{
              fill: 'var(--text-secondary)', fontSize: 12 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <table className="tbl">
        <thead><tr><th>Борд</th><th>Всего</th><th>Живые</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.name}><td>{r.name}</td><td>{r.v}</td><td>{r.alive}</td></tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function ScoresCard({ s }) {
  const rows = (s?.reports ?? []).map((r) => ({
    name: `#${r.num} ${r.slug}`, v: r.score, decision: r.decision,
  }))
  return (
    <div className="card">
      <h2>Скоры отчётов</h2>
      <p className="sub">оценка A–G; пороги: ≥4.5 — обязательный отклик ·
        4.0 — откликнуться · 3.5 — под сомнением · 3.0 — пропустить</p>
      {rows.length === 0
        ? <div className="empty">отчётов пока нет</div>
        : <ResponsiveContainer width="100%" height={186}>
          <BarChart data={rows} layout="vertical" margin={{
            top: 8, right: 50, bottom: 0, left: 0 }}>
            <XAxis type="number" domain={[0, 5]}
              tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
              tickLine={false} axisLine={{ stroke: 'var(--axis)' }}
              ticks={[0, 1, 2, 3, 3.5, 4, 4.5, 5]} />
            <YAxis type="category" dataKey="name" width={128}
              axisLine={false} tickLine={false}
              tick={{ fill: 'var(--text-secondary)', fontSize: 12.5 }} />
            <Tooltip content={<Tip />} cursor={{ fill:
              'var(--series-1-wash)' }} />
            {THRESHOLDS.map(([t]) => (
              <ReferenceLine key={t} x={t} stroke="var(--axis)"
                strokeDasharray="3 3" />
            ))}
            <Bar dataKey="v" name="скор" fill="var(--series-1)"
              barSize={16} radius={[0, 4, 4, 0]}>
              <LabelList dataKey="v" position="right" style={{
                fill: 'var(--text-secondary)', fontSize: 12 }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>}
      {rows.length > 0 && (
        <table className="tbl">
          <thead><tr><th>Отчёт</th><th>Скор</th><th>Решение</th></tr></thead>
          <tbody>{(s?.reports ?? []).map((r) => (
            <tr key={r.num}><td>#{r.num} {r.slug}</td><td>{r.score}</td>
              <td>{decisionRu(r.decision)}</td></tr>
          ))}</tbody>
        </table>)}
    </div>
  )
}

function TimelineCard({ s }) {
  const days = s?.by_day ?? []
  return (
    <div className="card">
      <h2>Ингест по дням</h2>
      <p className="sub">новые записи истории сканирования за день скана</p>
      {days.length === 0
        ? <div className="empty">сканов пока не было</div>
        : <ResponsiveContainer width="100%" height={170}>
          <AreaChart data={days} margin={{
            top: 8, right: 14, bottom: 0, left: -18 }}>
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="date" tick={{ fill: 'var(--text-muted)',
              fontSize: 11 }} axisLine={{ stroke: 'var(--axis)' }}
              tickLine={false} />
            <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }}
              axisLine={false} tickLine={false}
              tickFormatter={(v) => (v >= 1000
                ? `${v / 1000} тыс.` : v)} />
            <Tooltip content={<Tip />} />
            <defs>
              <linearGradient id="wash" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--series-1)"
                  stopOpacity={0.18} />
                <stop offset="100%" stopColor="var(--series-1)"
                  stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <Area type="monotone" dataKey="count" name="записей"
              stroke="var(--series-1)" strokeWidth={2} fill="url(#wash)" />
          </AreaChart>
        </ResponsiveContainer>}
    </div>
  )
}

function TableCard({ title, sub, head, rows, empty }) {
  return (
    <div className="card">
      <h2>{title}</h2>
      <p className="sub">{sub}</p>
      {rows.length === 0
        ? <div className="empty">{empty}</div>
        : <table className="tbl">
          <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{rows}</tbody>
        </table>}
    </div>
  )
}

// Текст POST/PUT-ошибки пульта: 403 — CSRF-текст, нет ответа —
// «API недоступен», прочее (429 rate-limit и т.п.) — как пришло
function actErrText(e) {
  if (e && e.status === 403) return 'нет прав (CSRF) — открой из интерфейса'
  if (!e || e.status == null) return 'API недоступен'
  return String(e.message || e)
}

// Пульт действий (спека 2026-11-29): такты конвейера запускаются
// кнопкой — API отвечает {started} сразу, работу делает отдельный
// процесс (лог — data/action-<имя>.log). Повторный клик в ту же
// минуту — внятная ошибка rate-limit, страница не крашится.
const ACTIONS_RU = [
  ['scan', 'Сканировать', 'новые вакансии бордов → инбокс'],
  ['liveness', 'Проверить актуальность', 'pending-инбокс: живы ли вакансии'],
  ['fetch_jds', 'Скачать описания', 'JD для оценки (30 шт)'],
  ['auto_triage', 'Оценить', 'авто-скоринг по стеку из профиля'],
  ['wave_dry', 'Пробная волна', '5 вакансий без отклика (проверка)'],
]

function ActionPanel() {
  const [busy, setBusy] = React.useState(null)
  const [msg, setMsg] = React.useState(null)
  // индикатор работы: имя такта, который только что пошёл. POST
  // отвечает {started} мгновенно, а работа идёт в отдельном процессе —
  // кнопка держит «Запущено…» 3 сек, чтобы клик имел видимое следствие
  const [started, setStarted] = React.useState(null)
  React.useEffect(() => {
    if (!started) return undefined
    const t = setTimeout(() => setStarted(null), 3000)
    return () => clearTimeout(t)
  }, [started])
  const run = async (name) => {
    setBusy(name)
    setMsg(null)
    try {
      await post(`/api/action/${name}`, {})
      setMsg({ kind: 'ok', text: 'запущено — процесс пошёл, журнал: data/' })
      setStarted(name)
    } catch (e) {
      setMsg({ kind: 'err', text: actErrText(e) })
    } finally {
      setBusy(null)
    }
  }
  return (
    <div className="card mon-pult">
      <h2>Пульт действий</h2>
      <p className="sub">такты идут отдельным процессом; повтор — не чаще
        раза в минуту на действие</p>
      <div className="mon-actions">
        {ACTIONS_RU.map(([name, label, note], i) => (
          <button key={name} type="button"
            className={i === 0 ? 'btn-solid mon-btn' : 'theme-btn mon-btn'}
            disabled={busy !== null} onClick={() => run(name)}
            title={note}>
            {busy === name ? 'Запускаю…'
              : started === name ? 'Запущено…' : label}
          </button>
        ))}
        {msg && (
          <span className={msg.kind === 'ok' ? 'mon-ok' : 'mon-err'}
            role="status">{msg.text}</span>
        )}
      </div>
    </div>
  )
}

// Капча-очередь (events.jsonl waiting_human): вакансии, где движок
// упёрся в капчу/ручной шаг. Пусто — панели нет (секция не шумит).
function WaitPanel({ queue, stale = 0 }) {
  if (!queue?.length) return null
  return (
    <div className="card mon-wait">
      <h2>Ждут тебя: {queue.length}</h2>
      <p className="sub">движок упёрлся в капчу/ручной шаг — открой и
        реши руками, волна больше не тронет эти вакансии
        {stale > 0 && (
          <>; ещё {stale} протухших скрыто (7+ дней, вакансии закрыты)</>
        )}</p>
      <ul className="mon-wait-list">
        {queue.map((c) => (
          <li key={c.vid}>
            <a href={`https://hh.ru/vacancy/${c.vid}`} target="_blank"
              rel="noopener noreferrer">
              {c.title || `hh:${c.vid}`}
            </a>
            <span className="mon-wait-meta">
              {[c.status, c.ts].filter(Boolean).join('  ')}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// Полоса «Сегодня» — результат дня одним взглядом (директива «я хочу
// видеть результат»): отклики за сегодня, новые вакансии, ждут капч,
// собеседования. Живёт на LiveTick: новый отклик — цифра мигает без
// перезагрузки.
function TodayStrip({ today, queue, chats }) {
  if (!today) return null
  const negs = chats?.negotiations ?? []
  const interviews = negs.filter((n) => n.status === 'interview').length
  const cells = [
    ['откликов сегодня', today.applied ?? 0, 'ok'],
    ['новых вакансий', today.new_jobs ?? 0, ''],
    ['ждут капч', queue?.queue?.length ?? 0,
      (queue?.queue?.length ?? 0) > 0 ? 'warn' : ''],
    ['собеседований', interviews, interviews > 0 ? 'ok' : ''],
  ]
  return (
    <div className="today-strip" role="status">
      {cells.map(([label, v, tone]) => (
        <span key={label} className={`ts-cell${tone ? ` ts-${tone}` : ''}`}>
          <b>{v}</b> {label}
        </span>
      ))}
    </div>
  )
}

// Живой статус демона автоконвейера: «работает» с пульсом и числами
// вместо ручного баннера «режим стройки» (тот врал — демон не был
// подключён вовсе). Ожидание становится информативным: видно, какой
// шаг идёт и сколько откликов упало с старта. Кнопка — та самая
// «включить всё»: старт/стоп демона (софт-стоп — шаг дочитывается).
function ConveyorStatus({ st, refresh }) {
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState(null)
  const toggle = async (act) => {
    setBusy(true)
    setMsg(null)
    try {
      const r = await post(`/api/conveyor/${act}`, {})
      setMsg(r.note || (act === 'start' && r.started
        ? 'демон пошёл' : 'ок'))
      refresh()
    } catch (e) {
      setMsg(actErrText(e))
    } finally {
      setBusy(false)
    }
  }
  if (!st) return null
  const on = st.running
  return (
    <div className={`cnv-status${on ? ' on' : ''}`} role="status">
      <span className={`cnv-dot${on ? '' : ' off'}`} aria-hidden="true" />
      {on
        ? <>
          <b>Конвейер работает</b>
          <span className="cs-meta">
            {st.mode === 'dry' ? 'прогон' : 'бой'} · цикл {st.cycles ?? 0}
            {' '}· откликов {st.applies ?? 0}
          </span>
          {st.current_step
            ? <span className="cs-step">сейчас: {st.current_step}</span>
            : (st.last_cycle ?? []).length
              ? <span className="cs-step">
                {(st.last_cycle ?? []).slice(-1)[0].step}
              </span> : null}
        </>
        : <>
          <b>Конвейер остановлен</b>
          <span className="cs-meta">{st.note ||
            'скан → JD → триаж → волны откликов → чаты, цикл 40 мин'}</span>
        </>}
      <button type="button"
        className={on ? 'theme-btn cnv-ctl' : 'btn-solid cnv-ctl'}
        disabled={busy}
        onClick={() => toggle(on ? 'stop' : 'start')}>
        {busy ? '…' : on ? 'Остановить' : 'Включить конвейер'}
      </button>
      {msg && <span className="cs-note" role="status">{msg}</span>}
    </div>
  )
}

// Черновики ответов работодателям (lib/chat_reply: интент → шаблон из
// personal-конфига). Система готовит — человек отправляет: кнопка
// «Скопировать» → вставка в чатик hh. Авто-отправка за тумблером.
const INTENT_RU = {
  invite: 'приглашение', question: 'вопрос', offer: 'оффер',
  rejection: 'отказ',
}
function DraftsCard({ drafts }) {
  const [copied, setCopied] = React.useState(null)
  const items = drafts?.drafts ?? []
  if (!items.length) return null
  const copy = async (d) => {
    try {
      await navigator.clipboard.writeText(d)
      setCopied(d)
      setTimeout(() => setCopied(null), 1500)
    } catch { /* нет буфера (http) — выделяем нечего, тихо */ }
  }
  return (
    <div className="card">
      <h2>Черновики ответов</h2>
      <p className="sub">последнее сообщение работодателя → готовый
        ответ из твоих шаблонов; скопируй и вставь в чатик hh</p>
      <ul className="dr-list">
        {items.slice(0, 6).map((d, i) => (
          <li key={i}>
            <div className="dr-head">
              <b>{d.company}</b>
              <span className="jb-chip tone-info">
                {INTENT_RU[d.intent] ?? d.intent}
              </span>
              <span className="dr-date">{d.date}</span>
            </div>
            <p className="dr-msg">«{d.message}»</p>
            <div className="dr-actions">
              <span className="dr-text">{d.draft}</span>
              <button type="button" className="theme-btn dr-copy"
                onClick={() => copy(d.draft)}>
                {copied === d.draft ? 'Скопировано ✓' : 'Скопировать'}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

// Переговоры hh (из data/reply-candidates.json, собирает демон):
// статусы работодателей по откликам — «собеседование/отказ/просмотрен».
const NEG_RU = {
  interview: 'собеседование', responded: 'есть ответ', offer: 'оффер',
  rejected: 'отказ', discarded: 'списан', unknown: '—',
}
function ChatsCard({ chats }) {
  const negs = chats?.negotiations ?? []
  if (!negs.length) return null
  const by = (s) => negs.filter((n) => n.status === s).length
  const head = [
    ['interview', 'собеседований'], ['responded', 'ответов'],
    ['offer', 'офферов'], ['rejected', 'отказов'],
  ]
  return (
    <div className="card">
      <h2>Переговоры hh</h2>
      <p className="sub">статусы работодателей по откликам — собирается
        конвейером каждый цикл; полная история в data/reply-candidates.json</p>
      <div className="neg-stats">
        {head.map(([k, ru]) => (
          <span key={k} className={`neg-st t-${k}`}>
            <b>{by(k)}</b> {ru}
          </span>
        ))}
      </div>
      <table className="tbl">
        <thead><tr><th>Вакансия</th><th>Компания</th><th>Статус</th>
          <th>Дата</th></tr></thead>
        <tbody>{negs.slice(0, 10).map((n, i) => (
          <tr key={i}>
            <td>{n.vacancy_title}</td>
            <td>{n.company}</td>
            <td>{NEG_RU[n.status] ?? n.status_tag_text}</td>
            <td className="neg-date">{n.date_text}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function Monitor() {
  const live = React.useContext(LiveTick)
  const liveN = (live.changed ?? []).some((f) =>
    f === 'index.db' || f === 'events.jsonl'
    || f === 'conveyor-state.json') ? live.n : 0
  const [data, err] = useApi(['/api/overview', '/api/sources', '/api/scans',
    '/api/scores', '/api/ghosts', '/api/followups', '/api/events',
    '/api/captcha-queue'], liveN)
  const [conv, refreshConv] = usePoll('/api/conveyor-state', 15000,
    ['conveyor-state.json'])
  const [chats] = usePoll('/api/chats', 60000,
    ['reply-candidates.json', 'events.jsonl'])
  const [drafts] = usePoll('/api/reply-drafts', 60000,
    ['reply-candidates.json'])
  useDocTitle('Монитор · careerops-ru')
  const ov = data['/api/overview']
  const has = Boolean(ov)
  return (
    <>
      <div className="page-head">
        <h1>Монитор</h1>
        <span className="sub">числа для решений, не приказы</span>
      </div>

      {err && <div className="banner-off">API недоступен: {err}<br />
        Запусти <b>python core/dashboard_api.py</b></div>}

      {has && (
        <>
          <ConveyorStatus st={conv} refresh={refreshConv} />
          <TodayStrip today={ov.today} queue={data['/api/captcha-queue']}
            chats={chats} />
          <Conveyor ov={ov} />
          <ActionPanel />
          <div className="grid-2">
            <FunnelCard f={ov.funnel} />
            <SourcesCard s={data['/api/sources']} />
            <ChatsCard chats={chats} />
            <DraftsCard drafts={drafts} />
            <ScoresCard s={data['/api/scores']} />
            <TimelineCard s={data['/api/scans']} />
          </div>
          {/* громоздкие списки — свёрнуты: главное сверху (директива
              01.12 «лишняя информация не первой»), детали по клику */}
          <details className="fold">
            <summary>Повторы вакансий</summary>
          <TableCard title="Повторы вакансий" sub="кластеры одинаковых
            вакансий одного работодателя" head={['Комп', 'Появлений',
            'Хостов', 'Спан']}
            rows={(data['/api/ghosts']?.clusters ?? []).map((c, i) => (
              <tr key={i}>
                <td>{c.company || '?'} — {c.title}</td>
                <td>{(c.urls || []).length}</td>
                <td>{[...new Set((c.urls || []).map((u) => {
                  try { return new URL(u).host } catch { return u }
                }))].join(', ')}</td>
                <td>{c.span_days} дн</td></tr>
            ))}
            empty="повторов нет — детектор чист" />
          </details>
          <details className="fold">
            <summary>Напоминания</summary>
          <TableCard title="Напоминания" sub="за кем пора закрепиться"
            head={['#', 'Срок', 'Строка']}
            rows={(data['/api/followups']?.due ?? []).map((f) => (
              <tr key={f.num}><td>{f.num}</td><td>{f.due}</td>
                <td>{f.raw}</td></tr>
            ))}
            empty="просроченных напоминаний нет" />
          </details>
          <details className="fold">
            <summary>События трекера</summary>
          <TableCard title="События трекера" sub="журнал событий (последние)"
            head={['#', 'Дата', 'Из', 'В']}
            rows={(data['/api/events']?.events ?? []).map((e, i) => (
              <tr key={i}><td>{e.num}</td><td>{e.date}</td>
                <td>{statusRu(e.from)}</td><td>{statusRu(e.to)}</td></tr>
            ))}
            empty="событий нет — конвейер выключен (стройка)" />
          </details>
          <details className="fold" open>
            <summary>Ждут тебя: капчи —
              {' '}{data['/api/captcha-queue']?.queue?.length ?? 0}</summary>
            <WaitPanel queue={data['/api/captcha-queue']?.queue}
              stale={data['/api/captcha-queue']?.stale ?? 0} />
          </details>
        </>
      )}
      <footer className="f">
        данные: scan-history.tsv · pipeline.md · reports/*.md ·
        status-log.tsv · follow-ups.md — через core/dashboard_api.py
      </footer>
    </>
  )
}

export default function App() {
  const route = useHashRoute()
  // #/job/:key — полноэкранный слой над списком (список под ним живёт,
  // фильтры и скролл не теряются при возврате)
  const jobM = route.match(/^#\/job\/([^/]+)/)
  const page = (() => {
    if (jobM) {
      return (
        <>
          <JobsPage />
          <JobDetail jobKey={decodeURIComponent(jobM[1])} />
        </>
      )
    }
    if (route.startsWith('#/jobs')) return <JobsPage />
    if (route.startsWith('#/profile')) return <ProfilePage />
    if (route.startsWith('#/arch')) return <ArchitectureMap />
    return <Monitor />
  })()
  return <Shell route={route}>{page}</Shell>
}
