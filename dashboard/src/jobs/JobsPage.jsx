// JobsPage.jsx — витрина карточек вакансий (#/jobs).
// Данные: GET /api/jobs из index.db (контракт — specs/2026-11-28-vitrina-cards-design.md).
// Дизайн: плотность важнее украшательства; цвет — только информация
// о состоянии заявки; monospace — для дат/бордов/скоров/ключей.
import React from 'react'
import { get } from '../api.js'
import { LiveTick } from '../Shell.jsx'
import {
  STATUS_TONE, STATUS_GROUPS, APPLY_STATUS, statusRu, jobsRu, formatSalary,
  gradeOf, isRemote, relDateRu, useDocTitle,
} from './lang.js'
import './JobsPage.css'

// тон чипа группы: отклик — зелёный, ждёт — янтарный, закрыта — приглушён
const GROUP_TONE = { 'отклик': 'ok', 'ждёт': 'warn', 'закрыта': 'dim' }

export const PAGE_SIZE = 24

export const PORTAL_RU = {
  hh: 'hh.ru', rabota: 'rabota.ru', hirehi: 'hirehi', habr: 'Хабр.Карьера',
  vakradar: 'vakradar', dreamjob: 'dreamjob',
}

export function StatusChip({ status }) {
  if (!status) return null
  return (
    <span className={`jb-chip tone-${STATUS_TONE[status] ?? 'neutral'}`}>
      {statusRu(status)}
    </span>
  )
}

export function ScoreChip({ score, big = false }) {
  // нет оценки — тире мелким моно: держит место в правом краю карточки,
  // чтобы карточки без скора не «сдвигали» строку (чипом не делаем —
  // тире не состояние, placeholder)
  if (score == null || score === '') {
    return <span className="jb-score jb-score-empty" title="нет оценки">—</span>
  }
  const v = typeof score === 'number' ? score.toFixed(1) : score
  const tone = score >= 4 ? 'good' : score >= 3.5 ? 'warn' : 'muted'
  return <span className={`jb-chip jb-score tone-${tone}${big ? ' jb-score-big' : ''}`}
    title="скор триажа/отчёта">{v}</span>
}

// Редизайн карточки v4 (interface-design: иерархия — весом и порядком,
// «метрика ведёт»): титул → компания·деньги → статус-строка. Дата
// отклика (applied_at) важнее даты публикации — в «Откликах» показываем
// её; скор — крупный бейдж в правом верхнем углу; письмо — явный бейдж
// «письмо ушло», а не точка-гадание.
function JobCard({ j, appliedView = false }) {
  const sal = formatSalary(j.salary)
  const tip = [
    j.title || 'без названия',
    j.company || 'компания не указана',
    sal || 'зарплата не указана',
    appliedView && j.applied_at ? `отклик: ${j.applied_at}`
      : (j.posted || ''),
  ].filter(Boolean).join('\n')
  return (
    <a className={`jb-card${appliedView ? ' jb-card-applied' : ''}`}
      href={`#/job/${j.job_key}`} title={tip}
      onClick={() => sessionStorage.setItem('jobs-nav', '1')}>
      <div className="jb-card-top">
        <span className="jb-title">{j.title || 'без названия'}</span>
        <ScoreChip score={j.score} big />
      </div>
      <div className="jb-card-mid">
        <span className="jb-co">{j.company || 'компания не указана'}</span>
        {sal
          ? <span className="jb-sal" title={sal}>{sal}</span>
          : <span className="jb-sal-none">зарплата не указана</span>}
      </div>
      <div className="jb-card-meta">
        <StatusChip status={j.status} />
        {j.has_letter ? (
          <span className="jb-chip tone-info jb-letter"
            title="сопроводительное отправлено — текст в детали">письмо</span>
        ) : null}
        {isRemote(j) && <span className="jb-chip tone-good">удалённо</span>}
        <span className="jb-flex" />
        <span className="jb-portal">{PORTAL_RU[j.portal] ?? j.portal ?? '?'}</span>
        {appliedView && j.applied_at
          ? <span className="jb-date jb-date-applied"
            title={`отклик: ${j.applied_at}`}>
            {relDateRu(j.applied_at)}
          </span>
          : j.posted && (
            <span className="jb-date" title={j.posted}>
              {relDateRu(j.posted)}
            </span>
          )}
      </div>
    </a>
  )
}

