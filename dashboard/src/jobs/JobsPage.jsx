// JobsPage.jsx — витрина карточек вакансий (#/jobs).
// Данные: GET /api/jobs из index.db (контракт — specs/2026-11-28-vitrina-cards-design.md).
// Дизайн: плотность важнее украшательства; цвет — только информация
// о состоянии заявки; monospace — для дат/бордов/скоров/ключей.
import React from 'react'
import { get } from '../api.js'
import './JobsPage.css'

export const PAGE_SIZE = 24

export const PORTAL_RU = {
  hh: 'hh.ru', rabota: 'rabota.ru', hirehi: 'hirehi', habr: 'Хабр.Карьера',
  vakradar: 'vakradar', dreamjob: 'dreamjob',
}

// Канон статусов: states.yml + статусы скана (pending/processed).
export const STATUS_RU = {
  pending: 'ждёт', processed: 'обработана', evaluated: 'оценена',
  speculative: 'присматриваюсь', applied: 'отклик', responded: 'есть ответ',
  assessment: 'тестовое', interview: 'интервью', offer: 'оффер',
  hired: 'найм', rejected: 'отказ', discarded: 'слил', skip: 'скип',
}

// Цвет = состояние: зелёный — заявка в движении, синий — оценена,
// приглушённый — терминальные; pending и неизвестные — нейтральные.
export const STATUS_TONE = {
  applied: 'good', responded: 'good', assessment: 'good',
  interview: 'good', offer: 'good', hired: 'good',
  evaluated: 'info', speculative: 'info', processed: 'info',
  rejected: 'muted', discarded: 'muted', skip: 'muted',
}

export const DECISION_TONE = {
  strong_apply: 'good', apply: 'good', maybe: 'warn', skip: 'muted',
}

export function StatusChip({ status }) {
  if (!status) return null
  return (
    <span className={`jb-chip tone-${STATUS_TONE[status] ?? 'neutral'}`}>
      {STATUS_RU[status] ?? status}
    </span>
  )
}

export function ScoreChip({ score }) {
  if (score == null || score === '') return null
  const v = typeof score === 'number' ? score.toFixed(1) : score
  const tone = score >= 4 ? 'good' : score >= 3.5 ? 'warn' : 'muted'
  return <span className={`jb-chip jb-score tone-${tone}`}>{v}</span>
}

function JobCard({ j }) {
  return (
    <a className="jb-card" href={`#/job/${j.job_key}`}
      onClick={() => sessionStorage.setItem('jobs-nav', '1')}>
      <div className="jb-card-top">
        <span className="jb-title">{j.title || 'без названия'}</span>
        <StatusChip status={j.status} />
      </div>
      <div className="jb-card-mid">
        <span className="jb-co">{j.company || 'компания не указана'}</span>
        {j.salary && <span className="jb-sal">{j.salary}</span>}
      </div>
      <div className="jb-card-meta">
        <span className="jb-portal">{PORTAL_RU[j.portal] ?? j.portal ?? '?'}</span>
        {j.has_jd && <span className="jb-tag">описание</span>}
        {j.has_report && <span className="jb-tag">отчёт</span>}
        <span className="jb-flex" />
        <ScoreChip score={j.score} />
        {j.posted && <span className="jb-date">{j.posted}</span>}
      </div>
    </a>
  )
}

function Skeleton() {
  return (
    <div className="jb-grid" aria-hidden="true">
      {Array.from({ length: 12 }, (_, i) => (
        <div key={i} className="jb-skel"><i /><i /><i /></div>
      ))}
    </div>
  )
}

