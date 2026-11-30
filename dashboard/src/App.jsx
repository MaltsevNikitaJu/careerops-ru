import React from 'react'
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, Cell, AreaChart, Area, ReferenceLine, LabelList,
} from 'recharts'
import { useApi, post } from './api.js'
import ArchitectureMap from './architecture/ArchitectureMap.jsx'
import JobsPage from './jobs/JobsPage.jsx'
import JobDetail from './jobs/JobDetail.jsx'
import ProfilePage from './profile/ProfilePage.jsx'
import { statusRu, decisionRu, useDocTitle } from './jobs/lang.js'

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

function Tile({ label, value, note }) {
  return (
    <div className="tile">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {note ? <div className="note">{note}</div> : null}
    </div>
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
        {ACTIONS_RU.map(([name, label, note]) => (
          <button key={name} type="button" className="theme-btn mon-btn"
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
function WaitPanel({ queue }) {
  if (!queue?.length) return null
  return (
    <div className="card mon-wait">
      <h2>Ждут тебя: {queue.length}</h2>
      <p className="sub">движок упёрлся в капчу/ручной шаг — открой и
        реши руками, волна больше не тронет эти вакансии</p>
      <ul className="mon-wait-list">
        {queue.map((c) => (
          <li key={c.vid}>
            <a href={`https://hh.ru/vacancy/${c.vid}`} target="_blank"
              rel="noopener noreferrer">
              {c.title || `hh:${c.vid}`}
            </a>
            <span className="mon-wait-meta">
              {[c.status, c.ts].filter(Boolean).join(' · ')}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Monitor() {
  const [data, err] = useApi(['/api/overview', '/api/sources', '/api/scans',
    '/api/scores', '/api/ghosts', '/api/followups', '/api/events',
    '/api/captcha-queue'])
  useDocTitle('Монитор · careerops-ru')
  const [theme, setTheme] = React.useState(() =>
    localStorage.getItem('theme') ||
    (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  React.useEffect(() => {
    if (theme === 'system') document.documentElement
      .removeAttribute('data-theme')
    else document.documentElement.dataset.theme = theme
    localStorage.setItem('theme', theme)
  }, [theme])
  const ov = data['/api/overview']
  const has = Boolean(ov)
  return (
    <div className="app">
      <div className="topbar">
        <h1>careerops-ru · монитор</h1>
        <span className="sub">числа для решений, не приказы</span>
        <span className="spacer" />
        <a className="theme-btn" href="#/jobs"
          style={{ textDecoration: 'none', display: 'inline-block' }}>
          Вакансии</a>
        <a className="theme-btn" href="#/profile"
          style={{ textDecoration: 'none', display: 'inline-block' }}>
          Профиль</a>
        <a className="theme-btn" href="#/arch"
          style={{ textDecoration: 'none', display: 'inline-block' }}>
          Карта архитектуры</a>
        <button className="theme-btn" onClick={() =>
          setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? 'Светлая' : 'Тёмная'}
        </button>
      </div>

      {err && <div className="banner-off">API недоступен: {err}<br />
        Запусти <b>python core/dashboard_api.py</b></div>}

      {has && (
        <>
          <div className="banner-off">
            <b>Режим стройки:</b> конвейер откликов выключен — воронка
            и трекер честно пустые. Ингест и оценка работают.
          </div>
          <ActionPanel />
          <WaitPanel queue={data['/api/captcha-queue']?.queue} />
          <div className="kpi-row">
            <Tile label="База скана" value={ov.scan.total}
              note="всего записей" />
            <Tile label="Ждут оценки" value={ov.pipeline.pending}
              note="строк в пайплайне" />
            <Tile label="Отработаны" value={ov.pipeline.processed}
              note="прошли конвейер" />
            <Tile label="Триаж" value={ov.triage.total ?? 0}
              note="вердиктов" />
            <Tile label="Отчёты" value={ov.reports}
              note="полная оценка" />
            <Tile label="Повторы вакансий" value={ov.ghost_clusters}
              note="репосты ≤90 дней" />
            <Tile label="Напоминания" value={ov.followups_due}
              note="пора отправить" />
          </div>
          <div className="grid-2">
            <FunnelCard f={ov.funnel} />
            <SourcesCard s={data['/api/sources']} />
            <ScoresCard s={data['/api/scores']} />
            <TimelineCard s={data['/api/scans']} />
          </div>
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
          <TableCard title="Напоминания" sub="за кем пора закрепиться"
            head={['#', 'Срок', 'Строка']}
            rows={(data['/api/followups']?.due ?? []).map((f) => (
              <tr key={f.num}><td>{f.num}</td><td>{f.due}</td>
                <td>{f.raw}</td></tr>
            ))}
            empty="просроченных напоминаний нет" />
          <TableCard title="События трекера" sub="журнал событий (последние)"
            head={['#', 'Дата', 'Из', 'В']}
            rows={(data['/api/events']?.events ?? []).map((e, i) => (
              <tr key={i}><td>{e.num}</td><td>{e.date}</td>
                <td>{statusRu(e.from)}</td><td>{statusRu(e.to)}</td></tr>
            ))}
            empty="событий нет — конвейер выключен (стройка)" />
        </>
      )}
      <footer className="f">
        данные: scan-history.tsv · pipeline.md · reports/*.md ·
        status-log.tsv · follow-ups.md — через core/dashboard_api.py
      </footer>
    </div>
  )
}

export default function App() {
  const route = useHashRoute()
  // #/job/:key — полноэкранный слой над списком (список под ним живёт,
  // фильтры и скролл не теряются при возврате)
  const jobM = route.match(/^#\/job\/([^/]+)/)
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
}