// «Отклики» двумя секциями (директива 05.12: «в первую очередь
// сегодняшние»): карточки со сегодня — первой секцией с сигнальной
// строкой, остальное — под приглушённой «ранее». Список приходит
// отсортированным по applied_at DESC.
function AppliedSections({ items }) {
  const today = new Date().toISOString().slice(0, 10)
  const isToday = (j) => (j.applied_at || '').startsWith(today)
  const todays = items.filter(isToday)
  const rest = items.filter((j) => !isToday(j))
  const nWord = (n) => (n === 1 ? 'отклик' : n < 5 ? 'отклика' : 'откликов')
  return (
    <>
      {todays.length > 0 && (
        <>
          <div className="jb-sec-label on">
            сегодня · {todays.length} {nWord(todays.length)}
          </div>
          <div className="jb-grid">
            {todays.map((j) => (
              <JobCard key={j.job_key} j={j} appliedView />
            ))}
          </div>
        </>
      )}
      {rest.length > 0 && (
        <>
          <div className="jb-sec-label">
            {todays.length > 0 ? 'ранее' : 'последние отклики'}
          </div>
          <div className="jb-grid">
            {rest.map((j) => (
              <JobCard key={j.job_key} j={j} appliedView />
            ))}
          </div>
        </>
      )}
    </>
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

// Пейджер живёт и во время загрузки (layout не прыгает), ‹ ›
// блокируются по флагу fetch — спам-клик не теряет страницы.
function Pager({ page, pages, total, loading, setPage }) {
  return (
    <div className="jb-pager">
      <button className="jp-page-btn" disabled={loading || page <= 1}
        onClick={() => setPage(page - 1)} aria-label="Предыдущая страница">‹</button>
      <span className="jb-pager-label">
        стр {page} / {pages} · всего {total} {jobsRu(total)}
      </span>
      <button className="jp-page-btn" disabled={loading || page >= pages}
        onClick={() => setPage(page + 1)} aria-label="Следующая страница">›</button>
    </div>
  )
}

export default function JobsPage() {
  // «Отклики» — фронт моей работы (отклик/ответ/ждёт), «Поток» — все
  // новые с чипами групп. Дефолт «Отклики» (директива 01.12: «не вижу
  // тех откликов, которые были сделаны» — теперь их не пропустить).
  const [view, setView] = React.useState('applied')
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
  React.useEffect(() => { setPage(1) }, [portal, status, scoreMin, sort, q, view])

  const effStatus = view === 'applied'
    ? 'отклик,ответ,ждёт' : status
  const effSort = view === 'applied' && sort === 'posted'
    ? 'applied' : sort
  const path = React.useMemo(() => {
    const p = new URLSearchParams()
    if (portal) p.set('portal', portal)
    if (effStatus) p.set('status', effStatus)
    if (scoreMin) p.set('score_min', scoreMin)
    if (q) p.set('q', q)
    p.set('sort', effSort)
    p.set('page', String(page))
    return `/api/jobs?${p}`
  }, [portal, effStatus, scoreMin, q, effSort, page])

  // живой канал: перечитка ТОЛЬКО при изменении индекса и БЕЗ
  // скелетона — карточки остаются на экране, данные подменяются
  // тихо (анти-паттерн «skeleton flash on refetch»); юзер-действия
  // (фильтры/страница/поиск) меняют path → обычная загрузка
  const tick = React.useContext(LiveTick)
  const liveN = (tick.changed ?? []).includes('index.db')
    ? tick.n : (tick.changed ?? []).includes('events.jsonl') ? tick.n : 0
  const prevPath = React.useRef(null)
  React.useEffect(() => {
    const silent = prevPath.current === path  // тот же путь → тик
    prevPath.current = path
    let live = true
    if (!silent) {
      setLoading(true)
      setErr(null)
    }
    get(path)
      .then((d) => { if (live) { setData(d); setLoading(false) } })
      .catch((e) => {
        if (live && !silent) { setErr(String(e)); setLoading(false) }
      })  // тихий фейл: держим прошлый кадр
    return () => { live = false }
  }, [path, liveN])

  const total = data?.total ?? 0
  const items = data?.items ?? []
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  // заголовок вкладки: «N вакансий · careerops-ru»; пока тянутся данные —
  // просто «Вакансии», чтобы не мигало «0 вакансий» на скелетоне
  useDocTitle(data
    ? `${total} ${jobsRu(total)} · careerops-ru`
    : 'Вакансии · careerops-ru')

  return (
    <>
      <div className="page-head">
        <h1>Вакансии</h1>
        <span className="sub">{view === 'applied'
          ? 'мои отклики и их судьба' : 'все вакансии конвейера'}</span>
      </div>

      <div className="jb-views" role="tablist" aria-label="Режим витрины">
        <button type="button"
          className={`jb-view${view === 'applied' ? ' on' : ''}`}
          role="tab" aria-selected={view === 'applied'}
          onClick={() => setView('applied')}>Отклики</button>
        <button type="button"
          className={`jb-view${view === 'flow' ? ' on' : ''}`}
          role="tab" aria-selected={view === 'flow'}
          onClick={() => setView('flow')}>Поток</button>
        <span className="jb-views-sub">
          {view === 'applied'
            ? 'мои заявки: отклик отправлен · есть ответ · ждут тебя'
            : 'все вакансии конвейера по группам'}
        </span>
      </div>

      <div className="jb-filters">
        <input value={qInput} onChange={(e) => setQInput(e.target.value)}
          placeholder="поиск: титул, компания, описание, номер hh…"
          aria-label="Поиск" type="search" />
        <select value={portal} onChange={(e) => setPortal(e.target.value)}
          aria-label="Борд">
          <option value="">все борды</option>
          {Object.entries(PORTAL_RU).filter(([k]) => k !== 'dreamjob')
            .map(([k, ru]) => <option key={k} value={k}>{ru}</option>)}
        </select>
        <select value={scoreMin} onChange={(e) => setScoreMin(e.target.value)}
          aria-label="Минимальный скор">
          <option value="">скор: любой</option>
          <option value="3.0">скор ≥ 3.0</option>
          <option value="3.5">скор ≥ 3.5</option>
          <option value="4.0">скор ≥ 4.0</option>
          <option value="4.5">скор ≥ 4.5</option>
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value)}
          aria-label="Сортировка">
          <option value="posted">свежие</option>
          <option value="score">по скору</option>
        </select>
      </div>

      {/* быстрые группы статусов — только в «Потоке»: в «Откликах»
          группы и так зафиксированы режимом */}
      {view === 'flow' && <div className="jb-groups" role="tablist"
        aria-label="Группы статусов">
        <button type="button" className={`jb-g ${status === '' ? 'on' : ''}`}
          onClick={() => setStatus('')}>все</button>
        {STATUS_GROUPS.map((g) => (
          <button key={g.code} type="button"
            className={`jb-g tone-${GROUP_TONE[g.code] ?? ''} ${status === g.code ? 'on' : ''}`}
            onClick={() => setStatus(status === g.code ? '' : g.code)}>
            {g.label}
          </button>
        ))}
      </div>}

      {err && (
        <div className="jb-error"><b>API недоступен:</b> {err}<br />
          Запусти <b>python core/dashboard_api.py</b></div>
      )}

      {!err && (loading ? (
        <>
          <Skeleton />
          {total > 0 && (
            <Pager page={page} pages={pages} total={total}
              loading={loading} setPage={setPage} />
          )}
        </>
      ) : total === 0 ? (
        <div className="jb-empty">
          <b>По этим фильтрам пусто.</b><br />
          Ослабь условия: сними скор-порог, расширь борд или очисти поиск.
          {APPLY_STATUS.includes(status) && (
            <>
              <br />Конвейер откликов сейчас выключен — откликов ещё не было.
            </>
          )}
        </div>
      ) : (
        <>
          {view === 'applied'
            ? <AppliedSections items={items} />
            : <div className="jb-grid">
              {items.map((j) => <JobCard key={j.job_key} j={j} />)}
            </div>}
          <Pager page={page} pages={pages} total={total}
            loading={loading} setPage={setPage} />
        </>
      ))}

      <footer className="f">
        данные: data/index.db — через core/dashboard_api.py ·
        подробности по клику на карточку
      </footer>
    </>
  )
}