export default function JobsPage() {
  const [theme, setTheme] = React.useState(() =>
    localStorage.getItem('theme') ||
    (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  React.useEffect(() => {
    if (theme === 'system') document.documentElement
      .removeAttribute('data-theme')
    else document.documentElement.dataset.theme = theme
    localStorage.setItem('theme', theme)
  }, [theme])

  const [portal, setPortal] = React.useState('')
  const [status, setStatus] = React.useState('')
  const [scoreMin, setScoreMin] = React.useState('')
  const [sort, setSort] = React.useState('posted')
  const [qInput, setQInput] = React.useState('')
  const [q, setQ] = React.useState('')
  const [page, setPage] = React.useState(1)
  const [data, setData] = React.useState(null)
  const [err, setErr] = React.useState(null)
  const [loading, setLoading] = React.useState(true)

  // поиск: debounce 400мс, каждый ввод сбрасывает страницу
  React.useEffect(() => {
    const t = setTimeout(() => { setQ(qInput.trim()) }, 400)
    return () => clearTimeout(t)
  }, [qInput])
  React.useEffect(() => { setPage(1) }, [portal, status, scoreMin, sort, q])

  const path = React.useMemo(() => {
    const p = new URLSearchParams()
    if (portal) p.set('portal', portal)
    if (status) p.set('status', status)
    if (scoreMin) p.set('score_min', scoreMin)
    if (q) p.set('q', q)
    p.set('sort', sort)
    p.set('page', String(page))
    return `/api/jobs?${p}`
  }, [portal, status, scoreMin, q, sort, page])

  React.useEffect(() => {
    let live = true
    setLoading(true)
    setErr(null)
    get(path)
      .then((d) => { if (live) { setData(d); setLoading(false) } })
      .catch((e) => { if (live) { setErr(String(e)); setLoading(false) } })
    return () => { live = false }
  }, [path])

  const total = data?.total ?? 0
  const items = data?.items ?? []
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="app">
      <div className="topbar">
        <h1>careerops-ru · вакансии</h1>
        <span className="sub">витрина индекса · read-only</span>
        <span className="spacer" />
        <a className="theme-btn" href="#/"
          style={{ textDecoration: 'none', display: 'inline-block' }}>
          Монитор</a>
        <a className="theme-btn" href="#/arch"
          style={{ textDecoration: 'none', display: 'inline-block' }}>
          Карта архитектуры</a>
        <button className="theme-btn" onClick={() =>
          setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? 'Светлая' : 'Тёмная'}
        </button>
      </div>

      <div className="jb-filters">
        <select value={portal} onChange={(e) => setPortal(e.target.value)}
          aria-label="Борд">
          <option value="">все борды</option>
          {Object.entries(PORTAL_RU).filter(([k]) => k !== 'dreamjob')
            .map(([k, ru]) => <option key={k} value={k}>{ru}</option>)}
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)}
          aria-label="Статус">
          <option value="">все статусы</option>
          {Object.entries(STATUS_RU).map(([k, ru]) =>
            <option key={k} value={k}>{ru}</option>)}
        </select>
        <select value={scoreMin} onChange={(e) => setScoreMin(e.target.value)}
          aria-label="Минимальный скор">
          <option value="">скор: любой</option>
          <option value="3.0">скор ≥ 3.0</option>
          <option value="3.5">скор ≥ 3.5</option>
          <option value="4.0">скор ≥ 4.0</option>
          <option value="4.5">скор ≥ 4.5</option>
        </select>
        <input value={qInput} onChange={(e) => setQInput(e.target.value)}
          placeholder="поиск по титулам и описаниям…"
          aria-label="Поиск" type="search" />
        <select value={sort} onChange={(e) => setSort(e.target.value)}
          aria-label="Сортировка">
          <option value="posted">свежие</option>
          <option value="score">по скору</option>
        </select>
      </div>

      {err && (
        <div className="jb-error"><b>API недоступен:</b> {err}<br />
          Запусти <b>python core/dashboard_api.py</b></div>
      )}

      {loading ? <Skeleton /> : !err && total === 0 ? (
        <div className="jb-empty">
          <b>По этим фильтрам пусто.</b><br />
          Ослабь условия: сними скор-порог, расширь борд или очисти поиск.
        </div>
      ) : !err && (
        <>
          <div className="jb-grid">
            {items.map((j) => <JobCard key={j.job_key} j={j} />)}
          </div>
          <div className="jb-pager">
            <button className="theme-btn" disabled={page <= 1}
              onClick={() => setPage(page - 1)} aria-label="Предыдущая страница">‹</button>
            <span className="jb-pager-label">
              стр {page} / {pages} · всего {total}
            </span>
            <button className="theme-btn" disabled={page >= pages}
              onClick={() => setPage(page + 1)} aria-label="Следующая страница">›</button>
          </div>
        </>
      )}

      <footer className="f">
        данные: data/index.db — через core/dashboard_api.py ·
        подробности по клику на карточку
      </footer>
    </div>
  )
}
